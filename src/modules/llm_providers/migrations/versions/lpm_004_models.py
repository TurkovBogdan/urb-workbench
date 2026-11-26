"""llm_providers: llm_providers_models table

Creates ``llm_providers_models`` — the registry of language models. There is no seed: the rows
come from a sync with the provider, and prices baked into a migration would be stale from the
first day. Column order mirrors
``src/modules/llm_providers/models/llm_model.py``.

Revision ID: lpm_004_models
Revises: lpm_003_blocks
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp
from src.modules.llm_providers.constants import MODEL_CODE_MAX, MODEL_MAX, PROVIDER_MAX

revision: str = "lpm_004_models"
down_revision: Union[str, None] = "lpm_003_blocks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()

_CAPABILITIES = (
    "input_text",
    "input_image",
    "input_audio",
    "input_video",
    "output_text",
    "output_image",
    "output_audio",
    "output_video",
    "supports_chat",
    "supports_function",
    "supports_structured",
    "supports_reasoning",
    "supports_temperature",
)


def upgrade() -> None:
    op.create_table(
        "llm_providers_models",
        sa.Column("code", sa.String(length=MODEL_CODE_MAX), primary_key=True, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("provider", sa.String(length=PROVIDER_MAX), nullable=False),
        sa.Column("model", sa.String(length=MODEL_MAX), nullable=False),
        *(sa.Column(name, sa.Boolean(), nullable=True) for name in _CAPABILITIES),
        sa.Column("context_window", sa.Integer(), nullable=True),
        sa.Column("price_input", sa.Float(), nullable=True),
        sa.Column("cached_price_input", sa.Float(), nullable=True),
        sa.Column("price_output", sa.Float(), nullable=True),
        sa.Column("published_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
    )
    op.create_index("ix_llm_providers_models_provider", "llm_providers_models", ["provider"])


def downgrade() -> None:
    op.drop_index("ix_llm_providers_models_provider", table_name="llm_providers_models")
    op.drop_table("llm_providers_models")
