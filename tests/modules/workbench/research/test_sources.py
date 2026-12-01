"""research server: searches and sources — the run, the lists, the refetch, the review.

The web is stubbed (``engines``): a run finds the prepared links, and a page comes with material
only when the stub fetch engine has it. Three shapes of a source, by layer: just found (no review
yet) → a row of a list (plus the verdict) → the detail with the material. The field set of each is
a contract: an extra field costs the agent context in every session, a missing one breaks a review.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError
from sqlalchemy import update

from src.core.database import write_scope
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.models import ResearchSourceDocument
from src.modules.web_search.constants import ACCESS_DENIED, ENGINE_UNREACHABLE
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.providers.base import Failure, FetchOutcome, SearchHit

from tests.modules.research.conftest import FetchStub, FinderStub, TrashingFinder, hits, page_done
from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db

_FOUND_KEYS = {"code", "status", "url", "title", "error", "retry_at"}
_ROW_KEYS = _FOUND_KEYS | {"note", "relevance"}
_DETAIL_KEYS = _ROW_KEYS | {"summary", "body", "updated_at"}
_RUN_KEYS = {"code", "status", "error", "sources"}
_SEARCH_KEYS = {"code", "area_code", "query", "status", "error"}


def _urls(n: int) -> list[str]:
    return [f"https://ex.com/{i}" for i in range(n)]


async def _area(call) -> tuple[str, str]:
    research = (await call("research_create", title="R"))["code"]
    area = (await call("area_create", research_code=research, title="A"))["code"]
    return research, area


async def _seed(call, engines, n: int = 2, *, fetched: bool = True):
    """A research and an area with one run over ``n`` pages → (research, area, sources, fetcher).
    ``fetched=False`` — no page brings its material."""
    urls = _urls(n)
    pages = {url: FetchOutcome(content=f"# body {i}") for i, url in enumerate(urls)} if fetched else {}
    _, fetcher = engines(FinderStub(hits(*urls)), FetchStub(pages=pages))
    research, area = await _area(call)
    sources = (await call("query_search_run", area_code=area, query="q"))["sources"]
    return research, area, sources, fetcher


async def _status(code: str) -> str:
    doc, _ = await source_document_crud.source_document_get(code.removeprefix("RESEARCH_SOURCE@"), include_deleted=True)
    return doc.status


async def _force_status(code: str, status: str) -> None:
    """Put a source into a state the current rules no longer produce — data from before them."""
    async with write_scope() as s:
        await s.execute(
            update(ResearchSourceDocument)
            .where(ResearchSourceDocument.code == code.removeprefix("RESEARCH_SOURCE@"))
            .values(status=status)
        )


# ── the run ───────────────────────────────────────────────────────────────────


async def test_a_run_returns_its_sources_pending_in_the_order_of_the_results(call, engines):
    _, _, sources, _ = await _seed(call, engines, n=2)

    assert [set(source) for source in sources] == [_FOUND_KEYS, _FOUND_KEYS]
    assert [source["url"] for source in sources] == _urls(2)
    assert {source["status"] for source in sources} == {"pending"}
    assert all(source["code"].startswith("RESEARCH_SOURCE@") for source in sources)


async def test_a_page_that_did_not_come_gives_an_error_source_without_a_body(call, engines):
    research, _, sources, _ = await _seed(call, engines, n=1, fetched=False)

    assert sources[0]["status"] == "error"
    assert (await call("sources_list", code=research, status="pending"))["result"] == []
    assert [row["url"] for row in (await call("sources_list", code=research, status="error"))["result"]] == _urls(1)
    detail = await call("source_get", source_code=sources[0]["code"])
    assert (detail["body"], detail["status"], detail["summary"]) == (None, "error", "snip1")


async def test_a_run_names_the_search_it_recorded_and_how_it_ended(call, engines):
    """The code of the search comes with the run: the agent no longer matches searches by order."""
    engines(FinderStub(hits(*_urls(1))), FetchStub(pages={_urls(1)[0]: FetchOutcome(content="# b")}))
    _, area = await _area(call)

    run = await call("query_search_run", area_code=area, query="q")

    assert set(run) == _RUN_KEYS
    assert (run["status"], run["error"], len(run["sources"])) == ("done", None, 1)
    [search] = (await call("query_search_list", code=area))["result"]
    assert run["code"] == search["code"] and run["code"].startswith("RESEARCH_QUERY@")


async def test_a_failed_search_engine_answers_error_with_the_reason_and_records_the_search(call, engines):
    """A failure is not an empty result: the run says ``error`` and why, and the search stays in the
    area's list with the same outcome."""
    engines(FinderStub(raises=ConnectionError("search api down")))
    _, area = await _area(call)

    run = await call("query_search_run", area_code=area, query="q")

    assert (run["status"], run["sources"]) == ("error", [])
    assert "search api down" in run["error"]
    [search] = (await call("query_search_list", code=area))["result"]
    assert (search["code"], search["query"], search["status"], search["error"]) == (
        run["code"],
        "q",
        "error",
        run["error"],
    )


async def test_an_empty_result_answers_done_without_sources_and_records_the_search(call, engines):
    engines(FinderStub([]))
    _, area = await _area(call)

    run = await call("query_search_run", area_code=area, query="ничего")

    assert (run["status"], run["error"], run["sources"]) == ("done", None, [])
    [search] = (await call("query_search_list", code=area))["result"]
    assert (search["query"], search["status"], search["error"]) == ("ничего", "done", None)


@pytest.mark.parametrize("query", ["", "   "], ids=["empty", "blank"])
async def test_a_query_with_nothing_to_search_for_is_refused_before_the_network(call, engines, query):
    finder, _ = engines(FinderStub(hits(*_urls(1))))
    research, area = await _area(call)

    with pytest.raises(ToolError, match="empty"):
        await call("query_search_run", area_code=area, query=query)

    assert finder.requests == []
    assert await search_crud.search_count() == 0
    assert (await call("query_search_list", code=research))["result"] == []


async def test_the_same_url_found_twice_in_one_run_is_one_source(call, engines):
    engines(
        FinderStub([SearchHit(url="https://ex.com/0", rank=1), SearchHit(url="https://ex.com/0", rank=2)]),
        FetchStub(pages={"https://ex.com/0": FetchOutcome(content="# b")}),
    )
    _, area = await _area(call)

    assert len((await call("query_search_run", area_code=area, query="q"))["sources"]) == 1


async def test_a_missing_or_trashed_area_is_refused_before_the_network(call, engines):
    finder, _ = engines(FinderStub(hits(*_urls(1))))
    research, area = await _area(call)
    await call("delete", code=area)

    for code in (f"RESEARCH_AREA@{MISSING}", area):
        with pytest.raises(ToolError, match=f"Area {code} not found"):
            await call("query_search_run", area_code=code, query="q")

    assert finder.requests == []
    assert await search_crud.search_count() == 0
    assert await source_query_crud.source_query_list_by_research(research.removeprefix("RESEARCH@"), include_deleted=True) == []


@pytest.mark.parametrize("hard", [False, True], ids=["trashed", "purged"])
async def test_an_area_deleted_during_its_run_is_not_found_and_nothing_is_recorded(call, engines, hard):
    """The run blocks, and the person may delete the area meanwhile: the agent reads the server's one
    «not found», and no search of the run is left for a restore to bring back."""
    research, area = await _area(call)
    engines(
        TrashingFinder(area.removeprefix("RESEARCH_AREA@"), hits(*_urls(1)), hard=hard),
        FetchStub(pages={_urls(1)[0]: FetchOutcome(content="# b")}),
    )

    with pytest.raises(ToolError, match=f"Area {area} not found"):
        await call("query_search_run", area_code=area, query="q")

    assert await source_query_crud.source_query_list_by_research(research.removeprefix("RESEARCH@"), include_deleted=True) == []


async def test_query_search_list_goes_by_area_and_by_research(call, engines):
    research, area, _, _ = await _seed(call, engines, n=1)

    by_area = (await call("query_search_list", code=area))["result"]
    by_research = (await call("query_search_list", code=research))["result"]

    assert by_area == by_research
    assert [set(row) for row in by_area] == [_SEARCH_KEYS]
    assert by_area[0]["area_code"] == area and by_area[0]["code"].startswith("RESEARCH_QUERY@")
    assert (by_area[0]["status"], by_area[0]["error"]) == ("done", None)
    with pytest.raises(ToolError, match=f"Area RESEARCH_AREA@{MISSING} not found"):
        await call("query_search_list", code=f"RESEARCH_AREA@{MISSING}")


@pytest.mark.parametrize("code", [f"RESEARCH_SOURCE@{MISSING}", MISSING])
async def test_query_search_list_refuses_another_type_and_a_bare_code(call, code):
    with pytest.raises(ToolError, match="RESEARCH_AREA@ or RESEARCH@"):
        await call("query_search_list", code=code)


# ── the lists ─────────────────────────────────────────────────────────────────


async def test_sources_list_goes_by_every_level(call, engines):
    research, area, _, _ = await _seed(call, engines, n=2)
    [search] = (await call("query_search_list", code=area))["result"]

    for code in (research, area, search["code"]):
        rows = (await call("sources_list", code=code))["result"]
        assert [set(row) for row in rows] == [_ROW_KEYS, _ROW_KEYS]


@pytest.mark.parametrize("level", ["research", "area", "search"])
async def test_sources_list_refuses_a_code_that_is_gone_or_in_the_trash(call, engines, level):
    """The agent proves «nothing left to review» by an empty list — a typo or a trashed code must
    not pass for one."""
    research, area, _, _ = await _seed(call, engines, n=1)
    [search] = (await call("query_search_list", code=area))["result"]
    code = {"research": research, "area": area, "search": search["code"]}[level]
    missing = f"{code.split('@')[0]}@{MISSING}"

    with pytest.raises(ToolError, match=f"{missing} not found"):
        await call("sources_list", code=missing, status="pending")
    await call("delete", code=code)
    with pytest.raises(ToolError, match=f"{code} not found"):
        await call("sources_list", code=code)


async def test_query_search_list_refuses_a_trashed_area(call, engines):
    _, area, _, _ = await _seed(call, engines, n=1)
    await call("delete", code=area)

    with pytest.raises(ToolError, match=f"Area {area} not found"):
        await call("query_search_list", code=area)


async def test_a_source_without_material_says_why_and_whether_the_archive_retries_it(call, engines):
    """A site's own refusal comes with its reason and no retry time; a failure of the moment comes
    with the time web_search fetches the page again by itself."""
    refused, fleeting = "https://ex.com/refused", "https://ex.com/fleeting"
    engines(
        FinderStub(hits(refused, fleeting)),
        FetchStub(
            pages={
                refused: FetchOutcome(failure=Failure(ACCESS_DENIED, 403, "forbidden")),
                fleeting: FetchOutcome(failure=Failure(ENGINE_UNREACHABLE)),
            }
        ),
    )
    _, area = await _area(call)

    run = await call("query_search_run", area_code=area, query="q")

    by_url = {source["url"]: source for source in run["sources"]}
    assert (by_url[refused]["status"], by_url[refused]["error"], by_url[refused]["retry_at"]) == (
        "error",
        ACCESS_DENIED,
        None,
    )
    assert (by_url[fleeting]["status"], by_url[fleeting]["error"]) == ("error", ENGINE_UNREACHABLE)
    assert by_url[fleeting]["retry_at"] is not None
    detail = await call("source_get", source_code=by_url[fleeting]["code"])
    assert (detail["error"], detail["retry_at"]) == (ENGINE_UNREACHABLE, by_url[fleeting]["retry_at"])
    [row] = [row for row in (await call("sources_list", code=area))["result"] if row["url"] == refused]
    assert row["error"] == ACCESS_DENIED


@pytest.mark.parametrize("status", ["pending", "kept", "filtered", "error"])
async def test_every_documented_status_is_a_usable_filter(call, engines, status):
    research, _, sources, _ = await _seed(call, engines, n=2)
    await call("source_review", source_code=sources[0]["code"], decision="keep", relevance=9)
    await call("source_review", source_code=sources[1]["code"], decision="filter", relevance=2, note="dup")

    rows = (await call("sources_list", code=research, status=status))["result"]

    assert len(rows) == {"pending": 0, "kept": 1, "filtered": 1, "error": 0}[status]


@pytest.mark.parametrize("status", ["pendng", ""], ids=["typo", "empty"])
async def test_sources_list_refuses_a_status_it_does_not_know(call, engines, status):
    """The list is how the agent checks nothing is left to review: a typo answered with an empty
    list would read as «all reviewed»."""
    research, _, _, _ = await _seed(call, engines, n=2)

    with pytest.raises(ToolError, match="Unknown source status .* pending"):
        await call("sources_list", code=research, status=status)


@pytest.mark.parametrize("code", [f"RESEARCH_NOTE@{MISSING}", f"RESEARCH_SOURCE@{MISSING}", MISSING])
async def test_sources_list_refuses_what_is_not_a_level(call, code):
    with pytest.raises(ToolError, match="RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@"):
        await call("sources_list", code=code)


async def test_source_get_reads_the_material_and_hides_the_way_up(call, engines):
    _, _, sources, _ = await _seed(call, engines, n=1)

    detail = await call("source_get", source_code=sources[0]["code"])

    assert set(detail) == _DETAIL_KEYS
    assert list(detail)[-1] == "updated_at"
    assert (detail["body"], detail["url"], detail["title"]) == ("# body 0", "https://ex.com/0", "T1")


async def test_a_missing_source_is_not_found(call):
    code = f"RESEARCH_SOURCE@{MISSING}"
    with pytest.raises(ToolError, match=f"Source {code} not found"):
        await call("source_get", source_code=code)
    with pytest.raises(ToolError, match=f"Source {code} not found"):
        await call("source_review", source_code=code, decision="keep", relevance=5)


# ── the review ────────────────────────────────────────────────────────────────


async def test_a_review_answers_with_the_code_and_the_state_it_set(call, engines):
    _, _, sources, _ = await _seed(call, engines, n=2)

    kept = await call("source_review", source_code=sources[0]["code"], decision="keep", relevance=9)
    filtered = await call(
        "source_review", source_code=sources[1]["code"], decision="filter", relevance=2, note="dup"
    )

    assert kept == {"code": sources[0]["code"], "status": "kept"}
    assert filtered == {"code": sources[1]["code"], "status": "filtered"}


async def test_the_verdict_comes_back_with_the_list(call, engines):
    research, _, sources, _ = await _seed(call, engines, n=2)
    await call("source_review", source_code=sources[0]["code"], decision="keep", relevance=9)
    await call("source_review", source_code=sources[1]["code"], decision="filter", relevance=2, note="dup")

    rows = {row["code"]: row for row in (await call("sources_list", code=research))["result"]}

    assert (rows[sources[0]["code"]]["relevance"], rows[sources[1]["code"]]["note"]) == (9, "dup")


async def test_a_review_without_a_note_keeps_the_previous_one(call, engines):
    research, _, sources, _ = await _seed(call, engines, n=1)
    code = sources[0]["code"]
    await call("source_review", source_code=code, decision="filter", relevance=2, note="дубль")

    await call("source_review", source_code=code, decision="keep", relevance=8)

    [row] = (await call("sources_list", code=research))["result"]
    assert (row["status"], row["note"], row["relevance"]) == ("kept", "дубль", 8)


@pytest.mark.parametrize("relevance", [1, 10])
async def test_the_ends_of_the_scale_are_accepted(call, engines, relevance):
    _, _, sources, _ = await _seed(call, engines, n=1)

    reviewed = await call("source_review", source_code=sources[0]["code"], decision="keep", relevance=relevance)

    assert reviewed["status"] == "kept"


@pytest.mark.parametrize(
    ("decision", "relevance", "refusal"),
    [
        ("keep", 0, "relevance must be between 1 and 10"),
        ("keep", 11, "relevance must be between 1 and 10"),
        ("keep", -1, "relevance must be between 1 and 10"),
        ("maybe", 5, "decision must be 'keep' or 'filter'"),
    ],
)
async def test_a_bad_verdict_is_refused_and_nothing_is_written(call, engines, decision, relevance, refusal):
    _, _, sources, _ = await _seed(call, engines, n=1)

    with pytest.raises(ToolError, match=refusal):
        await call("source_review", source_code=sources[0]["code"], decision=decision, relevance=relevance)

    assert await _status(sources[0]["code"]) == "pending"


async def test_a_source_without_material_is_refused_as_having_no_content(call, engines):
    """No text — nothing to judge: a verdict passed blind would hide the source from every refetch."""
    _, _, sources, _ = await _seed(call, engines, n=1, fetched=False)
    code = sources[0]["code"]

    with pytest.raises(ToolError, match=f"Source {code} has no content"):
        await call("source_review", source_code=code, decision="filter", relevance=1)

    assert await _status(code) == "error"


# ── fetching again ────────────────────────────────────────────────────────────


async def test_refetch_takes_the_text_the_archive_got_since_the_search_without_downloading(call, engines):
    """The search is a snapshot: the source stays ``error`` after web_search fetched its page
    by itself — the body already shows, but a review waits for the refetch. The refetch takes that
    text as it is — no batch goes to the fetch engine — and the review goes through."""
    _, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    code = sources[0]["code"]
    await page_done(_urls(1)[0], "# came later")
    batches_before = len(fetcher.batches)

    before = await call("source_get", source_code=code)
    with pytest.raises(ToolError, match=f"Source {code} has no content"):
        await call("source_review", source_code=code, decision="keep", relevance=8)
    report = await call("sources_refetch", codes=[code])
    reviewed = await call("source_review", source_code=code, decision="keep", relevance=8)

    assert (before["status"], before["body"]) == ("error", "# came later")
    assert [(row["code"], row["status"]) for row in report["sources"]] == [(code, "pending")]
    assert len(fetcher.batches) == batches_before
    assert reviewed["status"] == "kept"


async def test_refetch_takes_a_pending_source_without_a_text_from_before(call, engines):
    """A ``pending`` over a page without a text comes from before a search checked for the text —
    it lacks its material all the same, and a refetch takes it."""
    research, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    code = sources[0]["code"]
    await _force_status(code, "pending")
    fetcher.pages = {_urls(1)[0]: FetchOutcome(content="# now")}

    report = await call("sources_refetch", codes=[research])

    assert [(row["code"], row["status"]) for row in report["sources"]] == [(code, "pending")]
    assert fetcher.seen[-1:] == _urls(1)


async def test_refetch_revives_a_source_once_its_material_arrives(call, engines):
    research, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}

    report = await call("sources_refetch", codes=[research])

    assert report == {
        "sources": [
            {
                "code": sources[0]["code"],
                "status": "pending",
                "url": "https://ex.com/0",
                "title": "T1",
                "error": None,
                "retry_at": None,
            }
        ],
        "skipped": [],
    }
    assert (await call("source_get", source_code=sources[0]["code"]))["body"] == "# body 0"


async def test_refetch_reports_a_source_that_failed_again(call, engines):
    research, _, _, _ = await _seed(call, engines, n=1, fetched=False)

    report = await call("sources_refetch", codes=[research])

    assert [row["status"] for row in report["sources"]] == ["error"]


async def test_refetch_takes_one_source_by_its_code(call, engines):
    _, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}

    report = await call("sources_refetch", codes=[sources[0]["code"]])

    assert [(row["code"], row["status"]) for row in report["sources"]] == [(sources[0]["code"], "pending")]


async def test_refetch_takes_several_levels_at_once(call, engines):
    _, _, first, fetcher = await _seed(call, engines, n=1, fetched=False)
    second_research = (await call("research_create", title="R2"))["code"]
    second_area = (await call("area_create", research_code=second_research, title="A2"))["code"]
    engines(FinderStub(hits("https://ex.com/9")), fetcher)
    await call("query_search_run", area_code=second_area, query="q2")
    fetcher.pages = {url: FetchOutcome(content="# b") for url in ("https://ex.com/0", "https://ex.com/9")}

    report = await call("sources_refetch", codes=[first[0]["code"], second_research])

    assert [row["status"] for row in report["sources"]] == ["pending", "pending"]
    assert report["skipped"] == []


async def test_refetch_fetches_an_overlapping_scope_once(call, engines):
    """A research and its own area in one call: the source comes once, not twice."""
    research, area, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}

    report = await call("sources_refetch", codes=[research, area, sources[0]["code"]])

    assert [row["code"] for row in report["sources"]] == [sources[0]["code"]]
    assert fetcher.seen.count("https://ex.com/0") == 2


async def test_refetch_leaves_a_source_with_material_alone(call, engines):
    research, _, sources, fetcher = await _seed(call, engines, n=1)
    batches = len(fetcher.batches)

    report = await call("sources_refetch", codes=[sources[0]["code"], research])

    assert report["sources"] == []
    assert report["skipped"] == [
        {"code": sources[0]["code"], "reason": "nothing_to_fix"},
        {"code": research, "reason": "nothing_to_fix"},
    ]
    assert len(fetcher.batches) == batches


async def test_refetch_names_each_fruitless_code_and_still_does_the_rest(call, engines):
    research, _, broken, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}

    report = await call(
        "sources_refetch",
        codes=[f"RESEARCH_SOURCE@{MISSING}", f"WEB_PAGE@{MISSING}", f"RESEARCH_NOTE@{MISSING}", MISSING, f"RESEARCH_AREA@{MISSING}", research],
    )

    assert report["skipped"] == [
        {"code": f"RESEARCH_SOURCE@{MISSING}", "reason": "not_found"},
        {"code": f"WEB_PAGE@{MISSING}", "reason": "not_a_source_code"},
        {"code": f"RESEARCH_NOTE@{MISSING}", "reason": "not_a_source_code"},
        {"code": MISSING, "reason": "not_a_source_code"},
        {"code": f"RESEARCH_AREA@{MISSING}", "reason": "not_found"},
    ]
    assert [(row["code"], row["status"]) for row in report["sources"]] == [(broken[0]["code"], "pending")]


async def test_refetch_reports_a_repeated_code_once(call):
    report = await call("sources_refetch", codes=[f"WEB_PAGE@{MISSING}", f"WEB_PAGE@{MISSING}"])

    assert report["skipped"] == [{"code": f"WEB_PAGE@{MISSING}", "reason": "not_a_source_code"}]


@pytest.mark.parametrize(("codes", "refusal"), [([], "at least one code"), ([f"WEB_PAGE@{MISSING}"] * 7, "At most 6 codes per call, got 7")])
async def test_refetch_refuses_an_empty_list_and_more_than_six_codes(call, codes, refusal):
    """The cap counts the codes as they came, not after folding the repeats: the rule is one the
    agent can check itself before the call."""
    with pytest.raises(ToolError, match=refusal):
        await call("sources_refetch", codes=codes)


async def test_seven_codes_are_refused_before_any_of_them_is_fetched(call, engines):
    research, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}
    batches = len(fetcher.batches)

    with pytest.raises(ToolError, match="At most 6 codes per call, got 7"):
        await call("sources_refetch", codes=[sources[0]["code"], *[research] * 6])

    assert len(fetcher.batches) == batches
    assert await _status(sources[0]["code"]) == "error"


async def test_refetch_meets_the_trash_as_not_found_and_fetches_nothing(call, engines):
    """A trashed source is gone for the agent, and so is what a trashed area holds: nothing reaches
    the network, and the rows keep their state for the person's restore."""
    research, area, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}
    await call("delete", code=area)
    batches = len(fetcher.batches)

    report = await call("sources_refetch", codes=[sources[0]["code"], area, research])

    assert report == {
        "sources": [],
        "skipped": [
            {"code": sources[0]["code"], "reason": "not_found"},
            {"code": area, "reason": "not_found"},
            {"code": research, "reason": "nothing_to_fix"},
        ],
    }
    assert len(fetcher.batches) == batches
    assert await _status(sources[0]["code"]) == "error"


async def test_six_codes_still_go_through(call):
    report = await call("sources_refetch", codes=[f"WEB_PAGE@{MISSING}"] * 6)

    assert report == {"sources": [], "skipped": [{"code": f"WEB_PAGE@{MISSING}", "reason": "not_a_source_code"}]}


async def test_no_fetch_route_is_refused_before_the_network_and_changes_nothing(call, engines):
    research, _, sources, fetcher = await _seed(call, engines, n=1, fetched=False)
    fetcher.ready = False
    batches = len(fetcher.batches)

    with pytest.raises(ToolError, match="Cannot refetch: fetch_engine_disabled"):
        await call("sources_refetch", codes=[research])

    assert await _status(sources[0]["code"]) == "error"
    assert len(fetcher.batches) == batches


async def test_nothing_to_fix_asks_no_route_at_all(call, engines):
    """An empty set reaches neither the network nor the route check."""
    research, _, _, fetcher = await _seed(call, engines, n=1)
    fetcher.ready = False

    report = await call("sources_refetch", codes=[research])

    assert report["skipped"] == [{"code": research, "reason": "nothing_to_fix"}]


async def test_refetch_revives_the_same_page_in_another_research(call, engines):
    """A page is shared between researches: once it comes, its error leaves every source on it."""
    first, _, _, fetcher = await _seed(call, engines, n=1, fetched=False)
    second = (await call("research_create", title="R2"))["code"]
    other_area = (await call("area_create", research_code=second, title="A2"))["code"]
    await call("query_search_run", area_code=other_area, query="q2")
    fetcher.pages = {"https://ex.com/0": FetchOutcome(content="# body 0")}

    await call("sources_refetch", codes=[first])

    assert (await call("sources_list", code=second, status="error"))["result"] == []
    assert len((await call("sources_list", code=second, status="pending"))["result"]) == 1


# ── what a deletion takes ─────────────────────────────────────────────────────


async def test_deleting_an_area_takes_its_searches_and_sources_but_not_the_research(call, engines):
    research, area, _, _ = await _seed(call, engines, n=2)

    assert (await call("delete", code=area))["result"] is True

    assert (await call("sources_list", code=research))["result"] == []
    assert (await call("query_search_list", code=research))["result"] == []
    assert (await call("research_get", research_code=research))["areas"] == []


async def test_deleting_a_research_takes_the_sources_under_it(call, engines):
    research, area, sources, _ = await _seed(call, engines, n=2)

    assert (await call("delete", code=research))["result"] is True

    with pytest.raises(ToolError, match="Source .* not found"):
        await call("source_get", source_code=sources[0]["code"])
    with pytest.raises(ToolError, match="Area .* not found"):
        await call("query_search_run", area_code=area, query="q")


async def test_deleting_a_search_leaves_the_other_runs_of_the_area(call, engines):
    _, area, _, _ = await _seed(call, engines, n=1)
    await call("query_search_run", area_code=area, query="второй")
    runs = (await call("query_search_list", code=area))["result"]
    gone, left = sorted(runs, key=lambda row: row["query"] != "q")

    assert (await call("delete", code=gone["code"]))["result"] is True

    assert [row["code"] for row in (await call("query_search_list", code=area))["result"]] == [left["code"]]
    assert len((await call("sources_list", code=area))["result"]) == 1
