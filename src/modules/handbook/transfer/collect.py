"""Export of a handbook into a ``.uhdb`` archive — the whole of it, reading only.

What goes: the handbook with its rules, every page of every level with its code, segment, parent
and place — the deleted ones too, with their marks, so the bin travels with the tree — and every
file a page holds, the bytes too. What does not: the mounts (one installation's layout), a file
the file manager deleted.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ulid import ULID

from src.core.utils.date import datetime_to_agent
from src.core.version import app_version
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.core_storage.services.files import file_path
from src.modules.core_transfer.container import ArchiveWriter
from src.modules.core_transfer.install import install_id
from src.modules.core_transfer.manifest import Manifest, ManifestRoot, ManifestSource
from src.modules.core_transfer.naming import archive_file_name
from src.modules.core_transfer.rows import row_to_json
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import transfer as transfer_crud
from src.modules.handbook.files import handbook_file_views
from src.modules.handbook.transfer.constants import (
    ENTITY_FILES,
    ENTITY_HANDBOOK,
    ENTITY_PAGES,
    FILE_TEXTS,
    HANDBOOK_ARCHIVE,
    HANDBOOK_TEXTS,
    PAGE_TEXTS,
    file_entry,
    handbook_body_entry,
    outside_references,
    page_body_entry,
    rows_entry,
)


@dataclass(frozen=True)
class ExportedArchive:
    path: Path
    file_name: str
    manifest: Manifest


async def export_handbook(code: str, path: Path) -> ExportedArchive:
    """Write the archive of a handbook, a deleted one too; ``LookupError`` — no such handbook."""
    handbook = await handbook_crud.handbook_get(code, include_deleted=True)
    if handbook is None:
        raise LookupError(code)
    pages = await transfer_crud.pages_of(handbook.code)
    files = [view for page in pages for view in await handbook_file_views(page.code)]

    texts: list[str | None] = [getattr(handbook, field) for field in HANDBOOK_TEXTS] + [
        handbook.body
    ]
    with ArchiveWriter(path, HANDBOOK_ARCHIVE) as archive:
        archive.add_rows(rows_entry(ENTITY_HANDBOOK), [row_to_json(handbook, omit=("body",))])
        archive.add_text(handbook_body_entry(handbook.code), handbook.body)

        archive.add_rows(
            rows_entry(ENTITY_PAGES), [row_to_json(page, omit=("body",)) for page in pages]
        )
        for page in pages:
            archive.add_text(page_body_entry(page.code), page.body)
            texts += [getattr(page, field) for field in PAGE_TEXTS] + [page.body]

        file_rows: list[dict[str, Any]] = []
        written: set[str] = set()
        for view in files:
            entry = file_entry(view.stored.code, view.stored.extension)
            file_rows.append({
                "binding": row_to_json(view.binding),
                "stored": {
                    "sha256": view.stored.sha256,
                    "size": view.stored.size,
                    "mime": view.stored.mime,
                    "type": view.stored.type,
                    "extension": view.stored.extension,
                    "created_at": datetime_to_agent(view.stored.created_at),
                },
                "name": f"{view.original_filename}{view.original_extension}",
                "entry": entry,
            })
            texts += [getattr(view.binding, field) for field in FILE_TEXTS]
            if entry not in written:
                archive.add_file(entry, file_path(view.stored))
                written.add(entry)
        archive.add_rows(rows_entry(ENTITY_FILES), file_rows)

        present = {
            HANDBOOK_CODE_PREFIX: {handbook.code, *(page.code for page in pages)},
            FILE_CODE_PREFIX: {view.stored.code for view in files},
        }
        outside = outside_references()
        mentioned: set[tuple[str, str]] = set()
        for text in texts:
            mentioned |= outside.collect(text)
        manifest = archive.finish(
            archive_id=str(ULID()),
            source=ManifestSource(install_id=await install_id(), app_version=app_version()),
            root=ManifestRoot(
                code=handbook.code, title=handbook.title, extra={"segment": handbook.segment}
            ),
            counts={
                ENTITY_PAGES: len(pages),
                "deleted_pages": sum(1 for page in pages if page.deleted_at is not None),
                ENTITY_FILES: len(file_rows),
            },
            dangling_refs=sorted(
                f"{word}@{code}" for word, code in mentioned if code not in present.get(word, set())
            ),
        )

    return ExportedArchive(
        path=path,
        file_name=archive_file_name(
            handbook.title,
            fallback=f"handbook-{handbook.segment}",
            extension=HANDBOOK_ARCHIVE.extension,
        ),
        manifest=manifest,
    )


__all__ = ["ExportedArchive", "export_handbook"]
