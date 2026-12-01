"""The edges of the text fields: one short of the limit, at it, one over — how a character made of
several counts, and which control characters a field takes.

A size is a refusal of the CRUD, never a cut, and it counts **code points**: the limits are promised
to the agent in words (96 / 512 / 1024), so they are literals here — the description and the code
parting ways is the breakage. An empty string, spaces and an omitted field are three meanings that
must not be confused: ``""`` erases, ``None`` keeps.
"""

from __future__ import annotations

import pytest

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.errors import FIELD_CONTROL_CHARACTER, FIELD_TOO_LONG, ResearchRuleError
from src.modules.research.services import body as body_service

pytestmark = pytest.mark.db

TITLE = 96
DESCRIPTION = 512
BRIEF = 1024


async def _research() -> str:
    return (await research_crud.research_create(title="R")).code


async def _stored(entity: str, field: str, value: str) -> str:
    """Make an entity with one field filled and read back how it was kept."""
    if entity == "research":
        row = await research_crud.research_create(**{"title": "T", field: value})
        return getattr(await research_crud.research_get(row.code), field)
    if entity == "group":
        row = await group_crud.group_create(**{"title": "T", field: value})
        return getattr(await group_crud.group_get(row.code), field)
    if entity == "area":
        row = await area_crud.area_create(**{"research_code": await _research(), "title": "T", field: value})
        return getattr(await area_crud.area_get(row.code), field)
    row = await note_crud.note_create(**{"research_code": await _research(), "kind": "idea", "title": "T", field: value})
    return getattr(await note_crud.note_get(row.code), field)


FIELDS = [
    ("research", "title", TITLE),
    ("research", "description", DESCRIPTION),
    ("area", "title", TITLE),
    ("area", "description", DESCRIPTION),
    ("area", "objective", BRIEF),
    ("area", "scope", BRIEF),
    ("area", "expectations", BRIEF),
    ("note", "title", TITLE),
    ("note", "description", DESCRIPTION),
    ("group", "title", TITLE),
    ("group", "description", DESCRIPTION),
]
IDS = [f"{entity}-{field}" for entity, field, _ in FIELDS]


@pytest.mark.parametrize(("entity", "field", "limit"), FIELDS, ids=IDS)
async def test_a_field_at_its_limit_or_short_of_it_is_kept_whole(db, entity, field, limit):
    for value in ("щ" * (limit - 1), "щ" * limit):
        assert await _stored(entity, field, value) == value


@pytest.mark.parametrize(("entity", "field", "limit"), FIELDS, ids=IDS)
async def test_a_field_one_over_its_limit_is_refused_naming_the_numbers(db, entity, field, limit):
    with pytest.raises(ResearchRuleError) as refused:
        await _stored(entity, field, "щ" * limit + "Ω")

    assert refused.value.code == FIELD_TOO_LONG
    assert (refused.value.params["limit"], refused.value.params["length"]) == (limit, limit + 1)
    assert f"the limit is {limit} — shorten it by 1" in str(refused.value)


async def test_the_brief_is_wider_than_the_description(db):
    research = await _research()
    area = await area_crud.area_create(
        research_code=research, title="A", description="b" * DESCRIPTION, objective="b" * BRIEF
    )

    assert (len(area.description), len(area.objective)) == (DESCRIPTION, BRIEF)
    with pytest.raises(ResearchRuleError, match="Area description is 1024 characters long"):
        await area_crud.area_create(research_code=research, title="A", description="b" * BRIEF)


async def test_the_limit_counts_code_points_not_bytes(db):
    title = "🙂" * TITLE

    stored = await _stored("research", "title", title)

    assert stored == title and len(stored.encode("utf-8")) == 384


@pytest.mark.parametrize(
    "title",
    ["a" * (TITLE - 1) + "e" + "́", "x" * (TITLE - 2) + "\U0001f468‍\U0001f469‍\U0001f467"],
    ids=["combining-accent", "emoji-family"],
)
async def test_a_character_glued_of_several_code_points_counts_each(db, title):
    """A combining accent standing 97th, or a family glued of five code points, takes the title
    over the limit though it looks shorter on the screen — refused whole, not cut in its middle."""
    with pytest.raises(ResearchRuleError) as refused:
        await _stored("research", "title", title)

    assert refused.value.params["length"] == len(title) > TITLE


@pytest.mark.parametrize(("value", "control"), [("a\nb", "U+000A"), ("a\tb", "U+0009"), ("a\x00b", "U+0000")])
async def test_a_one_line_field_refuses_every_control_character(db, value, control):
    with pytest.raises(ResearchRuleError) as refused:
        await _stored("note", "title", value)

    assert (refused.value.code, refused.value.params["control"]) == (FIELD_CONTROL_CHARACTER, control)


async def test_prose_keeps_tabs_and_line_breaks_and_refuses_the_rest(db):
    prose = "строка\tодин\r\nстрока два\n"

    assert await _stored("area", "objective", prose) == prose
    for value, control in (("a\x00b", "U+0000"), ("a\x7fb", "U+007F"), ("a\x0cb", "U+000C")):
        with pytest.raises(ResearchRuleError) as refused:
            await _stored("area", "description", value)
        assert refused.value.params["control"] == control


async def test_a_body_refuses_a_nul_through_every_write(db):
    research = (await research_crud.research_create(title="R", body="тело")).code

    with pytest.raises(ResearchRuleError, match=r"Research body holds a control character \(U\+0000\)"):
        await research_crud.research_create(title="R2", body="a\x00")
    with pytest.raises(ResearchRuleError, match=r"Research body holds a control character \(U\+0000\)"):
        await research_crud.research_update(research, body="a\x00")
    with pytest.raises(ResearchRuleError, match=r"Text holds a control character \(U\+0000\)"):
        await body_service.apply_edit(
            f"RESEARCH@{research}", lambda body: body_service.op_append(body, text="\x00", position="end")
        )

    assert (await research_crud.research_get(research)).body == "тело"


async def test_a_title_of_spaces_and_direction_marks_are_kept_as_they_came(db):
    assert await _stored("research", "title", "   ") == "   "
    assert await _stored("research", "title", "‮abc‬") == "‮abc‬"


async def test_an_omitted_description_is_an_empty_string(db):
    row = await research_crud.research_create(title="R")

    assert (await research_crud.research_get(row.code)).description == ""


@pytest.mark.parametrize("entity", ["research", "area", "note", "group"])
async def test_an_empty_string_erases_a_field_and_none_keeps_it(db, entity):
    if entity == "research":
        code = (await research_crud.research_create(title="T", description="d")).code
        update = research_crud.research_update
    elif entity == "group":
        code = (await group_crud.group_create(title="T", description="d")).code
        update = group_crud.group_update
    elif entity == "area":
        code = (await area_crud.area_create(research_code=await _research(), title="T", description="d")).code
        update = area_crud.area_update
    else:
        code = (
            await note_crud.note_create(research_code=await _research(), kind="idea", title="T", description="d")
        ).code
        update = note_crud.note_update

    kept = await update(code, title="T2")
    assert kept.description == "d"

    erased = await update(code, description="")
    assert (erased.description, erased.title) == ("", "T2")


async def test_a_body_has_no_limit_and_keeps_crlf(db):
    research = await _research()
    area = (await area_crud.area_create(research_code=research, title="A")).code
    note = (await note_crud.note_create(research_code=research, kind="idea", title="N")).code
    long_body = "я" * (BRIEF * 4) + "\r\nтекст\r\n"

    for code in (f"RESEARCH@{research}", f"RESEARCH_AREA@{area}", f"RESEARCH_NOTE@{note}"):
        row = await body_service.apply(code, lambda _body: long_body)
        assert row.body == long_body
