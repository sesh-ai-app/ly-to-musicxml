"""Task F11: clefs from LilyPond's clef properties (lilypond-conversion Requirement 8)."""

from __future__ import annotations

import xml.etree.ElementTree as etree
from pathlib import Path

from conftest import validate_musicxml
from ly_to_musicxml import cli

CLEFS = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "clefs"


def convert(name: str, tmp_path: Path, lilypond: Path) -> etree.Element:
    out = tmp_path / "out.musicxml"
    assert cli.main([str(CLEFS / f"{name}.ly"), "-o", str(out), "--strict", "--lilypond-bin", str(lilypond)]) == cli.EXIT_OK
    validate_musicxml(out)
    return etree.parse(out).getroot()


def test_every_clef_and_the_same_pitch_under_each(lilypond, tmp_path):
    root = convert("all", tmp_path, lilypond)
    measures = root.find("part").findall("measure")
    clefs = [
        (c.findtext("sign"), c.findtext("line"), c.findtext("clef-octave-change"))
        for m in measures for c in m.iter("clef")
    ]
    assert clefs == [
        ("G", "2", None),  # treble (violin repeats it, so no new clef)
        ("G", "1", None),  # french
        ("G", "2", "-1"),  # treble_8
        ("G", "2", "1"),  # treble^8
        ("C", "1", None),  # soprano
        ("C", "2", None),  # mezzosoprano
        ("C", "3", None),  # alto
        ("C", "4", None),  # tenor
        ("C", "5", None),  # baritone (C form)
        ("F", "3", None),  # varbaritone (F form)
        ("F", "4", None),  # bass
        ("F", "5", None),  # subbass
        ("F", "4", "-1"),  # bass_8
        ("G", "2", "-2"),  # treble_15
        ("percussion", None, None),
    ]
    assert {(n.findtext("pitch/step"), n.findtext("pitch/octave")) for n in root.iter("note")} == {("C", "4")}


def test_clef_changes_inside_a_bar_and_on_the_lower_staff(lilypond, tmp_path):
    root = convert("changes", tmp_path, lilypond)
    first = root.find("part/measure")
    order = []
    for el in first:
        if el.tag == "attributes":
            order.extend(f"clef{c.get('number')}:{c.findtext('sign')}{c.findtext('line')}" for c in el.findall("clef"))
        elif el.tag == "note":
            order.append(f"{el.findtext('pitch/step')}{el.findtext('pitch/octave')}/s{el.findtext('staff')}")
        elif el.tag == "backup":
            order.append("backup")
    assert order == [
        "clef1:G2", "clef2:F4",
        "C5/s1", "clef1:C3", "C4/s1",
        "backup",
        "C3/s2", "D3/s2", "clef2:C4", "E3/s2", "F3/s2",
    ]
