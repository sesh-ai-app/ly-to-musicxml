"""The CI workflow installs the pinned LilyPond and checks its checksum (Requirement 13.3)."""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "test.yml"


def test_workflow_pins_lilypond_by_version_and_checksum() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert re.search(r"LILYPOND_VERSION:\s*\"?2\.27\.6\"?", text)
    assert re.search(r"LILYPOND_SHA256:\s*\"?[0-9a-f]{64}\"?", text)
    assert "sha256sum --check" in text
    assert "pull_request" in text


def test_missing_lilypond_is_not_found(monkeypatch) -> None:
    import conftest

    monkeypatch.setenv("LY_TO_MUSICXML_LILYPOND_BIN", "/nonexistent/lilypond")
    assert conftest._find_lilypond() is None
