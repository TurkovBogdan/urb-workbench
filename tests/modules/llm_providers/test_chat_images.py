"""Pictures in a chat: taken into the storage, held by the chat, sent to the model, replayed in the
history; every refusal by its code, with nothing written."""

from __future__ import annotations

import base64
import io
from datetime import timedelta

import pytest
from PIL import Image

from src.modules.core_storage.errors import FileNotFound
from src.modules.core_storage.services import files
from src.modules.core_storage.services.cleanup import purge_expired
from src.modules.core_storage.services.ownership import file_owners
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import IMAGE_STORE
from src.modules.llm_providers.crud.block import block_list_by_session
from src.modules.llm_providers.crud.llm_model import model_upsert_many
from src.modules.llm_providers.crud.session import session_delete_by_id
from src.modules.llm_providers.errors import (
    IMAGE_MODEL_REFUSES,
    IMAGE_NOT_STORED,
    IMAGE_TOO_LARGE,
    IMAGE_TOO_MANY,
    IMAGE_UNREADABLE,
    TURN_EMPTY,
)
from src.modules.llm_providers.services.images import ImageLimits
from src.modules.llm_providers.storage import session_owner
from tests.modules.llm_providers.conftest import image_bytes, xai_payload

pytestmark = pytest.mark.db

_BASE = "/llm-providers"


@pytest.fixture
def limits(monkeypatch):
    def set_limits(**values):
        monkeypatch.setattr(llm_client, "image_limits", ImageLimits(**values))

    set_limits()
    return set_limits


async def _chat(client, model: str = "grok-4.3") -> int:
    await model_upsert_many([{"provider": "xai", "model": model}])
    return (await client.post(f"{_BASE}/sessions", json={"model": model})).json()["id"]


def _files(*images: bytes, name: str = "shot.png"):
    return [("images", (f"{i}-{name}", data, "image/png")) for i, data in enumerate(images)]


def _stored_files(storage) -> list:
    return [path for path in storage.store_dir(IMAGE_STORE).rglob("*") if path.is_file()]


async def test_an_image_goes_to_storage_held_by_the_chat_and_to_the_model_as_base64(
    client, xai_access, xai_answers, storage, limits
):
    sent = xai_answers(xai_payload("text"))
    chat = await _chat(client)
    picture = image_bytes((64, 48))

    turn = await client.post(
        f"{_BASE}/sessions/{chat}/turns", data={"text": "что это?"}, files=_files(picture)
    )

    assert turn.status_code == 200
    content = sent[0]["input"][0]["content"]
    assert content[0] == {"type": "input_text", "text": "что это?"}
    assert content[1]["type"] == "input_image"
    assert content[1]["image_url"] == "data:image/png;base64," + base64.b64encode(picture).decode()
    image_block = [b for b in await block_list_by_session(chat) if b.kind == "image"][0]
    code = image_block.content["storage_code"]
    assert "data" not in image_block.content and "base64" not in str(image_block.content)
    stored = await files.file_get(code)
    assert stored.store == IMAGE_STORE == "public"
    assert files.file_path(stored).read_bytes() == picture
    assert [place.owner for place in await file_owners(code)] == [session_owner(chat)]
    detail = (await client.get(f"{_BASE}/sessions/{chat}")).json()
    shown = [b for b in detail["blocks"] if b["kind"] == "image"][0]["content"]
    assert shown["url"] == f"/storage/public/{code}"
    assert (shown["width"], shown["height"], shown["filename"]) == (64, 48, "0-shot.png")


async def test_history_images_are_resent_every_turn(
    client, xai_access, xai_answers, storage, limits
):
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client)

    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "a"}, files=_files(image_bytes()))
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "b"})

    first_user = sent[1]["input"][0]
    assert [part["type"] for part in first_user["content"]] == ["input_text", "input_image"]
    assert sent[1]["input"][-1] == {"role": "user", "content": "b"}


async def test_image_without_text_is_a_turn_and_names_the_chat(
    client, xai_access, xai_answers, storage, limits
):
    sent = xai_answers(xai_payload("text"))
    chat = (await client.post(f"{_BASE}/sessions", json={})).json()["id"]

    turn = await client.post(
        f"{_BASE}/sessions/{chat}/turns", data={"model": "grok-4.3"}, files=_files(image_bytes())
    )

    assert turn.status_code == 200
    assert [part["type"] for part in sent[0]["input"][0]["content"]] == ["input_image"]
    detail = (await client.get(f"{_BASE}/sessions/{chat}")).json()
    assert detail["session"]["title"] == "Image"


async def test_a_big_image_is_stored_whole_but_sent_prepared(
    client, xai_access, xai_answers, storage, limits
):
    limits(max_side=500)
    sent = xai_answers(xai_payload("text"))
    chat = await _chat(client)
    picture = image_bytes((2000, 1000), fmt="WEBP")

    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(picture))

    url = sent[0]["input"][0]["content"][1]["image_url"]
    media_type, data = url.removeprefix("data:").split(";base64,")
    assert media_type in ("image/jpeg", "image/png")
    assert Image.open(io.BytesIO(base64.b64decode(data))).size == (500, 250)
    block = [b for b in await block_list_by_session(chat) if b.kind == "image"][0]
    stored = await files.file_get(block.content["storage_code"])
    assert files.file_path(stored).read_bytes() == picture


async def test_empty_turn_is_422_by_its_code(client, xai_access, storage, limits):
    chat = await _chat(client)

    response = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "   "})

    assert (response.status_code, response.json()["code"]) == (422, TURN_EMPTY)
    assert await block_list_by_session(chat) == []


async def test_too_many_images_are_refused_before_anything_is_stored(
    client, xai_access, storage, limits
):
    limits(max_per_message=2)
    chat = await _chat(client)

    response = await client.post(
        f"{_BASE}/sessions/{chat}/turns",
        data={"text": "x"},
        files=_files(image_bytes((10, 10)), image_bytes((11, 11)), image_bytes((12, 12))),
    )

    assert (response.status_code, response.json()["code"], response.json()["params"]) == (
        422,
        IMAGE_TOO_MANY,
        {"max": 2},
    )
    assert await block_list_by_session(chat) == []
    assert _stored_files(storage) == []


async def test_an_upload_over_the_ceiling_is_refused(client, xai_access, storage, limits):
    limits(upload_max_mb=1)
    chat = await _chat(client)
    heavy = image_bytes((10, 10)) + b"\0" * (1024 * 1024)

    response = await client.post(
        f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(heavy)
    )

    assert (response.status_code, response.json()["code"], response.json()["params"]) == (
        422,
        IMAGE_TOO_LARGE,
        {"name": "0-shot.png", "max_mb": 1},
    )
    assert await block_list_by_session(chat) == []
    assert _stored_files(storage) == []


async def test_not_a_picture_is_409_and_leaves_no_line(client, xai_access, storage, limits):
    chat = await _chat(client)

    response = await client.post(
        f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(b"%PDF-1.4 nope")
    )

    assert (response.status_code, response.json()["code"], response.json()["params"]) == (
        409,
        IMAGE_UNREADABLE,
        {"name": "0-shot.png"},
    )
    assert await block_list_by_session(chat) == []
    assert _stored_files(storage) == []


async def test_a_model_that_says_it_takes_no_images_refuses_them(
    client, xai_access, storage, limits
):
    await model_upsert_many([{"provider": "xai", "model": "blind", "input_image": False}])
    chat = (await client.post(f"{_BASE}/sessions", json={"model": "blind"})).json()["id"]

    response = await client.post(
        f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(image_bytes())
    )

    assert (response.status_code, response.json()["code"], response.json()["params"]) == (
        409,
        IMAGE_MODEL_REFUSES,
        {"model": "blind"},
    )
    assert await block_list_by_session(chat) == []


async def test_history_images_reach_a_model_switched_to_one_without_images_as_a_line(
    client, xai_access, xai_answers, storage, limits
):
    """The model was changed mid-chat to one that takes no pictures: the earlier turns' pictures go
    to it as a line, otherwise its first turn would refuse on someone else's picture."""
    await model_upsert_many([{"provider": "xai", "model": "blind", "input_image": False}])
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client)
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "a"}, files=_files(image_bytes()))
    code = [b for b in await block_list_by_session(chat) if b.kind == "image"][0].content[
        "storage_code"
    ]

    await client.patch(f"{_BASE}/sessions/{chat}", json={"model": "blind"})
    turn = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "b"})

    assert turn.status_code == 200
    assert sent[1]["model"] == "blind"
    first_user = sent[1]["input"][0]["content"]
    assert isinstance(first_user, str)
    assert first_user.startswith(f"a[picture {code} ")
    assert "input_image" not in str(sent[1]["input"])


async def test_an_image_lost_from_storage_becomes_a_note_instead_of_closing_the_chat(
    client, xai_access, xai_answers, storage, limits
):
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client)
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "a"}, files=_files(image_bytes()))
    block = [b for b in await block_list_by_session(chat) if b.kind == "image"][0]
    stored = await files.file_get(block.content["storage_code"])
    files.file_path(stored).unlink()

    turn = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "b"})

    assert turn.status_code == 200
    first_user = sent[1]["input"][0]["content"]
    assert isinstance(first_user, str)
    assert first_user.startswith(f"a[picture {stored.code} ")


async def test_an_image_of_an_old_storage_shows_without_an_address_and_does_not_close_the_chat(
    client, xai_access, xai_answers, storage, limits
):
    """A journal block with a code of an earlier storage (16 characters, store ``llm``): the chat
    opens, the picture has no address, the turn goes on with a note instead of the picture."""
    from src.core.database import write_scope
    from src.modules.llm_providers.models import LlmProvidersBlock

    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client)
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "a"}, files=_files(image_bytes()))
    block = [b for b in await block_list_by_session(chat) if b.kind == "image"][0]
    old = {**block.content, "storage_code": "286b31d01d594f9a", "store": "llm", "extension": ".png"}
    async with write_scope() as s:
        row = await s.get(LlmProvidersBlock, block.id)
        row.content = old

    detail = await client.get(f"{_BASE}/sessions/{chat}")
    turn = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "b"})

    assert detail.status_code == 200
    shown = [b for b in detail.json()["blocks"] if b["kind"] == "image"][0]["content"]
    assert shown["url"] is None and shown["storage_code"] == "286b31d01d594f9a"
    assert turn.status_code == 200
    assert sent[1]["input"][0]["content"].startswith("a[picture 286b31d01d594f9a ")


async def test_an_image_over_the_storage_ceiling_is_409_and_leaves_no_line(
    client, xai_access, storage, limits, monkeypatch
):
    """The storage's ceiling (``max_file_size_mb``) below the chat's upload limit — the refusal is
    named, not a 500."""
    from src.modules.core_storage import settings as storage_settings

    class Tiny:
        cleanup_after_hours, cleanup_limit, max_file_size_mb = 48, 0, 1

    monkeypatch.setattr(storage_settings, "_current", Tiny())
    chat = await _chat(client)
    buffer = io.BytesIO()
    Image.effect_noise((1024, 1024), 64).convert("RGB").save(buffer, format="PNG")
    big = buffer.getvalue()
    assert len(big) > 1024 * 1024

    response = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(big))

    assert (response.status_code, response.json()["code"], response.json()["params"]) == (
        409,
        IMAGE_NOT_STORED,
        {"name": "0-shot.png"},
    )
    assert await block_list_by_session(chat) == []
    assert _stored_files(storage) == []


async def _chat_with_image(client, picture: bytes) -> tuple[int, str]:
    chat = await _chat(client)
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "x"}, files=_files(picture))
    image_block = [b for b in await block_list_by_session(chat) if b.kind == "image"][0]
    return chat, image_block.content["storage_code"]


async def test_deleting_a_chat_releases_its_files_and_the_cleanup_removes_them(
    client, xai_access, xai_answers, storage, limits
):
    xai_answers(xai_payload("text"))
    chat, code = await _chat_with_image(client, image_bytes())
    stored = await files.file_get(code)

    deleted = await client.delete(f"{_BASE}/sessions/{chat}")

    assert deleted.status_code == 204
    with pytest.raises(FileNotFound):
        await files.file_get(code)
    released = await file_owners(code, include_deleted=True)
    assert [(place.owner, place.deleted_at is not None) for place in released] == [
        (session_owner(chat), True)
    ]
    # Marked, not removed: the bytes wait for the cleanup's term.
    assert files.file_path(stored).exists()
    assert (await purge_expired(timedelta(hours=48), 0)).purged == 0

    assert (await purge_expired(timedelta(0), 0)).purged == 1
    assert not files.file_path(stored).exists()
    with pytest.raises(FileNotFound):
        await files.file_get(code, include_deleted=True)


async def test_an_image_another_chat_holds_survives_the_deletion(
    client, xai_access, xai_answers, storage, limits
):
    xai_answers(xai_payload("text"), xai_payload("text"))
    picture = image_bytes((40, 30))
    first, code = await _chat_with_image(client, picture)
    second, same = await _chat_with_image(client, picture)
    assert same == code

    await client.delete(f"{_BASE}/sessions/{first}")

    assert (await files.file_get(code)).deleted_at is None
    assert [place.owner for place in await file_owners(code)] == [session_owner(second)]
    assert (await purge_expired(timedelta(0), 0)).purged == 0


async def test_deleting_an_unknown_chat_is_404_and_lets_go_of_nothing_held(
    client, xai_access, xai_answers, storage, limits
):
    xai_answers(xai_payload("text"))
    chat, code = await _chat_with_image(client, image_bytes())

    answer = await client.delete(f"{_BASE}/sessions/{chat + 1000}")

    assert answer.status_code == 404
    assert [place.owner for place in await file_owners(code)] == [session_owner(chat)]


async def test_deleting_a_chat_again_lets_go_of_places_a_crash_left_behind(
    client, xai_access, xai_answers, storage, limits
):
    """The row went, the process died before the release: the places stay held by a chat that is
    gone, and the second deletion — a 404 — is what lets them go."""
    xai_answers(xai_payload("text"))
    chat, code = await _chat_with_image(client, image_bytes())
    assert await session_delete_by_id(chat)

    answer = await client.delete(f"{_BASE}/sessions/{chat}")

    assert answer.status_code == 404
    assert await file_owners(code) == []
    assert (await files.file_get(code, include_deleted=True)).deleted_at is not None
