"""The ``.utsk`` format: its type, its entries, the references its texts carry.

One source for the writer, the reader and the plan: a line differing between export and import is
an archive the application cannot read back.
"""

from __future__ import annotations

import re

from sqlalchemy import Column, Integer, MetaData, String, Table

from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.core_lookup import registered_types
from src.modules.core_storage.constants import FILE_CODE_PREFIX, IMAGE_CODE_PREFIX
from src.modules.core_transfer.container import ArchiveFormat
from src.modules.core_transfer.refs import ReferenceScheme
from src.modules.tasks.constants import (
    CODE_LEN,
    JOURNAL_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    NOTE_DESCRIPTION_MAX,
    NOTE_TITLE_MAX,
    SORT_DEFAULT,
    STAGE_CODE_PREFIX,
    TASK_CODE_PREFIX,
)

ENTITY_TASKS = "tasks"
ENTITY_LINKS = "links"
ENTITY_STAGES = "stages"
ENTITY_JOURNAL = "journal"
ENTITY_NOTES = "notes"
ENTITY_FILES = "files"
ROW_ENTITIES = (ENTITY_TASKS, ENTITY_LINKS, ENTITY_STAGES, ENTITY_JOURNAL, ENTITY_NOTES, ENTITY_FILES)

_CODE = r"[0-9A-F]{10}"

# Version 2 is the version of the code words: an archive of version 1 quotes the retired ones in its
# texts, and the import refuses it rather than bring them in. The entries are those of version 1.
TASK_ARCHIVE = ArchiveFormat(
    media_type="application/vnd.uroboros.task+zip",
    name="uroboros.task",
    version=2,
    extension=".utsk",
    entries=(
        re.compile(rf"rows/({'|'.join(ROW_ENTITIES)})\.jsonl"),
        re.compile(rf"bodies/notes/{_CODE}\.md"),
        re.compile(rf"files/{_CODE}(\.[a-z0-9]{{1,15}})?"),
    ),
)

UPLOAD_CONSUMER = "tasks"


def rows_entry(entity: str) -> str:
    return f"rows/{entity}.jsonl"


def note_body_entry(code: str) -> str:
    return f"bodies/notes/{code}.md"


def file_entry(code: str, extension: str) -> str:
    return f"files/{code}{extension}"


class ArchivedHalf:
    """A half of a ``rows/notes.jsonl`` row as ``core_transfer.rows`` reads a model: a table's name
    and its columns."""

    def __init__(self, table: Table) -> None:
        self.__table__ = table
        self.__tablename__ = table.name


# The archive keeps a note as two halves, the way the tables stood when format 1 was set: the task's
# link and the document, whose text goes to ``bodies/notes/<CODE>.md``. The note is one row now, and
# the archive stays as it was. These are the halves' columns with their defaults — the writer takes
# its keys from them, the plan checks by them.
_NOTE_HALVES = MetaData()
NOTE_LINK = ArchivedHalf(
    Table(
        "tasks_note",
        _NOTE_HALVES,
        Column("note_code", String(CODE_LEN), nullable=False),
        Column("task_code", String(CODE_LEN), nullable=False),
        Column("sort", Integer, nullable=False, default=SORT_DEFAULT),
        Column("created_at", timestamp(), nullable=False, default=utc_now),
    )
)
NOTE_DOCUMENT = ArchivedHalf(
    Table(
        "notes",
        _NOTE_HALVES,
        Column("code", String(CODE_LEN), nullable=False),
        Column("title", String(NOTE_TITLE_MAX), nullable=False),
        Column("description", String(NOTE_DESCRIPTION_MAX), nullable=False, default=""),
        Column("created_at", timestamp(), nullable=False, default=utc_now),
        Column("updated_at", timestamp(), nullable=False, default=utc_now),
    )
)


# The words whose codes an import carries over: the archive holds each of these entities.
REFERENCES = ReferenceScheme(
    [TASK_CODE_PREFIX, STAGE_CODE_PREFIX, JOURNAL_CODE_PREFIX, NOTE_CODE_PREFIX, FILE_CODE_PREFIX],
    aliases={IMAGE_CODE_PREFIX: FILE_CODE_PREFIX},
)


def outside_references() -> ReferenceScheme:
    """Every word a text may point out of the archive with — named in the manifest, never followed.

    The words are the lookup's: each module registers its own from ``configure()``, after this
    file is imported, so the scheme is built when an export asks for it.
    """
    return ReferenceScheme(
        [kind.prefix for kind in registered_types()],
        aliases={IMAGE_CODE_PREFIX: FILE_CODE_PREFIX},
    )


# The fields where a reference means a reference — what a person or the agent wrote.
TASK_TEXTS = ("title", "description", "context", "constraints", "criteria", "plan", "progress", "result")
STAGE_TEXTS = ("title", "description", "body", "evidence")
JOURNAL_TEXTS = ("title", "body", "resolution")
NOTE_TEXTS = ("title", "description")
FILE_TEXTS = ("title", "description")

# Why an «update» is not offered — keys of the interface's dictionary (``tasks.transfer.reason.*``).
REASON_TASK_OTHER_WORKSPACE = "task_other_workspace"
REASON_NOTE_OTHER_TASK = "note_other_task"
REASON_FILE_OTHER_CONTENT = "file_other_content"

__all__ = [
    "ArchivedHalf",
    "ENTITY_FILES",
    "ENTITY_JOURNAL",
    "ENTITY_LINKS",
    "ENTITY_NOTES",
    "ENTITY_STAGES",
    "ENTITY_TASKS",
    "FILE_TEXTS",
    "JOURNAL_TEXTS",
    "NOTE_DOCUMENT",
    "NOTE_LINK",
    "NOTE_TEXTS",
    "REASON_FILE_OTHER_CONTENT",
    "REASON_NOTE_OTHER_TASK",
    "REASON_TASK_OTHER_WORKSPACE",
    "REFERENCES",
    "ROW_ENTITIES",
    "STAGE_TEXTS",
    "TASK_ARCHIVE",
    "TASK_TEXTS",
    "UPLOAD_CONSUMER",
    "file_entry",
    "note_body_entry",
    "outside_references",
    "rows_entry",
]
