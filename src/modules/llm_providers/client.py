"""``LlmClient`` — one provider call and its record in the journal.

The contract:

- ``complete(request, session_id=…, provider_name=…)`` — exactly one API call;
- a shared semaphore per process (``max_concurrent``);
- a successful call is written in **one transaction**: the ``completion`` row and the N blocks of
  the answer under the session's next ``turn_index`` — there is never half a turn in the journal;
  the call's row gets the same number;
- a refusal is written as a ``completion`` row with ``status=error`` and ``error_type``, without
  blocks, with the turn number an answer would have taken, and the exception goes to the caller.

The client does not build the request — the caller does (``services/sessions.py``). It only puts
the module's defaults where the caller said nothing. The code of the system prompt a call runs
under is named by the caller too: the request carries only its text.

The providers are registered once on import: they hold no keys, the access record is opened at
the moment of a call.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from src.core.database import write_scope
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    COMPLETION_STATUS_OK,
    ERROR_TYPE_OTHER,
    KIND_REASONING,
    KIND_TEXT,
    KIND_TOOL_USE,
    PROVIDER_XAI,
    ROLE_ASSISTANT,
)
from src.modules.llm_providers.crud.block import next_turn_index
from src.modules.llm_providers.models import LlmProvidersBlock, LlmProvidersCompletion
from src.modules.llm_providers.providers import xai
from src.modules.llm_providers.providers.base import (
    ContentBlock,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    validate_structured_output,
)
from src.modules.llm_providers.services.images import ImageLimits

_CLASSIFIERS: dict[str, Callable[[BaseException], str]] = {
    PROVIDER_XAI: xai.classify_error,
}


@dataclass
class CompleteResult:
    response: LlmResponse
    completion_id: int
    turn_index: int
    block_ids: list[int]


def block_content(block: ContentBlock) -> dict[str, Any]:
    """An answer block → the JSON of the ``content`` column: what it is replayed to the provider
    from."""
    if block.type == KIND_TEXT:
        return {"type": "text", "text": block.text}
    if block.type == KIND_REASONING:
        payload: dict[str, Any] = {"type": "thinking", "thinking": block.thinking}
        if block.signature:
            payload["signature"] = block.signature
        return payload
    if block.type == KIND_TOOL_USE:
        return {
            "type": "tool_use",
            "id": block.tool_call_id,
            "name": block.tool_name,
            "input": block.tool_input or {},
        }
    return {"type": block.type}


def classify(provider_name: str, exc: BaseException) -> str:
    classifier = _CLASSIFIERS.get(provider_name)
    return classifier(exc) if classifier else ERROR_TYPE_OTHER


class LlmClient:
    def __init__(self, *, max_concurrent: int = 4) -> None:
        self._providers: dict[str, LlmProvider] = {}
        self._max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self.default_temperature: float | None = None
        self.default_max_tokens: int | None = None
        self.image_limits = ImageLimits()
        # The cap of the tool loop per message; the client does not apply it, it keeps it next to
        # the module's other settings for ``services/sessions.py::chat_turn``.
        self.agent_max_iterations = 20

    def register_provider(self, provider: LlmProvider) -> None:
        self._providers[provider.name] = provider

    @property
    def provider_names(self) -> list[str]:
        return list(self._providers)

    def get_provider(self, name: str) -> LlmProvider:
        try:
            return self._providers[name]
        except KeyError as exc:
            raise ValueError(f"provider not registered: {name!r}") from exc

    def apply_settings(self, store: Any) -> None:
        """The module's settings: the concurrency ceiling, the request defaults, the tool loop's
        cap and the picture limits."""
        self.default_temperature = float(store.temperature)
        self.default_max_tokens = int(store.max_tokens)
        self.agent_max_iterations = int(store.agent_max_iterations)
        self.image_limits = ImageLimits(
            max_per_message=int(store.image_max_per_message),
            upload_max_mb=int(store.image_upload_max_mb),
            max_side=int(store.image_max_side),
            max_mb=float(store.image_max_mb),
        )
        max_concurrent = int(store.max_concurrent)
        if max_concurrent != self._max_concurrent:
            self._max_concurrent = max_concurrent
            self._semaphore = asyncio.Semaphore(max_concurrent)

    def _with_defaults(self, request: LlmRequest) -> LlmRequest:
        return replace(
            request,
            temperature=(
                request.temperature
                if request.temperature is not None
                else self.default_temperature
            ),
            max_tokens=(
                request.max_tokens if request.max_tokens is not None else self.default_max_tokens
            ),
        )

    async def complete(
        self,
        request: LlmRequest,
        *,
        session_id: int,
        provider_name: str,
        system_prompt: str | None = None,
    ) -> CompleteResult:
        """``system_prompt`` — the code of the prompt the call runs under (``''`` — no prompt,
        ``None`` — do not record); it goes into the call's row on success and on refusal alike."""
        provider = self.get_provider(provider_name)
        request = self._with_defaults(request)
        async with self._semaphore:
            started = time.monotonic()
            try:
                response = await provider.complete(request)
                if request.output_schema is not None and response.finish_reason != "tool_use":
                    validate_structured_output(response, request.output_schema)
            except Exception as exc:  # noqa: BLE001 — the refusal is journaled and raised on
                await _record_failure(
                    session_id=session_id,
                    provider_name=provider_name,
                    model=request.model,
                    system_prompt=system_prompt,
                    exc=exc,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
                raise
            duration_ms = int((time.monotonic() - started) * 1000)
        return await _record_success(
            session_id=session_id,
            provider_name=provider_name,
            # The model comes from the answer: the request may have named it by an alias, while the
            # registry and the prices go by the canonical id the provider returns.
            model=response.model or request.model,
            system_prompt=system_prompt,
            response=response,
            duration_ms=duration_ms,
        )


async def _record_failure(
    *,
    session_id: int,
    provider_name: str,
    model: str,
    system_prompt: str | None,
    exc: BaseException,
    duration_ms: int,
) -> None:
    async with write_scope() as s:
        s.add(
            LlmProvidersCompletion(
                session_id=session_id,
                # The turn an answer would have taken: the timeline places the refusal after the
                # turn it happened on, in the tool loop too.
                turn_index=await next_turn_index(s, session_id),
                provider=provider_name,
                model=model,
                system_prompt=system_prompt,
                status=COMPLETION_STATUS_ERROR,
                error=f"{type(exc).__name__}: {exc}",
                error_type=classify(provider_name, exc),
                usage={},
                duration_ms=duration_ms,
            )
        )


async def _record_success(
    *,
    session_id: int,
    provider_name: str,
    model: str,
    system_prompt: str | None,
    response: LlmResponse,
    duration_ms: int,
) -> CompleteResult:
    async with write_scope() as s:
        turn_index = await next_turn_index(s, session_id)
        completion = LlmProvidersCompletion(
            session_id=session_id,
            turn_index=turn_index,
            provider=provider_name,
            model=model,
            system_prompt=system_prompt,
            status=COMPLETION_STATUS_OK,
            finish_reason=response.finish_reason,
            provider_response_id=response.provider_response_id,
            usage=response.usage.as_jsonb(),
            duration_ms=duration_ms,
        )
        s.add(completion)
        await s.flush()
        rows = [
            LlmProvidersBlock(
                session_id=session_id,
                completion_id=completion.id,
                turn_index=turn_index,
                role=ROLE_ASSISTANT,
                kind=block.type,
                content=block_content(block),
                position=position,
                tool_call_id=block.tool_call_id or None,
                tool_name=block.tool_name or None,
            )
            for position, block in enumerate(response.blocks)
        ]
        s.add_all(rows)
        await s.flush()
    return CompleteResult(
        response=response,
        completion_id=completion.id,
        turn_index=turn_index,
        block_ids=[row.id for row in rows],
    )


llm_client = LlmClient()
llm_client.register_provider(xai.XaiProvider())


__all__ = ["CompleteResult", "LlmClient", "block_content", "classify", "llm_client"]
