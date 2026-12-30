"""Task F5: the converter reads LilyPond's recorded events (lilypond-conversion design C1).

Snippet tests check the MusicXML element by element (Requirement 13.5). The quartet
test checks that the new reader writes the same notes as the old one (11.2).
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

import pytest

from ly_to_musicxml import cli
from ly_to_musicxml.timeline import _clef, _key_mode, split_shapes

ROOT = Path(__file__).resolve().parents[1]
TIMELINE = ROOT / "tests" / "fixtures" / "timeline"


def convert(fixture: Path, tmp_path: Path, lilypond: Path) -> tuple[etree.Element, dict]:
    out = tmp_path / "out.musicxml"
    report_path = tmp_path / "report.json"
    status = cli.main([str(fixture), "-o", str(out), "--report", str(report_path), "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK
    return etree.parse(out).getroot(), json.loads(report_path.read_text(encoding="utf-8"))


def measure_items(root: etree.Element, part: int = 0) -> list[tuple[str, list[str]]]:
    """Per measure: its number (with ``i`` when implicit) and a compact list of items."""

    out = []
    for measure in root.findall("part")[part].findall("measure"):
        items = []
        for el in measure:
            if el.tag == "note":
                if el.find("rest") is not None:
                    text = "r" + ("[m]" if el.find("rest").get("measure") == "yes" else "")
                else:
                    text = el.findtext("pitch/step") + (el.findtext("pitch/alter") or "") + el.findtext("pitch/octave")
                text += f":{el.findtext('duration')}"
                text += "".join(f"~{t.get('type')}" for t in el.findall("tie"))
                if el.find("time-modification") is not None:
                    text += f"/{el.findtext('time-modification/actual-notes')}:{el.findtext('time-modification/normal-notes')}"
                items.append(text)
            elif el.tag == "forward":
                items.append(f"forward:{el.findtext('duration')}")
            elif el.tag == "barline":
                items.append(f"bar:{el.findtext('bar-style')}")
        out.append((measure.get("number") + ("i" if measure.get("implicit") == "yes" else ""), items))
    return out


# -- pure helpers --------------------------------------------------------------


@pytest.mark.parametrize(
    "length, expected",
    [
        (Fraction(3, 4), [(Fraction(3, 4), 1, 1)]),
        (Fraction(7, 8), [(Fraction(7, 8), 1, 2)]),
        (Fraction(5, 4), [(Fraction(1), 0, 0), (Fraction(1, 4), 2, 0)]),
        (Fraction(5, 8), [(Fraction(1, 2), 1, 0), (Fraction(1, 8), 3, 0)]),
    ],
)
def test_split_shapes(length, expected):
    assert split_shapes(length) == expected
    assert sum(piece for piece, _, _ in split_shapes(length)) == length


def test_key_modes():
    assert _key_mode({"step": 0, "alter": 0}, 0) == "major"
    assert _key_mode({"step": 0, "alter": 0}, -3) == "minor"
    assert _key_mode({"step": 1, "alter": 0}, 0) == "dorian"
    assert _key_mode({"step": 4, "alter": "1/2"}, 5) == "minor"  # gis minor


def test_clefs_from_properties():
    assert _clef("clefs.G", -2, 0) == ("G", 2, None)
    assert _clef("clefs.C", 0, 0) == ("C", 3, None)
    assert _clef("clefs.C", 2, 0) == ("C", 4, None)
    assert _clef("clefs.F", 2, -7) == ("F", 4, -1)
    assert _clef("clefs.G", -2, 7) == ("G", 2, 1)


# -- snippets ------------------------------------------------------------------


def test_notes_across_barlines_are_split_and_tied(lilypond, tmp_path):
    root, report = convert(TIMELINE / "across-barline.ly", tmp_path, lilypond)
    assert report["dropped"] == []
    assert not [w for w in report["warnings"] if w["kind"] != "lilypond-warning"]
    assert measure_items(root) == [
        ("1i", ["G4:1"]),
        ("2", ["C5:2", "D5:1~start"]),
        ("3", ["D5:1~stop", "E5:2"]),
        ("4", ["F5:3~start"]),
        ("5", ["F5:1~stop", "r:2"]),
        ("6", ["G5:3~start"]),
        ("7", ["G5:1~stop~start", "G5:2~stop"]),
    ]


def test_spacers_and_multi_measure_rests_and_sequential_voices(lilypond, tmp_path):
    root, report = convert(TIMELINE / "spacers.ly", tmp_path, lilypond)
    assert report["dropped"] == []
    assert measure_items(root) == [
        ("1", ["C4:1", "forward:2", "D4:1"]),
        ("2", ["r[m]:4"]),
        ("3", ["r[m]:4"]),
        ("4", ["E4:4"]),
    ]
    assert report["outputs"][0]["parts"][0]["voices"] == [{"staff": 1, "found": 1, "written": 1}]


def test_keys_and_clefs(lilypond, tmp_path):
    root, _ = convert(TIMELINE / "keys-clefs.ly", tmp_path, lilypond)
    measures = root.find("part").findall("measure")
    keys = [(m.findtext("attributes/key/fifths"), m.findtext("attributes/key/mode")) for m in measures]
    clefs = [(m.findtext("attributes/clef/sign"), m.findtext("attributes/clef/line"), m.findtext("attributes/clef/clef-octave-change")) for m in measures]
    assert keys == [("1", "major"), ("-1", "minor"), ("0", "dorian"), ("-2", "major")]
    assert clefs == [("C", "3", None), ("G", "2", "-1"), ("F", "4", "1"), ("C", "1", None)]
    assert [n.findtext("pitch/octave") for n in root.iter("note")] == ["4"] * 4


def test_directions_tuplets_and_barline(lilypond, tmp_path):
    root, report = convert(TIMELINE / "directions.ly", tmp_path, lilypond)
    assert report["dropped"] == [] and report["warnings"] == []
    assert measure_items(root) == [
        ("1", ["C5:9", "D5:2/3:2", "E5:2/3:2", "F5:2/3:2", "D5:3"]),
        ("2", ["G5:18", "bar:light-heavy"]),
    ]
    first = root.find("part/measure")
    assert first.findtext("attributes/divisions") == "6"
    assert (first.findtext("attributes/time/beats"), first.findtext("attributes/time/beat-type")) == ("6", "8")
    metronome = first.find("direction/direction-type/metronome")
    assert (metronome.findtext("beat-unit"), metronome.find("beat-unit-dot") is not None, metronome.findtext("per-minute")) == ("quarter", True, "40")
    assert first.find("direction/sound").get("tempo") == "60"
    assert first.findtext("direction/direction-type/words") == "Adagio"
    dynamics = [d[0].tag for d in root.iter("dynamics")]
    wedges = [w.get("type") for w in root.iter("wedge")]
    assert dynamics == ["p", "f"] and wedges == ["crescendo", "stop"]
    dolce = [d for d in root.iter("direction") if d.findtext("direction-type/words") == "dolce"]
    assert dolce and dolce[0].get("placement") == "above"


def test_what_is_not_printed_is_reported_or_left_out(lilypond, tmp_path):
    root, report = convert(TIMELINE / "not-printed.ly", tmp_path, lilypond)
    assert measure_items(root) == [("1", ["C4:1", "E4:1", "F4:1", "F4:1"])]  # NullVoice not written; percent unfolded
    dropped = {d["kind"]: d["counts"] for d in report["dropped"]}
    assert dropped["unsupported-node"]["notes"] == 1  # the grace note
    assert dropped["outside-staff"]["syllables"] == 2  # the lyrics LilyPond translated
    assert dropped["not-translated"]["syllables"] == 1  # the syllable LilyPond dropped silently
    assert any(w["kind"] == "unsupported-node" and "percent" in w["message"] for w in report["warnings"])


def test_staff_changes_stay_on_the_voices_staff_with_a_warning(lilypond, tmp_path):
    root, report = convert(TIMELINE / "cross-staff.ly", tmp_path, lilypond)
    assert [n.findtext("pitch/step") for n in root.iter("note")] == ["C", "B", "A", "G"]
    assert [w["kind"] for w in report["warnings"]] == ["staff-change"]


# -- the quartet (11.2) -----------------------------------------------------------


def note_sequence(path: Path) -> dict[str, list[tuple]]:
    root = etree.parse(path).getroot()
    out = {}
    for part in root.findall("part"):
        divisions, notes = 1, []
        for measure in part.findall("measure"):
            for el in measure:
                if el.tag == "attributes" and el.find("divisions") is not None:
                    divisions = int(el.findtext("divisions"))
                if el.tag != "note":
                    continue
                pitch = "r" if el.find("rest") is not None else (
                    el.findtext("pitch/step") + (el.findtext("pitch/alter") or "") + el.findtext("pitch/octave")
                )
                notes.append((pitch, Fraction(int(el.findtext("duration")), divisions), el.find("chord") is not None,
                              tuple(t.get("type") for t in el.findall("tie")), el.findtext("type"), len(el.findall("dot"))))
        out[part.get("id")] = notes
    return out


def test_quartet_notes_match_the_previous_converter(lilypond, tmp_path):
    """The committed MusicXML was written by the tree-reading converter.

    Differences the event reader makes on purpose, not checked here:
    - accents on chords, bowings and fermatas the old reader lost are now written
    - each movement ends on its last real measure; the old reader added an empty
      measure holding only the final barline
    - a few hairpin stops the old reader lost are now written
    """

    out = tmp_path / "quartet.musicxml"
    report_path = tmp_path / "quartet.json"
    status = cli.main([str(ROOT / "Shostakovich-String-Quartet-8.ly"), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["dropped"] == []
    assert {w["kind"] for w in report["warnings"]} == {"multiple-scores", "empty-score"}

    expected = [ROOT / "Shostakovich-String-Quartet-8.musicxml", *sorted((ROOT / "Shostakovich-String-Quartet-8.exports").glob("*.musicxml"))]
    written = [out, *sorted((tmp_path / "quartet.exports").glob("*.musicxml"))]
    assert [p.name for p in written[1:]] == [p.name for p in expected[1:]]
    total = 0
    for old, new in zip(expected, written):
        a, b = note_sequence(old), note_sequence(new)
        assert a == b, old.name
        total += sum(len(v) for v in a.values())
    assert total > 10_000
