"""Runtime settings of ``claude_code`` (the ``core_modules_settings`` table).

A session takes its model and permission mode from the person; the defaults here fill the new
session form. The labels are English literals; the interface translates them by ``(module, key)``.
"""

from __future__ import annotations

from src.core.settings import ChoiceField, IntField, StrField
from src.modules.claude_code.constants import PERMISSION_MODE_DEFAULT, PERMISSION_MODES

SCHEMA = (
    StrField(
        key="cli_path",
        label="Path to the claude CLI",
        description="Empty — claude from PATH or ~/.local/bin.",
        default_="",
        max_length=4096,
    ),
    StrField(
        key="default_model",
        label="Default model",
        description="An alias (opus, sonnet, haiku) or a model id. Empty — the CLI's own default.",
        default_="",
        max_length=128,
    ),
    ChoiceField(
        key="default_permission_mode",
        label="Default permission mode",
        description="What a new session asks the person about before a tool runs.",
        default_=PERMISSION_MODE_DEFAULT,
        options=tuple((mode, mode) for mode in PERMISSION_MODES),
    ),
    IntField(
        key="idle_minutes",
        label="Minutes before an idle process stops",
        description="The next message starts it again and resumes the conversation.",
        default_=30,
        min=1,
        max=1440,
    ),
    IntField(
        key="max_live",
        label="Live processes at once",
        description="A message to one more session waits until another process stops.",
        default_=4,
        min=1,
        max=32,
    ),
)


__all__ = ["SCHEMA"]
