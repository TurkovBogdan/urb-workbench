"""Runtime settings of ``llm_providers`` (the ``core_modules_settings`` table).

There are no provider keys here and there must be none: they live in the access records of
``core_connectors`` and are read at the moment of a call, so changing a key needs no restart.

``temperature`` and ``max_tokens`` are defaults: the client puts them only into a request where
the calling code set no value of its own.

``agent_max_iterations`` caps the tool loop: model calls per chat message with tools switched on
(``services/sessions.py::chat_turn``).

``image_*`` are the chat's pictures. The original lies in the storage as it came; the preparation
limits apply at the moment of a turn, so changing them touches old chats too.

The labels are English literals; the interface translates them by ``(module, key)``.
"""

from __future__ import annotations

from src.core.settings import FloatField, IntField
from src.modules.llm_providers.constants import (
    MAX_TOKENS_MAX,
    MAX_TOKENS_MIN,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
)

SCHEMA = (
    FloatField(
        key="temperature",
        label="Temperature",
        description="0 is deterministic, higher is more varied. Used when neither the chat nor the call sets its own.",
        default_=0.2,
        min=TEMPERATURE_MIN,
        max=TEMPERATURE_MAX,
        step=0.05,
        decimals=2,
    ),
    IntField(
        key="max_tokens",
        label="max_tokens",
        description="The token ceiling of an answer, the model's reasoning included. Used when neither the chat nor the call sets its own.",
        default_=4096,
        min=MAX_TOKENS_MIN,
        max=MAX_TOKENS_MAX,
    ),
    IntField(
        key="max_concurrent",
        label="Concurrent calls limit",
        description="How many provider calls run at once across the whole process.",
        default_=4,
        min=1,
        max=64,
    ),
    IntField(
        key="agent_max_iterations",
        label="Agent steps per message",
        description=(
            "How many times within one message the model with tools calls them and reads their answer. "
            "At the limit the turn stops; the next message continues it."
        ),
        default_=20,
        min=1,
        max=200,
    ),
    IntField(
        key="image_max_per_message",
        label="Pictures per message",
        description="No more can be attached to one chat message.",
        default_=4,
        min=1,
        max=16,
    ),
    IntField(
        key="image_upload_max_mb",
        label="Picture upload ceiling, MB",
        description="A heavier file is not taken into the storage at all, before any preparation.",
        default_=20,
        min=1,
        max=200,
    ),
    IntField(
        key="image_max_side",
        label="Longer side of a picture for the model, px",
        description="A bigger picture is scaled down before sending. The original in the storage stays untouched.",
        default_=2048,
        min=256,
        max=8192,
    ),
    FloatField(
        key="image_max_mb",
        label="Picture weight for the model, MB",
        description=(
            "A heavier prepared picture is recompressed and scaled down until it fits. "
            "xAI takes up to 20 MB."
        ),
        default_=4.0,
        min=0.25,
        max=20.0,
        step=0.25,
        decimals=2,
    ),
)


__all__ = ["SCHEMA"]
