"""The canonical url: two finds of one resource meet under one key, distinct resources do not."""

from __future__ import annotations

import pytest

from src.modules.content_search.urls import canonical_url, host_of, punycode, url_hash


@pytest.mark.pure
@pytest.mark.parametrize(
    ("found", "canonical"),
    [
        ("http://Example.COM/Path?a=1#top", "https://example.com/Path?a=1"),
        ("https://example.com", "https://example.com/"),
        ("https://example.com:443/a", "https://example.com/a"),
        ("http://example.com:80/a", "https://example.com/a"),
        ("https://example.com:8443/a", "https://example.com:8443/a"),
        ("https://user:secret@example.com/a", "https://example.com/a"),
        ("https://example.com/a?utm_source=x&b=2&UTM_medium=y", "https://example.com/a?b=2"),
        ("https://пример.рф/статья", "https://xn--e1afmkfd.xn--p1ai/статья"),
    ],
)
def test_finds_of_one_resource_meet_under_one_form(found, canonical):
    assert canonical_url(found) == canonical


@pytest.mark.pure
def test_a_trailing_slash_and_www_stay_significant():
    forms = {
        canonical_url("https://example.com/docs"),
        canonical_url("https://example.com/docs/"),
        canonical_url("https://www.example.com/docs"),
    }

    assert len(forms) == 3


@pytest.mark.pure
@pytest.mark.parametrize(
    "not_a_page", ["mailto:a@example.com", "ftp://example.com/a", "/relative/path", "", "https://"]
)
def test_what_names_no_page_has_no_canonical_form(not_a_page):
    assert canonical_url(not_a_page) is None


@pytest.mark.pure
def test_the_host_keeps_subdomains_and_drops_the_port():
    assert host_of("https://old.reddit.com/r/x/") == "old.reddit.com"
    assert host_of("https://example.com:8443/a") == "example.com"


@pytest.mark.pure
def test_a_zone_and_a_host_compare_in_one_form():
    assert punycode(" .РФ. ") == "xn--p1ai"
    assert punycode("") is None


@pytest.mark.pure
def test_the_dedup_key_is_the_hash_of_the_canonical_form():
    assert url_hash(canonical_url("http://Example.com/a#x")) == url_hash("https://example.com/a")
