"""The ``.uhdb`` format: its type, its entries, the references its texts carry."""

from __future__ import annotations

import re

from src.modules.core_lookup import registered_types
from src.modules.core_storage.constants import FILE_CODE_PREFIX, IMAGE_CODE_PREFIX
from src.modules.core_transfer.container import ArchiveFormat
from src.modules.core_transfer.refs import ReferenceScheme
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX

ENTITY_HANDBOOK = "handbook"
ENTITY_PAGES = "pages"
ENTITY_FILES = "files"
ROW_ENTITIES = (ENTITY_HANDBOOK, ENTITY_PAGES, ENTITY_FILES)

_CODE = r"[0-9A-F]{10}"

HANDBOOK_ARCHIVE = ArchiveFormat(
    media_type="application/vnd.uroboros.handbook+zip",
    name="uroboros.handbook",
    version=1,
    extension=".uhdb",
    entries=(
        re.compile(rf"rows/({'|'.join(ROW_ENTITIES)})\.jsonl"),
        re.compile(rf"bodies/(handbook|pages)/{_CODE}\.md"),
        re.compile(rf"files/{_CODE}(\.[a-z0-9]{{1,15}})?"),
    ),
)

UPLOAD_CONSUMER = "handbook"


def rows_entry(entity: str) -> str:
    return f"rows/{entity}.jsonl"


def handbook_body_entry(code: str) -> str:
    return f"bodies/handbook/{code}.md"


def page_body_entry(code: str) -> str:
    return f"bodies/pages/{code}.md"


def file_entry(code: str, extension: str) -> str:
    return f"files/{code}{extension}"


# A handbook and its pages share one word and one code space.
REFERENCES = ReferenceScheme(
    [HANDBOOK_CODE_PREFIX, FILE_CODE_PREFIX], aliases={IMAGE_CODE_PREFIX: FILE_CODE_PREFIX}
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


HANDBOOK_TEXTS = ("title", "description")
PAGE_TEXTS = ("title", "description")
FILE_TEXTS = ("title", "description")

# Why an «update» is not offered — keys of the interface's dictionary
# (``handbook.transfer.reason.*``).
REASON_CODE_IS_PAGE = "code_is_page"
REASON_CODE_IS_HANDBOOK = "code_is_handbook"
REASON_PAGE_OTHER_HANDBOOK = "page_other_handbook"
REASON_PARENT_REPLACED = "parent_replaced"
REASON_DEPTH_EXCEEDED = "depth_exceeded"
REASON_FILE_OTHER_CONTENT = "file_other_content"

__all__ = [
    "ENTITY_FILES",
    "ENTITY_HANDBOOK",
    "ENTITY_PAGES",
    "FILE_TEXTS",
    "HANDBOOK_ARCHIVE",
    "HANDBOOK_TEXTS",
    "PAGE_TEXTS",
    "REASON_CODE_IS_HANDBOOK",
    "REASON_CODE_IS_PAGE",
    "REASON_DEPTH_EXCEEDED",
    "REASON_FILE_OTHER_CONTENT",
    "REASON_PAGE_OTHER_HANDBOOK",
    "REASON_PARENT_REPLACED",
    "REFERENCES",
    "ROW_ENTITIES",
    "UPLOAD_CONSUMER",
    "file_entry",
    "handbook_body_entry",
    "outside_references",
    "page_body_entry",
    "rows_entry",
]
