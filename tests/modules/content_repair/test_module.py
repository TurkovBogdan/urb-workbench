"""The module's start records the content version an installation begins from, and keeps the one a
run wrote."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from src.core.module_state import module_store
from src.modules.content_repair import ContentRepairModule
from src.modules.content_repair.constants import (
    CONTENT_VERSION_INITIAL,
    CONTENT_VERSION_KEY,
    CONTENT_VERSION_REPAIRED,
    MODULE_NAME,
)

pytestmark = pytest.mark.db


async def test_the_start_records_the_first_content_version(db):
    await ContentRepairModule().on_startup(FastAPI())

    assert await module_store(MODULE_NAME).get(CONTENT_VERSION_KEY) == CONTENT_VERSION_INITIAL


async def test_the_start_keeps_the_version_a_run_wrote(db):
    await module_store(MODULE_NAME).set(CONTENT_VERSION_KEY, CONTENT_VERSION_REPAIRED)

    await ContentRepairModule().on_startup(FastAPI())

    assert await module_store(MODULE_NAME).get(CONTENT_VERSION_KEY) == CONTENT_VERSION_REPAIRED
