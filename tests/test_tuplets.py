"""Task F12: nested tuplets (lilypond-conversion Requirement 9)."""

from __future__ import annotations

import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

from conftest import validate_musicxml
from ly_to_musicxml import cli

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tuplets" / "nested.ly"


def notes(measure: etree.Element) -> list[tuple]:
    out = []
    for n in measure.findall("note"):
        tm = n.find("time-modification")
        out.append((
            n.findtext("pitch/step"), n.findtext("voice"),
            (tm.findtext("actual-notes"), tm.findtext("normal-notes")) if tm is not None else None,
            [(t.get("type"), t.get("number"), t.findtext("tuplet-actual/tuplet-number"), t.findtext("tuplet-normal/tuplet-number")) for t in n.iter("tuplet")],
        ))
    return out


def test_nested_and_overlapping_tuplets(lilypond, tmp_path):
    out = tmp_path / "out.musicxml"
    assert cli.main([str(FIXTURE), "-o", str(out), "--strict", "--lilypond-bin", str(lilypond)]) == cli.EXIT_OK
    validate_musicxml(out)
    first, second, third = etree.parse(out).getroot().find("part").findall("measure")
    assert notes(first) == [
        ("C", "1", ("3", "2"), [("start", "1", None, None)]),
        ("D", "1", ("15", "8"), [("start", "3", "5", "4")]),  # inner level: product 15:8, own ratio 5:4
        ("E", "1", ("15", "8"), []),
        ("F", "1", ("15", "8"), []),
        ("G", "1", ("15", "8"), []),
        ("A", "1", ("15", "8"), [("stop", "3", None, None)]),
        ("B", "1", ("3", "2"), [("stop", "1", None, None)]),
        ("C", "1", None, []),
    ]
    assert [t for *_, t in notes(second)][:3] == [[("start", "1", None, None)], [], [("stop", "1", None, None)]]
    numbers = {(v, t[1]) for _, v, _, ts in notes(third) for t in ts}
    assert numbers == {("1", "1"), ("2", "2")}
    # every measure still adds up (9.3)
    for measure in (first, second, third):
        by_voice: dict[str, Fraction] = {}
        for el in measure:
            if el.tag in ("note", "forward") and el.find("chord") is None:
                v = el.findtext("voice") or "1"
                by_voice[v] = by_voice.get(v, Fraction(0)) + int(el.findtext("duration"))
        assert len(set(by_voice.values())) == 1
