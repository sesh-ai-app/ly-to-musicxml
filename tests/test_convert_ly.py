"""Task F14: sources for old LilyPond versions (lilypond-conversion Requirement 12)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from conftest import validate_musicxml
from ly_to_musicxml import cli
from ly_to_musicxml.convert_ly import _warnings, declared_version, included_files

CONVERT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "convert"
OLD = CONVERT / "old-2-10.ly"
INCLUDED = CONVERT / "parts" / "old-melody.ily"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(source: Path, tmp_path: Path, lilypond: Path, *extra: str) -> tuple[int, dict]:
    report = tmp_path / "report.json"
    status = cli.main([str(source), "-o", str(tmp_path / "out.musicxml"), "--report", str(report), "--lilypond-bin", str(lilypond), *extra])
    return status, json.loads(report.read_text(encoding="utf-8"))


def test_old_syntax_fails_without_convert_ly(lilypond, tmp_path):
    status, report = run(OLD, tmp_path, lilypond)
    assert status == cli.EXIT_LILYPOND
    assert report["convertLy"] == {"ran": False, "files": []}


def test_convert_ly_updates_copies_and_the_report_says_what_happened(lilypond, tmp_path):
    before = {OLD: digest(OLD), INCLUDED: digest(INCLUDED)}
    kept = tmp_path / "kept"
    status, report = run(OLD, tmp_path, lilypond, "--convert-ly", "--keep-converted", str(kept), "--strict")
    assert status == cli.EXIT_OK
    validate_musicxml(tmp_path / "out.musicxml")
    assert {p: digest(p) for p in before} == before  # 12.2: originals unchanged
    main, include = report["convertLy"]["files"]
    assert report["convertLy"]["ran"] is True
    assert (main["path"], main["declared"], main["convertedTo"], main["ran"]) == (str(OLD), "2.10.0", "2.27.6", True)
    assert main["warnings"] and main["warnings"][0].startswith("Not smart enough to convert beatGrouping")
    # the include has no \version: it is converted from the main file's version
    assert (include["path"], include["declared"], include["ran"]) == (str(INCLUDED), None, True)
    assert "\\ottava #1" in (kept / "parts" / "old-melody.ily").read_text(encoding="utf-8")  # 12.4
    assert declared_version((kept / "old-2-10.ly").read_text(encoding="utf-8")) == "2.27.6"
    shifts = (tmp_path / "out.musicxml").read_text(encoding="utf-8").count("<octave-shift")
    assert shifts == 2
    # warnings name the original files, not the working copies
    assert not [w for w in report["warnings"] if str(kept) in w["message"]]


def test_a_file_without_version_needs_assume_version(lilypond, tmp_path):
    source = CONVERT / "no-version.ly"
    status, report = run(source, tmp_path, lilypond, "--convert-ly")
    assert status == cli.EXIT_OK
    [entry] = report["convertLy"]["files"]
    assert entry["ran"] is False and "--assume-version" in entry["reason"]
    work = tmp_path / "second"
    work.mkdir()
    status, report = run(source, work, lilypond, "--convert-ly", "--assume-version", "2.18.2")
    assert status == cli.EXIT_OK
    [entry] = report["convertLy"]["files"]
    assert entry["ran"] is True and entry["declared"] is None and entry["convertedTo"] == "2.27.6"


def test_a_current_file_is_left_alone(lilypond, tmp_path, fixtures):
    status, report = run(fixtures / "timeline" / "spacers.ly", tmp_path, lilypond, "--convert-ly")
    assert status == cli.EXIT_OK
    assert report["convertLy"]["ran"] is False
    assert report["convertLy"]["files"][0]["reason"] == "already current"


def test_keep_converted_must_be_empty(lilypond, tmp_path):
    kept = tmp_path / "kept"
    kept.mkdir()
    (kept / "x").write_text("x", encoding="utf-8")
    status, report = run(OLD, tmp_path, lilypond, "--convert-ly", "--keep-converted", str(kept))
    assert status == cli.EXIT_LILYPOND and "not empty" in report["error"]


@pytest.mark.parametrize("argv", [["--keep-converted", "x"], ["--assume-version", "2.10.0"], ["--convert-ly", "--assume-version", "old"]])
def test_option_errors(argv):
    with pytest.raises(SystemExit) as error:
        cli.main([str(OLD), *argv])
    assert error.value.code == cli.EXIT_USAGE


def test_includes_are_found_and_lilypond_files_skipped(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "main.ly").write_text('\\include "sub/a.ily"\n\\include "articulate.ly"\n% \\include "commented.ily"\n', encoding="utf-8")
    (tmp_path / "sub" / "a.ily").write_text('\\include "b.ily"\n', encoding="utf-8")
    (tmp_path / "sub" / "b.ily").write_text("x = { c }\n", encoding="utf-8")
    (tmp_path / "commented.ily").write_text("", encoding="utf-8")
    assert [p.name for p in included_files(tmp_path / "main.ly")] == ["main.ly", "a.ily", "b.ily"]


def test_convert_ly_messages_are_grouped():
    stderr = (
        "convert-ly (GNU LilyPond) 2.27.6\n\nconvert-ly: Processing `x.ly'... \n"
        "Applying conversion: 2.11.2, 2.11.3,\n2.12.0, 2.13.0\n"
        "Not smart enough to convert beatGrouping.\n    use \\overrideBeamSettings.\nPlease update manually.\n"
    )
    assert _warnings(stderr) == ["Not smart enough to convert beatGrouping. use \\overrideBeamSettings. Please update manually."]
