"""ORM ``handbook_mount`` — a handbook mounted into a workspace, and what the agent may do with it
there.

Only the person mounts and unmounts; the agent sees the mounted handbooks of its workspace as one
canvas and nothing else. There is no handbook "for every workspace" — only an explicit mount.

``agent_can_edit`` belongs to the mount, not to the handbook: one handbook may be open for writing
in the project that maintains it and read-only in the projects that follow it. It defaults to
``true`` — a person who mounts a handbook is assumed to want the agent to keep it current.

The row is the handbook's entry in the workspace, and ``enabled`` says whether it is mounted right
now. Switching a handbook off keeps the row — and with it the handbook's place in the workspace's
order — so switching it back on puts it where it stood: the person arranges every handbook of the
workspace, the ones in use and the ones set aside, and a switch must not reshuffle that. A handbook
never placed in a workspace has no row and stands after the placed ones. A hard delete of either
side takes the row along.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, text, true
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.handbook.constants import CODE_LEN, SORT_DEFAULT
from src.modules.workspace import models as workspace_models  # noqa: F401 — the FK target in the metadata


class HandbookMount(Base):
    __tablename__ = "handbook_mount"
    # The canvas of a workspace in order; also the child side of the ``workspace_code`` FK.
    __table_args__ = (Index("ix_handbook_mount_workspace_sort", "workspace_code", "sort"),)

    handbook_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("handbook.code", name="fk_handbook_mount_handbook_code", ondelete="CASCADE"),
        primary_key=True,
    )
    workspace_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "workspaces.code", name="fk_handbook_mount_workspace_code", ondelete="CASCADE"
        ),
        primary_key=True,
    )
    sort: Mapped[int] = mapped_column(
        Integer, default=SORT_DEFAULT, server_default=text(str(SORT_DEFAULT))
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    agent_can_edit: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)


__all__ = ["HandbookMount"]
