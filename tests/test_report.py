"""Requirement 2: the Conversion_Report, --strict, exit statuses, no silent loss."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from ly_to_musicxml import cli
from ly_to_musicxml.model import Issue
from ly_to_musicxml.report import ISSUE_KINDS, ReportData, build_report

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "docs" / "conversion-report.schema.json").read_text(encoding="utf-8"))


def run(fixture: Path, tmp_path: Path, *extra: str) -> tuple[int, dict]:
    report_path = tmp_path / "report.json"
    status = cli.main([str(fixture), "-o", str(tmp_path / "out.musicxml"), "--report", str(report_path), *extra])
    report = json.loads(report_path.read_text(encoding="utf-8"))
    jsonschema.validate(report, SCHEMA)
    return status, report


def dropped_notes(report: dict) -> int:
    return sum(item["counts"]["notes"] for item in report["dropped"])


# -- the schema and its closed kinds (2.3) -------------------------------------


def test_schema_kinds_match_the_code():
    dropped_kinds = SCHEMA["properties"]["dropped"]["items"]["properties"]["kind"]["enum"]
    warning_kinds = SCHEMA["properties"]["warnings"]["items"]["properties"]["kind"]["enum"]
    assert set(dropped_kinds) == set(warning_kinds) == ISSUE_KINDS


def test_unknown_kind_is_written_as_other(tmp_path):
    data = ReportData(input_path=tmp_path / "a.ly", general_issues=[Issue(kind="made-up", message="x")])
    report = build_report(data)
    assert report["warnings"][0]["kind"] == "other"
    jsonschema.validate(report, SCHEMA)


def test_issue_with_counts_is_dropped_music(tmp_path):
    data = ReportData(
        input_path=tmp_path / "a.ly",
        general_issues=[
            Issue(kind="unsupported-node", message="x", counts={"notes": 2}),
            Issue(kind="unsupported-node", message="y", counts={"notes": 0}),
        ],
    )
    report = build_report(data)
    assert [d["message"] for d in report["dropped"]] == ["x"]
    assert report["dropped"][0]["counts"] == {"notes": 2, "rests": 0, "syllables": 0, "figures": 0}
    assert [w["message"] for w in report["warnings"]] == ["y"]


# -- snippets (2.1-2.5, 2.7) ---------------------------------------------------


def test_clean_score_has_no_dropped_music(lilypond, fixtures, tmp_path):
    status, report = run(fixtures / "minimal.ly", tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert status == cli.EXIT_OK
    assert report["status"] == "converted"
    assert report["dropped"] == []
    assert report["lilypond"]["version"] == "2.27.6"
    assert report["declaredVersion"] == "2.26.0"
    assert report["convertLy"] == {"ran": False, "files": []}
    assert report["outputs"][0]["parts"][0]["voices"] == [{"staff": 1, "found": 1, "written": 1}]


def test_volta_repeats_are_written_as_repeat_signs(lilypond, fixtures, tmp_path):
    import xml.etree.ElementTree as etree

    status, report = run(fixtures / "report" / "volta.ly", tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert status == cli.EXIT_OK
    assert report["dropped"] == [] and report["warnings"] == []
    repeats = [r.get("direction") for r in etree.parse(tmp_path / "out.musicxml").getroot().iter("repeat")]
    assert repeats == ["forward", "backward"]


def test_strict_exits_3_and_still_writes_the_report(lilypond, fixtures, tmp_path):
    source = tmp_path / "figures.ly"
    source.write_text('\\version "2.27.6"\n\\score { << \\new Staff { c\'1 } \\new FiguredBass \\figuremode { <6>4 } >> }\n\\score { \\new FiguredBass \\figuremode { <6>4 } }\n', encoding="utf-8")
    status, report = run(source, tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert status == cli.EXIT_DROPPED
    assert report["status"] == "converted-with-drops"
    assert (tmp_path / "out.musicxml").exists()


def test_both_voices_are_counted_and_written(lilypond, fixtures, tmp_path):
    _, report = run(fixtures / "report" / "two-voices.ly", tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert report["dropped"] == []
    assert report["outputs"][0]["parts"][0]["voices"] == [{"staff": 1, "found": 2, "written": 2}]


def test_lyrics_are_written_not_dropped(lilypond, fixtures, tmp_path):
    _, report = run(fixtures / "report" / "lyrics.ly", tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert report["dropped"] == []


def test_partcombine_chords_are_written_in_full(lilypond, fixtures, tmp_path):
    """When the part combiner merges both parts into chords, every note is written."""

    _, report = run(fixtures / "report" / "partcombine.ly", tmp_path, "--lilypond-bin", str(lilypond))
    assert report["dropped"] == []


def test_partcombine_split_voices_are_written(lilypond, fixtures, tmp_path):
    _, report = run(fixtures / "report" / "partcombine-split.ly", tmp_path, "--lilypond-bin", str(lilypond))
    assert report["dropped"] == []
    assert report["outputs"][0]["parts"][0]["voices"][0]["written"] == 2


@pytest.mark.parametrize("name", ["volta", "two-voices", "lyrics", "partcombine", "partcombine-split"])
def test_every_source_item_is_written_or_reported(lilypond, fixtures, tmp_path, name):
    """No silent loss: notes written plus notes reported equal the notes in the source."""

    import xml.etree.ElementTree as etree

    fixture = fixtures / "report" / f"{name}.ly"
    _, report = run(fixture, tmp_path, "--lilypond-bin", str(lilypond))
    written = sum(
        1
        for output in report["outputs"]
        for note in etree.parse(output["path"]).getroot().iter("note")
        if note.find("rest") is None and note.find("pitch") is not None
    )
    source_notes = {"volta": 5, "two-voices": 4, "lyrics": 3, "partcombine": 6, "partcombine-split": 6}[name]
    assert written + dropped_notes(report) == source_notes
    assert not [d for d in report["dropped"] if d["kind"] == "other"]


# -- failures (2.6) ------------------------------------------------------------


def test_lilypond_failure_exits_4_with_a_report(lilypond, fixtures, tmp_path):
    status, report = run(fixtures / "report" / "syntax-error.ly", tmp_path, "--lilypond-bin", str(lilypond))
    assert status == cli.EXIT_LILYPOND
    assert report["status"] == "lilypond-failed"
    assert "exit code" in report["error"]
    assert report["outputs"] == []


def test_converter_error_exits_5_with_a_report(monkeypatch, tmp_path):
    def broken(*args, **kwargs):
        raise ValueError("boom")

    monkeypatch.setattr(cli, "convert_file", broken)
    score = tmp_path / "a.ly"
    score.write_text('\\version "2.27.6"\n{ c4 }\n', encoding="utf-8")
    status, report = run(score, tmp_path)
    assert status == cli.EXIT_CONVERTER
    assert report["status"] == "converter-error"
    assert report["error"] == "ValueError: boom"
    assert report["declaredVersion"] == "2.27.6"


def test_usage_error_exits_2():
    with pytest.raises(SystemExit) as error:
        cli.main(["--no-such-option"])
    assert error.value.code == cli.EXIT_USAGE


def test_exit_statuses_are_distinct_and_documented():
    statuses = [cli.EXIT_OK, cli.EXIT_USAGE, cli.EXIT_DROPPED, cli.EXIT_LILYPOND, cli.EXIT_CONVERTER]
    assert len(set(statuses)) == len(statuses)
    text = (ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    for status in statuses:
        assert f"| `{status}` |" in text


def test_outputs_say_which_scores_have_midi(lilypond, tmp_path):
    source = tmp_path / "midi.ly"
    source.write_text(
        '\\version "2.27.6"\n'
        "\\score { { c'1 } \\layout { } }\n"
        "\\score { { d'1 } \\midi { } }\n"
        "\\score { { e'1 } \\layout { } \\midi { } }\n",
        encoding="utf-8",
    )
    _, report = run(source, tmp_path, "--lilypond-bin", str(lilypond))
    assert [o["midi"] for o in report["outputs"]] == [False, True, True]


def test_a_scores_own_layout_is_used(lilypond, tmp_path):
    """A context defined in the score's own \\layout is recorded."""

    source = tmp_path / "own-layout.ly"
    source.write_text(
        '\\version "2.27.6"\n'
        '\\score { \\new Staff \\new Upper { c\'4 d\' e\' f\' }\n'
        '  \\layout { \\context { \\Voice \\name "Upper" \\alias "Voice" } \\context { \\Staff \\accepts "Upper" } } }\n',
        encoding="utf-8",
    )
    status, report = run(source, tmp_path, "--strict", "--lilypond-bin", str(lilypond))
    assert status == cli.EXIT_OK and report["dropped"] == []
