"""The ``lpm_*`` chain on both providers: the tables, the referential actions, the defaults, and a
branch that goes down to nothing and comes back.

The ``db`` tier elsewhere builds the schema from the models past Alembic, so only here is it seen
that the migrations create exactly this: that deleting a session takes its calls, blocks and tool
results along by cascade, that the database will not delete a non-empty prompt group, that a
prompt's code is unique and a call takes one result by the database's own force, without the
CRUD's help. Index names in PostgreSQL are one per schema: an early ``lpm_006`` named the prompts'
index like the groups' index of ``lpm_005``, and the chain broke on ``DuplicateTableError`` — the
PostgreSQL run holds that too.

Each check runs twice: on a file SQLite with foreign keys on (``db``) and on PostgreSQL
(``heavy``, skipped without ``TEST_PG_DSN``). A write goes through ``_writing``: the SQLite engine
refuses a mutating statement on a connection that did not declare the write.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.migrations import AlembicRunner
from src.core.database.sqlite import WRITE_EXECUTION_OPTIONS, foreign_keys_disabled
from src.core.utils.date import utc_now
from src.modules.llm_providers.models import (
    LlmProvidersBlock,
    LlmProvidersBlockToolResult,
    LlmProvidersCompletion,
    LlmProvidersSession,
    LlmProvidersSystemPrompt,
    LlmProvidersSystemPromptGroup,
)
from src.modules.llm_providers.module import LlmProvidersModule

MODULE_TABLES = {
    "llm_providers_sessions",
    "llm_providers_completions",
    "llm_providers_blocks",
    "llm_providers_models",
    "llm_providers_system_prompt_group",
    "llm_providers_system_prompt",
    "llm_providers_blocks_tool_results",
}

_BASE = "lpm_001_sessions@base"


@pytest.fixture(
    params=[
        pytest.param("sqlite", marks=pytest.mark.db),
        pytest.param("postgres", marks=pytest.mark.heavy),
    ]
)
async def chain(request, tmp_path: Path, config: Config):
    """The core and the module's chain applied to an empty database of the provider."""
    if request.param == "sqlite":
        config = Config(db_provider="sqlite", db_path=str(tmp_path / "app.sqlite3"))
    engine = await init_database(config)
    await AlembicRunner(modules=[LlmProvidersModule()]).upgrade_head(engine)
    try:
        yield engine
    finally:
        await close_database()


@asynccontextmanager
async def _writing(engine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as conn:
        await conn.execution_options(**WRITE_EXECUTION_OPTIONS)
        async with conn.begin():
            yield conn


async def _migrate(engine, target: str, *, down: bool = False) -> None:
    runner = AlembicRunner(modules=[LlmProvidersModule()])

    def run(connection):
        connection.execution_options(**WRITE_EXECUTION_OPTIONS)
        with foreign_keys_disabled(connection):
            cfg = runner._build_config(connection)
            (command.downgrade if down else command.upgrade)(cfg, target)

    async with engine.connect() as connection:
        await connection.run_sync(run)


async def _tables(engine) -> set[str]:
    async with engine.connect() as conn:
        return await conn.run_sync(lambda c: set(inspect(c).get_table_names()))


async def _count(engine, model) -> int:
    async with engine.connect() as conn:
        return (await conn.execute(sa.select(sa.func.count()).select_from(model))).scalar_one()


async def _prompt_group(engine) -> int:
    now = utc_now()
    async with _writing(engine) as conn:
        return (
            await conn.execute(
                sa.insert(LlmProvidersSystemPromptGroup)
                .values(title="G", created_at=now, updated_at=now)
                .returning(LlmProvidersSystemPromptGroup.id)
            )
        ).scalar_one()


async def _system_prompt(engine, group_id: int, code: str) -> None:
    now = utc_now()
    async with _writing(engine) as conn:
        await conn.execute(
            sa.insert(LlmProvidersSystemPrompt).values(
                group_id=group_id, code=code, title=code, created_at=now, updated_at=now
            )
        )


async def _session(conn) -> int:
    now = utc_now()
    return (
        await conn.execute(
            sa.insert(LlmProvidersSession)
            .values(type="chat", status="active", meta={}, created_at=now, updated_at=now)
            .returning(LlmProvidersSession.id)
        )
    ).scalar_one()


async def _completion(conn, session_id: int) -> int:
    return (
        await conn.execute(
            sa.insert(LlmProvidersCompletion)
            .values(
                session_id=session_id,
                provider="xai",
                model="grok-4.3",
                status="ok",
                usage={},
                created_at=utc_now(),
            )
            .returning(LlmProvidersCompletion.id)
        )
    ).scalar_one()


async def _tool_use_block(conn, session_id: int, completion_id: int | None = None) -> int:
    return (
        await conn.execute(
            sa.insert(LlmProvidersBlock)
            .values(
                session_id=session_id,
                completion_id=completion_id,
                turn_index=1,
                role="assistant",
                kind="tool_use",
                content={"type": "tool_use", "id": "c-1", "name": "kit__echo", "input": {}},
                position=0,
                tool_call_id="c-1",
                tool_name="kit__echo",
                created_at=utc_now(),
            )
            .returning(LlmProvidersBlock.id)
        )
    ).scalar_one()


async def test_the_chain_creates_the_module_tables(chain):
    assert MODULE_TABLES <= await _tables(chain)


async def test_the_branch_goes_down_to_nothing_and_comes_back(chain):
    await _migrate(chain, _BASE, down=True)
    assert not MODULE_TABLES & await _tables(chain)

    await _migrate(chain, "heads")
    assert MODULE_TABLES <= await _tables(chain)
    assert await _count(chain, LlmProvidersSession) == 0


async def test_non_empty_prompt_group_is_restricted_by_the_database(chain):
    group_id = await _prompt_group(chain)
    await _system_prompt(chain, group_id, "p")

    with pytest.raises(IntegrityError):
        async with _writing(chain) as conn:
            await conn.execute(
                sa.delete(LlmProvidersSystemPromptGroup).where(
                    LlmProvidersSystemPromptGroup.id == group_id
                )
            )

    assert await _count(chain, LlmProvidersSystemPromptGroup) == 1


async def test_prompt_code_is_unique_in_the_database(chain):
    group_id = await _prompt_group(chain)
    await _system_prompt(chain, group_id, "same")

    with pytest.raises(IntegrityError):
        await _system_prompt(chain, group_id, "same")


async def test_prompt_defaults_come_from_the_database(chain):
    group_id = await _prompt_group(chain)
    await _system_prompt(chain, group_id, "p")

    async with chain.connect() as conn:
        row = (
            await conn.execute(
                sa.text(
                    "SELECT g.sort, g.icon, g.color, p.sort, p.text, p.description "
                    "FROM llm_providers_system_prompt p "
                    "JOIN llm_providers_system_prompt_group g ON g.id = p.group_id"
                )
            )
        ).one()
    assert tuple(row) == (500, "", "", 500, "", "")


async def test_a_completion_has_a_nullable_turn_index_and_system_prompt(chain):
    async with chain.connect() as conn:
        columns = await conn.run_sync(
            lambda c: {col["name"]: col for col in inspect(c).get_columns("llm_providers_completions")}
        )

    assert columns["turn_index"]["nullable"] is True
    assert columns["system_prompt"]["nullable"] is True
    assert columns["system_prompt"]["type"].length == 64


async def test_a_new_model_is_switched_on_by_the_database(chain):
    # A bare table without the model's Python defaults: the value must come from the schema.
    models = sa.table(
        "llm_providers_models",
        sa.column("code"),
        sa.column("provider"),
        sa.column("model"),
        sa.column("created_at", sa.DateTime),
        sa.column("updated_at", sa.DateTime),
    )
    now = utc_now()
    async with _writing(chain) as conn:
        await conn.execute(
            sa.insert(models).values(code="xai@m", provider="xai", model="m", created_at=now, updated_at=now)
        )

    async with chain.connect() as conn:
        enabled = (
            await conn.execute(sa.text("SELECT enabled FROM llm_providers_models WHERE code = 'xai@m'"))
        ).scalar_one()
    assert bool(enabled) is True


async def test_deleting_a_session_cascades_in_the_database(chain):
    async with _writing(chain) as conn:
        session_id = await _session(conn)
        block_id = await _tool_use_block(conn, session_id, await _completion(conn, session_id))
        await conn.execute(
            sa.insert(LlmProvidersBlockToolResult).values(block_id=block_id, content="ok", created_at=utc_now())
        )

    async with _writing(chain) as conn:
        await conn.execute(sa.delete(LlmProvidersSession).where(LlmProvidersSession.id == session_id))

    assert (
        await _count(chain, LlmProvidersCompletion),
        await _count(chain, LlmProvidersBlock),
        await _count(chain, LlmProvidersBlockToolResult),
    ) == (0, 0, 0)


async def test_deleting_a_completion_keeps_its_blocks_without_the_link(chain):
    async with _writing(chain) as conn:
        session_id = await _session(conn)
        completion_id = await _completion(conn, session_id)
        block_id = await _tool_use_block(conn, session_id, completion_id)

    async with _writing(chain) as conn:
        await conn.execute(
            sa.delete(LlmProvidersCompletion).where(LlmProvidersCompletion.id == completion_id)
        )

    async with chain.connect() as conn:
        kept = (
            await conn.execute(
                sa.select(LlmProvidersBlock.completion_id).where(LlmProvidersBlock.id == block_id)
            )
        ).scalar_one()
    assert kept is None


async def test_a_call_takes_one_result_and_is_not_an_error_by_default(chain):
    async with _writing(chain) as conn:
        block_id = await _tool_use_block(conn, await _session(conn))
    # A bare table without the model's Python defaults: ``is_error`` must come from the schema.
    results = sa.table(
        "llm_providers_blocks_tool_results",
        sa.column("block_id"),
        sa.column("content"),
        sa.column("created_at", sa.DateTime),
    )
    now = utc_now()
    async with _writing(chain) as conn:
        await conn.execute(sa.insert(results).values(block_id=block_id, content="ok", created_at=now))

    async with chain.connect() as conn:
        is_error = (
            await conn.execute(sa.text("SELECT is_error FROM llm_providers_blocks_tool_results"))
        ).scalar_one()
    assert bool(is_error) is False
    with pytest.raises(IntegrityError):
        async with _writing(chain) as conn:
            await conn.execute(
                sa.insert(LlmProvidersBlockToolResult).values(
                    block_id=block_id, content="again", created_at=now
                )
            )
