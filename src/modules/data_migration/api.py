"""HTTP API of ``data_migration`` (mounted at ``/internal/data-migration`` — see ``module.py``).

- ``POST /uploads?filename=`` — the archive as the request body, into the module's temporary
  folder; ``DELETE /uploads/{id}`` gives it back unimported.
- ``POST /runs`` — the archive checked whole, the copy of the installation, the plan. A refused
  archive is 400 with its ``data_migration.archive.*`` code, and its upload is removed; a refused
  copy is 409 ``data_migration.backup.refused`` and no run.
- ``POST /runs/{code}/pieces`` — the next rows; 404 ``data_migration.run.not_found`` when the run
  is gone (another run, a restart, a failed piece).

Nothing runs on reading: the page starts a run by the person's click. Every write is refused to a
page of another site: an upload is a body a simple request can carry, and a run writes the base.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from src.core.api import ApiError
from src.core.backup import BackupRefused
from src.core.router.origin import same_origin_only
from src.modules.core_transfer.errors import UPLOAD_NOT_FOUND, TransferError
from src.modules.data_migration import runs
from src.modules.data_migration.archive import ArchiveRefused
from src.modules.data_migration.dto import (
    ArchiveOut,
    PieceOut,
    PlannedTable,
    RunBody,
    RunOut,
    UploadOut,
)
from src.modules.data_migration.errors import BACKUP_REFUSED, RUN_NOT_FOUND

router = APIRouter()

_NAME_MAX = 255


def _upload_refusal(error: TransferError) -> ApiError:
    if error.code == UPLOAD_NOT_FOUND:
        return ApiError.not_found(str(error), code=error.code, params=error.params)
    return ApiError.bad_request(str(error), code=error.code, params=error.params)


@router.post("/uploads", dependencies=[Depends(same_origin_only)])
async def upload_archive(
    request: Request, filename: Annotated[str, Query(max_length=_NAME_MAX)] = ""
) -> UploadOut:
    try:
        stored = await runs.UPLOADS.take(request.stream(), filename)
    except TransferError as error:
        raise _upload_refusal(error) from error
    return UploadOut(upload_id=stored.upload_id, file_name=stored.file_name, size=stored.size)


@router.delete("/uploads/{upload_id}", status_code=204, dependencies=[Depends(same_origin_only)])
async def drop_upload(upload_id: str) -> Response:
    runs.UPLOADS.drop(upload_id)
    return Response(status_code=204)


@router.post("/runs", dependencies=[Depends(same_origin_only)])
async def start_run(body: RunBody) -> RunOut:
    try:
        run = await runs.run_start(body.upload_id)
    except TransferError as error:
        raise _upload_refusal(error) from error
    except ArchiveRefused as refusal:
        raise ApiError.bad_request(
            str(refusal), code=refusal.code, params=refusal.params
        ) from refusal
    except BackupRefused as refusal:
        raise ApiError.conflict(
            f"The copy of the installation was not taken, so the import did not start: {refusal}",
            code=BACKUP_REFUSED,
            params={"reason": str(refusal)},
        ) from refusal
    snapshot = run.snapshot
    return RunOut(
        code=run.code,
        backup=str(run.backup),
        archive=ArchiveOut(
            file_name=snapshot.file_name or run.upload.file_name,
            archive_id=snapshot.archive_id,
            created_at=snapshot.created_at,
            install_id=snapshot.install_id,
            app_version=snapshot.app_version,
        ),
        tables=[
            PlannedTable(table=progress.table.name, total=progress.total)
            for progress in run.tables
        ],
    )


@router.post("/runs/{run_code}/pieces", dependencies=[Depends(same_origin_only)])
async def run_piece(run_code: str) -> PieceOut:
    try:
        piece = await runs.run_piece(run_code)
    except runs.RunNotFoundError as error:
        raise ApiError.not_found(
            f"Run {run_code} is gone: another run took its place, the server restarted, or a "
            "piece of it failed",
            code=RUN_NOT_FOUND,
            params={"code": run_code},
        ) from error
    return PieceOut(
        table=piece.table,
        processed=piece.processed,
        added=piece.added,
        skipped=piece.skipped,
        missing=piece.missing,
        dangling=piece.dangling,
        done=piece.done,
        finished=piece.finished,
    )


__all__ = ["router"]
