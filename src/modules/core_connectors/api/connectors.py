"""``GET /connectors`` — the passports of the registered connectors and the reference of their groups.

What can be configured in this installation at all: the service code, the name, the group, the
module that registered it, whether it reports a balance, and which fields an access consists of.
No values and no balances here — those belong to the records (``/accesses``). The registry is read
lazily, at the moment of the request: another module may have registered its connector after the
build.
"""

from __future__ import annotations

from fastapi import APIRouter

from src.modules.core_connectors import service
from src.modules.core_connectors.connectors.groups import ConnectorGroup
from src.modules.core_connectors.connectors.passport import ConnectorPassport

router = APIRouter()


@router.get("/connectors", response_model=list[ConnectorPassport])
async def list_connectors() -> list[ConnectorPassport]:
    return service.passports()


@router.get("/connectors/groups", response_model=list[ConnectorGroup])
async def list_connector_groups() -> list[ConnectorGroup]:
    return service.connector_groups()
