"""xAI model and mode identifiers — so a consumer does not hardcode the strings.

Checked live through ``XaiGateway.models()``/``model()`` (2026-07-05). The canonical ids are pinned
versions (``*-0309``, they rotate); the stable ones are aliases (``grok-4.20-multi-agent`` →
``grok-4.20-multi-agent-0309``, ``grok-4.3`` → ``grok-4.3-latest``/``grok-latest``). The current
catalogue and prices — ``models()`` / docs.x.ai/developers/models.
"""

from __future__ import annotations

GROK_FLAGSHIP = "grok-4.3"  # recommended for chat/coding, 1M context
GROK_REASONING = "grok-4.20-0309-reasoning"
GROK_NON_REASONING = "grok-4.20-0309-non-reasoning"
GROK_MULTI_AGENT = "grok-4.20-multi-agent"  # deep research (agent_count 4|16), 2M context
GROK_BUILD = "grok-build-0.1"  # compact, 256k context

MULTI_AGENT_COUNTS = (4, 16)  # quick/focused vs deep/many-sided

__all__ = [
    "GROK_FLAGSHIP",
    "GROK_REASONING",
    "GROK_NON_REASONING",
    "GROK_MULTI_AGENT",
    "GROK_BUILD",
    "MULTI_AGENT_COUNTS",
]
