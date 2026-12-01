"""simple-web-scraper parameter models — a batch scrape of pages (`/api/1.0/scrap/batch`).

``to_payload()`` gives the JSON body, leaving out the unset (``None``) fields — the daemon applies
its own defaults (the loading flags, the time budget; `simple-web-scraper/src/schemas.py`). Request
parameters only; the connector returns the answer native (the domain mapping is the consumer's
side).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class SimpleWebScraperScrapBatchParams(BaseModel):
    """A batch scrape of several urls in one call (the daemon loads them in parallel).
    The options are shared by all the urls; without flags a page loads up to ``DOMContentLoaded``."""

    urls: list[str]
    use_idle: bool | None = None  # wait for network idle: SPAs and pages finished by JS
    use_scroll: bool | None = None  # after loading, scroll to the end: lazy feeds
    timeout: int | None = None  # 1–60 whole seconds for the whole load, scrolling included

    def to_payload(self) -> dict[str, Any]:
        """The request's JSON body: only the fields set explicitly (``None`` ones are left out)."""
        return self.model_dump(exclude_none=True)


__all__ = ["SimpleWebScraperScrapBatchParams"]
