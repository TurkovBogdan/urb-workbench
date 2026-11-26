"""``/accesses`` — access records: the list with statuses, the form, a live check and the polled
state of one record with its balance.

No route lets a secret out: on reading, a set value is replaced by the sentinel ``NOT_CHANGED``;
on writing, the sentinel (or an empty string) means «don't change». Clearing is expressed by an
explicit ``clear`` list — an access record has no «reset to default», which is how the settings
page does it, and the empty string is already taken by «didn't touch».

Live calls (check, state) return the diagnosis **as a value**: a record not ready or a service out
of reach is an ``error`` in the DTO, not a 500 for the whole page.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.core.api import ApiError
from src.core.router import guard
from src.modules.core_connectors import service
from src.modules.core_connectors.access.model import AccessDetail, AccessRow, AccessView
from src.modules.core_connectors.connectors.passport import ConnectorCheck
from src.modules.core_connectors.errors import (
    ACCESS_NOT_FOUND,
    ACCESS_UNDECRYPTABLE,
    CONNECTOR_UNKNOWN,
    AccessUndecryptable,
    UnknownConnector,
)

router = APIRouter()


# The lengths match the ``core_connectors_access`` columns: a value too long must be refused by the
# form check, not fail the insert on Postgres (SQLite ignores the length, so in dev the defect
# would not show).
#
# The body has no default: the connector's first connection always stays the default.
class CreateAccessBody(BaseModel):
    connector: str = Field(max_length=64)
    title: str | None = Field(default=None, max_length=96)
    values: dict[str, str] = {}
    enabled: bool = True


class UpdateAccessBody(BaseModel):
    enabled: bool | None = None
    title: str | None = Field(default=None, max_length=96)
    # Absent — the values are not touched at all: a switch or a title change goes through even for a
    # record whose connector was taken off, since its passport is needed only to write values.
    values: dict[str, str] | None = None
    clear: list[str] = []


@router.get("/accesses", response_model=list[AccessView])
async def list_accesses(connector: str | None = None) -> list[AccessView]:
    """Records with their statuses and no live call; the balance of each is its state."""
    return await service.access_views(connector=connector)


@router.get("/accesses/{access_id}", response_model=AccessDetail)
async def get_access(access_id: int) -> AccessDetail:
    detail = await service.access_detail(access_id)
    if detail is None:
        raise _access_not_found(access_id)
    return detail


@router.post("/accesses", response_model=AccessRow, status_code=201)
@guard("allow_all")
async def create_access(body: CreateAccessBody) -> AccessRow:
    try:
        return await service.create_access(
            connector=body.connector,
            values=body.values,
            enabled=body.enabled,
            title=body.title,
        )
    except UnknownConnector as exc:
        raise _connector_unknown(exc) from None
    except AccessUndecryptable as exc:
        raise ApiError.conflict(str(exc), code=ACCESS_UNDECRYPTABLE) from None


@router.put("/accesses/{access_id}", response_model=AccessRow)
@guard("allow_all")
async def update_access(access_id: int, body: UpdateAccessBody) -> AccessRow:
    try:
        row = await service.update_access(
            access_id,
            enabled=body.enabled,
            title=body.title,
            values=body.values,
            clear=body.clear,
        )
    except UnknownConnector as exc:
        # Values of a record whose connector was taken off: no passport says which fields it has.
        raise _connector_unknown(exc) from None
    except AccessUndecryptable as exc:
        # The master key went missing or changed: saying so plainly is more honest than writing
        # the values in plaintext next to the encrypted ones.
        raise ApiError.conflict(str(exc), code=ACCESS_UNDECRYPTABLE) from None
    if row is None:
        raise _access_not_found(access_id)
    return row


@router.delete("/accesses/{access_id}", status_code=204)
@guard("allow_all")
async def delete_access(access_id: int) -> None:
    await service.delete_access(access_id)


@router.post("/accesses/{access_id}/check", response_model=ConnectorCheck)
@guard("allow_all")
async def check_access(access_id: int) -> ConnectorCheck:
    return await service.check_access(access_id)


@router.get("/accesses/{access_id}/state", response_model=AccessView)
async def access_state(access_id: int) -> AccessView:
    """The record with its status after the balance poll — the page's second step, one per card.
    The view needs the row, so a missing record is a 404 rather than a diagnosis."""
    view = await service.access_state(access_id)
    if view is None:
        raise _access_not_found(access_id)
    return view


def _access_not_found(access_id: int) -> ApiError:
    return ApiError.not_found(
        f"Access record {access_id} not found", code=ACCESS_NOT_FOUND, params={"id": access_id}
    )


def _connector_unknown(exc: UnknownConnector) -> ApiError:
    return ApiError.bad_request(str(exc), code=CONNECTOR_UNKNOWN, params={"connector": exc.service})
