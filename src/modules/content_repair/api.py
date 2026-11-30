"""HTTP API of ``content_repair`` (mounted at ``/internal/content-repair`` — see ``module.py``).

- ``GET /overview`` — what the page shows on entry: the content version and the rows of each kind.
  It starts nothing.
- ``POST /runs`` — the copy of the installation, then the map of codes and the plan. A refused
  copy is 409 ``content_repair.backup.refused`` and no run.
- ``POST /runs/{code}/pieces`` — the next rows of a kind; 404 ``content_repair.run.not_found`` when
  the run is gone (another run, a restart).

Both writes are refused to a page of another site: the run takes a copy and rewrites every text.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.core.api import ApiError
from src.core.backup import BackupRefused
from src.core.router.origin import same_origin_only
from src.modules.content_repair import runs
from src.modules.content_repair.dto import (
    KindTotal,
    OverviewOut,
    PieceBody,
    PieceOut,
    PlannedKind,
    RunOut,
    SkippedOut,
)
from src.modules.content_repair.errors import BACKUP_REFUSED, KIND_NOT_FOUND, RUN_NOT_FOUND

router = APIRouter()


@router.get("/overview")
async def overview() -> OverviewOut:
    totals = await runs.kind_totals()
    return OverviewOut(
        content_version=await runs.content_version(),
        kinds=[KindTotal(kind=kind, total=total) for kind, total in totals.items()],
    )


@router.post("/runs", dependencies=[Depends(same_origin_only)])
async def start_run() -> RunOut:
    try:
        run = await runs.run_start()
    except BackupRefused as refusal:
        raise ApiError.conflict(
            f"The copy of the installation was not taken, so the run did not start: {refusal}",
            code=BACKUP_REFUSED,
            params={"reason": str(refusal)},
        ) from refusal
    return RunOut(
        code=run.code,
        backup=str(run.backup),
        kinds=[
            PlannedKind(kind=key, total=progress.total, piece_rows=progress.kind.piece_rows)
            for key, progress in run.kinds.items()
        ],
    )


@router.post("/runs/{run_code}/pieces", dependencies=[Depends(same_origin_only)])
async def run_piece(run_code: str, payload: PieceBody) -> PieceOut:
    try:
        piece = await runs.run_piece(run_code, payload.kind, limit=payload.limit)
    except runs.RunNotFoundError as error:
        raise ApiError.not_found(
            f"Run {run_code} is gone: another run took its place, or the server restarted",
            code=RUN_NOT_FOUND,
            params={"code": run_code},
        ) from error
    except runs.UnknownKindError as error:
        raise ApiError.bad_request(
            f"The run walks no kind {payload.kind!r}",
            code=KIND_NOT_FOUND,
            params={"kind": payload.kind},
        ) from error
    return PieceOut(
        kind=piece.kind,
        processed=piece.processed,
        fixed=piece.fixed,
        skipped=[
            SkippedOut(
                kind=text.kind,
                codes=list(text.codes),
                field=text.field,
                references=text.references,
                length=text.length,
                limit=text.limit,
            )
            for text in piece.skipped
        ],
        done=piece.done,
        finished=piece.finished,
    )


__all__ = ["router"]
