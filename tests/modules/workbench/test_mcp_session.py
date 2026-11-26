"""The session's active workspace: storage, default and cleanup.

The layer is tested directly here, without an MCP client: a direct call has no headers, so all
these tests run in one local session — exactly the behaviour promised for a call outside HTTP.
That the header gets through and that sessions don't see each other is checked by
``tests/modules/workbench/test_mcp_session_http.py``.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.core.module_state import module_store
from src.core.utils.date import utc_now
from src.modules.workspace.crud.workspace import workspace_create, workspace_delete
from src.modules.workbench import session
from src.modules.workbench.errors import NO_ACTIVE_WORKSPACE, WorkspaceScopeError

pytestmark = pytest.mark.db


async def test_nothing_is_active_until_something_is_chosen(db):
    assert await session.active_code() is None


async def test_a_call_without_http_lands_in_one_named_session(db):
    """A call outside HTTP is not an error but another way to call; it gets one telling key."""
    assert session.session_id() == "local"


async def test_the_binding_survives_the_call_that_made_it(db):
    workspace = await workspace_create(title="Работа")

    await session.bind(workspace.code)

    assert await session.active_code() == workspace.code


async def test_a_binding_stored_in_lower_case_still_resolves(db):
    """Bindings written before codes went upper case are not migrated: reading folds them."""
    workspace = await workspace_create(title="Работа")

    await session.bind(workspace.code.lower())

    assert await session.active_code() == workspace.code
    assert (await session.require_active()).code == workspace.code


async def test_rebinding_replaces_rather_than_accumulates(db):
    first = await workspace_create(title="Работа")
    second = await workspace_create(title="Личное")

    await session.bind(first.code)
    await session.bind(second.code)

    assert await session.active_code() == second.code


async def test_require_active_refuses_with_the_rule_code(db):
    with pytest.raises(WorkspaceScopeError) as caught:
        await session.require_active()

    assert caught.value.code == NO_ACTIVE_WORKSPACE


async def test_a_binding_pointing_at_nothing_reads_as_no_choice(db):
    """The workspace may have been removed after binding: that is the same "pick one", not an
    internal error."""
    await session.bind("0000000000")

    with pytest.raises(WorkspaceScopeError):
        await session.require_active()


async def test_work_continues_in_a_workspace_deleted_after_binding(db):
    """A deleted workspace keeps its tasks — cutting off work in it would be a lie."""
    workspace = await workspace_create(title="Работа")
    await session.bind(workspace.code)
    await workspace_delete(workspace.code)

    assert (await session.require_active()).code == workspace.code


async def test_prune_drops_abandoned_bindings_and_keeps_live_ones(db):
    """Cleanup exists so the table doesn't grow with every client launch — and only for that."""
    workspace = await workspace_create(title="Работа")
    await session.bind(workspace.code)
    store = module_store("workspace")
    stale = utc_now() - timedelta(days=90)
    await store.set(
        "mcp_session:long-gone", {"workspace": workspace.code, "at": stale.isoformat()}
    )

    assert await session.prune() == 1
    assert await store.get("mcp_session:long-gone") is None
    assert await session.active_code() == workspace.code


async def test_forget_drops_one_session_s_binding_and_keeps_the_others(db):
    """A session that will not come back — a deleted chat's — lets its binding go at once, not in
    a month."""
    workspace = await workspace_create(title="Работа")
    await session.bind(workspace.code)
    store = module_store("workspace")
    await store.set(
        "mcp_session:llm_providers-chat-7", {"workspace": workspace.code, "at": utc_now().isoformat()}
    )

    await session.forget("llm_providers-chat-7")

    assert await store.get("mcp_session:llm_providers-chat-7") is None
    assert await session.active_code() == workspace.code
