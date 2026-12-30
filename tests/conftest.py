"""Shared test setup.

Tests that run LilyPond use the ``lilypond`` fixture. It finds LilyPond from
``LY_TO_MUSICXML_LILYPOND_BIN`` or ``PATH``. When LilyPond is missing, those tests
fail in continuous integration (``CI`` is set) and are skipped elsewhere, so a
missing LilyPond can never make CI pass by skipping.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FIXTURES = ROOT / "tests" / "fixtures"


def _find_lilypond() -> Path | None:
    configured = os.environ.get("LY_TO_MUSICXML_LILYPOND_BIN")
    if configured:
        path = Path(configured).expanduser()
        return path if path.exists() else None
    found = shutil.which("lilypond")
    return Path(found) if found else None


@pytest.fixture(scope="session")
def lilypond() -> Path:
    path = _find_lilypond()
    if path is None:
        message = "LilyPond not found: set LY_TO_MUSICXML_LILYPOND_BIN or put lilypond on PATH"
        if os.environ.get("CI"):
            pytest.fail(message)
        pytest.skip(message)
    return path


@pytest.fixture()
def fixtures() -> Path:
    return FIXTURES
