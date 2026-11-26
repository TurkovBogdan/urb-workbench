"""Chat pictures in ``core_storage``: taking a file in and letting a deleted chat's files go.

A picture is decoded first (``services/images.py``): bytes that are not a picture never reach the
storage. It lies in the public store — the chat's timeline shows it by a direct link, and
``core_storage_view`` serves it with ``nosniff`` and a sandbox for anything that could run script.
The chat holds the file: the owner is ``llm_providers_session`` / the session id. One picture in
two chats is one file with two owners (the storage deduplicates).

A deleted chat lets go of all its places in files (``release_chat_files``): a file nobody holds any
more is marked, and the ``core_storage`` cleanup removes it after its term. A picture another chat
also holds is not touched by the deletion.
"""

from __future__ import annotations

from typing import Any

from src.modules.core_storage.dto import Owner
from src.modules.core_storage.names import split_filename
from src.modules.core_storage.services.ownership import owner_release_everywhere
from src.modules.core_storage.services.registration import file_register_bytes
from src.modules.llm_providers.constants import IMAGE_OWNER_TYPE, IMAGE_STORE, KIND_IMAGE
from src.modules.llm_providers.services.images import image_size


def session_owner(session_id: int) -> Owner:
    return Owner(type=IMAGE_OWNER_TYPE, id=str(session_id))


async def store_chat_image(data: bytes, *, session_id: int, filename: str) -> dict[str, Any]:
    """Take a chat picture into the storage → the content of an ``image`` block (a link, no
    bytes).

    :raises ImageRefused: the bytes do not decode as a picture — nothing reached the storage.
    :raises FileTooLarge: the picture is over the storage's ceiling.
    """
    width, height = image_size(data)
    file = await file_register_bytes(
        data,
        store=IMAGE_STORE,
        owner=session_owner(session_id),
        filename=_keepable_name(filename),
    )
    return {
        "type": KIND_IMAGE,
        "storage_code": file.code,
        "store": file.store,
        "extension": file.extension,
        "mime": file.mime,
        "width": width,
        "height": height,
        "filename": filename,
    }


async def release_chat_files(session_id: int) -> int:
    """Let go of every place of a deleted chat → how many places were let go.

    Called after the chat's row is deleted, not before: a turn that managed to put a picture in
    between the release and the deletion would leave the file held by a chat that no longer exists.
    """
    return await owner_release_everywhere(IMAGE_OWNER_TYPE, str(session_id))


def _keepable_name(filename: str) -> str:
    """The name, if the storage can keep it; otherwise the file lies without a name — the name
    stays in the journal's block."""
    try:
        split_filename(filename)
    except ValueError:
        return ""
    return filename


__all__ = ["release_chat_files", "session_owner", "store_chat_image"]
