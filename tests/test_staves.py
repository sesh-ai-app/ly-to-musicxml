"""Task F7: staves, parts and cross-staff notes (lilypond-conversion Requirement 4)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as etree
from pathlib import Path

from ly_to_musicxml import cli

ROOT = Path(__file__).resolve().parents[1]
STAVES = ROOT / "tests" / "fixtures" / "staves"


def convert(name: str, tmp_path: Path, lilypond: Path, validate) -> tuple[list[etree.Element], dict]:
    out = tmp_path / "out.musicxml"
    report_path = tmp_path / "report.json"
    status = cli.main([str(STAVES / f"{name}.ly"), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK
    paths = [out, *sorted((tmp_path / "out.exports").glob("*.musicxml"))]
    for path in paths:
        validate(path)
    return [etree.parse(p).getroot() for p in paths], json.loads(report_path.read_text(encoding="utf-8"))


def notes(part: etree.Element) -> list[list[str]]:
    """Per measure: ``PitchOctave:staff:voice``, and ``backup``."""

    rows = []
    for measure in part.findall("measure"):
        row = []
        for el in measure:
            if el.tag == "note":
                pitch = "r" if el.find("rest") is not None else el.findtext("pitch/step") + el.findtext("pitch/octave")
                row.append(f"{pitch}:s{el.findtext('staff')}:v{el.findtext('voice')}")
            elif el.tag == "backup":
                row.append("backup")
        rows.append(row)
    return rows


def part_list(root: etree.Element) -> list[tuple]:
    out = []
    for el in root.find("part-list"):
        if el.tag == "score-part":
            out.append(("part", el.get("id"), el.findtext("part-name"), el.findtext("part-abbreviation")))
        else:
            out.append(("group", el.get("type"), el.get("number"), el.findtext("group-symbol")))
    return out


def test_piano_staff_is_one_part_with_two_staves(lilypond, tmp_path, musicxml_schema):
    [root], report = convert("keyboard", tmp_path, lilypond, musicxml_schema)
    assert part_list(root) == [("part", "P1", "Cembalo", "Cemb.")]
    [part] = root.findall("part")
    first = part.find("measure/attributes")
    assert first.findtext("staves") == "2"
    assert [(k.get("number"), k.findtext("fifths")) for k in first.findall("key")] == [(None, "1")]
    assert [(t.get("number"), t.findtext("beats")) for t in first.findall("time")] == [(None, "3")]
    assert [(c.get("number"), c.findtext("sign"), c.findtext("line")) for c in first.findall("clef")] == [("1", "G", "2"), ("2", "F", "4")]
    assert notes(part) == [
        ["B4:s1:v1", "C5:s1:v1", "D5:s1:v1", "backup", "G4:s1:v2", "F4:s1:v2", "backup", "G2:s2:v5"],
        ["G4:s1:v1", "backup", "B3:s2:v5"],
    ]
    second = part.findall("measure")[1].find("attributes/clef")
    assert (second.get("number"), second.findtext("sign"), second.findtext("line")) == ("2", "C", "4")
    assert report["outputs"][0]["parts"][0]["staves"] == 2
    assert report["outputs"][0]["parts"][0]["voices"] == [
        {"staff": 1, "found": 2, "written": 2},
        {"staff": 2, "found": 1, "written": 1},
    ]


def test_organ_manuals_and_pedal_in_a_bracketed_group(lilypond, tmp_path, musicxml_schema):
    [root], _ = convert("organ", tmp_path, lilypond, musicxml_schema)
    assert part_list(root) == [
        ("group", "start", "1", "bracket"),
        ("part", "P1", "Manual", None),
        ("part", "P2", "Pedal", None),
        ("group", "stop", "1", None),
    ]
    manual, pedal = root.findall("part")
    assert notes(manual) == [["C5:s1:v1", "backup", "E3:s2:v5"]]
    assert notes(pedal) == [["C2:sNone:v1"]]
    assert pedal.find("measure/attributes/staves") is None


def test_change_staff_and_autochange_write_the_note_on_the_staff_it_sounds_on(lilypond, tmp_path, musicxml_schema):
    [changed, auto], report = convert("cross-staff", tmp_path, lilypond, musicxml_schema)
    assert notes(changed.find("part")) == [
        ["C5:s1:v1", "B4:s1:v1", "A3:s2:v1", "G3:s2:v1"],
        ["C5:s1:v1", "backup", "C3:s2:v5"],
    ]
    assert notes(auto.find("part")) == [["C4:s1:v1", "G3:s2:v1", "A4:s1:v1", "E3:s2:v1"], ["C5:s1:v1"]]
    assert report["warnings"] == [w for w in report["warnings"] if w["kind"] == "multiple-scores"]


def test_choir_parts_and_a_change_to_another_parts_staff(lilypond, tmp_path, musicxml_schema):
    [root], report = convert("choir", tmp_path, lilypond, musicxml_schema)
    assert part_list(root) == [
        ("group", "start", "1", "bracket"),
        ("part", "P1", "Soprano", "S."),
        ("part", "P2", "Alto", None),
        ("part", "P3", "Tenore", None),
        ("part", "P4", "Basso", None),
        ("group", "stop", "1", None),
    ]
    alto = root.findall("part")[1]
    assert notes(alto) == [["G4:sNone:v1", "E5:sNone:v1"]]
    [warning] = report["warnings"]
    assert warning["kind"] == "staff-change" and warning["part"] == "P2"
    tenor_clef = root.findall("part")[2].find("measure/attributes/clef")
    assert (tenor_clef.findtext("sign"), tenor_clef.findtext("clef-octave-change")) == ("G", "-1")
