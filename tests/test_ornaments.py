"""Task F13: ornaments, trills and grace notes (lilypond-conversion Requirement 10)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

from conftest import validate_musicxml
from ly_to_musicxml import cli

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ornaments" / "ornaments.ly"


def marks(note: etree.Element) -> list[str]:
    out = []
    notations = note.find("notations")
    for el in notations.iter() if notations is not None else []:
        if el.tag in ("notations", "ornaments", "articulations", "technical"):
            continue
        attributes = ",".join(f"{k}={v}" for k, v in sorted(el.attrib.items()) if k != "number")
        out.append(el.tag + (f"[{attributes}]" if attributes else "") + (f":{el.text}" if el.text and el.text.strip() else ""))
    return out


def convert(tmp_path: Path, lilypond: Path) -> tuple[etree.Element, dict]:
    out = tmp_path / "out.musicxml"
    report = tmp_path / "report.json"
    assert cli.main([str(FIXTURE), "-o", str(out), "--report", str(report), "--strict", "--lilypond-bin", str(lilypond)]) == cli.EXIT_OK
    validate_musicxml(out)
    return etree.parse(out).getroot(), json.loads(report.read_text(encoding="utf-8"))


def test_ornaments_and_articulations(lilypond, tmp_path):
    root, report = convert(tmp_path, lilypond)
    assert report["dropped"] == []
    notes = [n for n in root.iter("note")]
    assert [marks(n) for n in notes[:12]] == [
        ["trill-mark"], ["inverted-mordent"], ["mordent"], ["turn"],
        ["inverted-turn"], ["inverted-mordent[long=yes]"], ["inverted-mordent[approach=below,long=yes]"], ["mordent[long=yes]"],
        ["staccatissimo"], ["strong-accent"], ["soft-accent"], ["fermata:angled"],
    ]


def test_trill_lines_and_a_trill_pitch_accidental(lilypond, tmp_path):
    root, _ = convert(tmp_path, lilypond)
    m4, m5 = root.find("part").findall("measure")[3:5]
    c, d = m4.findall("note")
    assert marks(c) == ["trill-mark", "wavy-line[type=start]", "wavy-line[type=stop]"] and marks(d) == []
    e, g = m5.findall("note")
    assert marks(e) == ["trill-mark", "wavy-line[type=start]", "wavy-line[type=stop]", "accidental-mark[placement=above]:sharp"]
    assert g.findtext("pitch/step") == "G"  # the trill pitch (fis) is not a note


def test_grace_notes(lilypond, tmp_path):
    root, _ = convert(tmp_path, lilypond)
    m6, m7 = root.find("part").findall("measure")[5:7]

    def describe(measure):
        out = []
        for n in measure.findall("note"):
            grace = n.find("grace")
            kind = "" if grace is None else ("grace/" if grace.get("slash") == "yes" else "grace")
            out.append((kind, n.findtext("pitch/step"), n.findtext("duration"), n.findtext("type"),
                        [s.get("type") for s in n.iter("slur")]))
        return out

    assert describe(m6) == [
        ("grace", "D", None, "16th", []), ("grace", "E", None, "16th", []), ("", "C", "2", "quarter", []),  # \grace
        ("grace/", "E", None, "eighth", ["start"]), ("", "D", "2", "quarter", ["stop"]),  # \acciaccatura
        ("grace", "F", None, "eighth", ["start"]), ("", "E", "2", "quarter", ["stop"]),  # \appoggiatura
        ("grace/", "G", None, "eighth", []), ("", "F", "2", "quarter", []),  # \slashedGrace
    ]
    # \afterGrace: the graces come between the held note and the next one
    assert [(k, p) for k, p, *_ in describe(m7)] == [("", "C"), ("grace", "D"), ("grace", "E"), ("", "C")]
    # grace notes do not count toward the measure (10.5)
    divisions = int(root.find("part/measure/attributes/divisions").text)
    for measure in (m6, m7):
        total = sum(int(n.findtext("duration")) for n in measure.findall("note") if n.find("grace") is None)
        assert Fraction(total, divisions) == 4
