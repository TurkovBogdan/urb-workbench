"""The zone router of core_connectors (the internal zone, no prefix of its own).

Two surfaces: ``/connectors`` — what exists (passports), ``/accesses`` — what we hold (records,
check, balance). The module sets no ``internal_router_prefix``; the path's root is written in the
sub-routers' routes themselves.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.modules.core_connectors.api.accesses import router as accesses_router
from src.modules.core_connectors.api.connectors import router as connectors_router

internal_router = APIRouter()
internal_router.include_router(connectors_router, tags=["connectors"])
internal_router.include_router(accesses_router, tags=["connectors"])

__all__ = ["internal_router"]
