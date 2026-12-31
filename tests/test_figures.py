"""Task F9: figured bass (lilypond-conversion Requirement 6)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

from conftest import validate_musicxml
from ly_to_musicxml import cli

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "tests" / "fixtures" / "figures"


def convert(name: str, tmp_path: Path, lilypond: Path) -> tuple[list[etree.Element], dict]:
    out = tmp_path / "out.musicxml"
    report_path = tmp_path / "report.json"
    status = cli.main([str(FIGURES / f"{name}.ly"), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK, report_path.read_text(encoding="utf-8")
    paths = [out, *sorted((tmp_path / "out.exports").glob("*.musicxml"))]
    for path in paths:
        validate_musicxml(path)
    return [etree.parse(p).getroot() for p in paths], json.loads(report_path.read_text(encoding="utf-8"))


def figures(part: etree.Element) -> list[tuple]:
    """Every figured-bass group: (measure, position in quarters, parentheses,
    [(prefix, number, suffix, extend)...], duration in quarters, next note's pitch).
    The position is worked out from note, backup and forward durations."""

    out = []
    divisions = 1
    for measure in part.findall("measure"):
        if measure.findtext("attributes/divisions"):
            divisions = int(measure.findtext("attributes/divisions"))
        t = Fraction(0)
        children = list(measure)
        for k, el in enumerate(children):
            if el.tag == "figured-bass":
                following = children[k + 1] if k + 1 < len(children) else None
                pitch = following.findtext("pitch/step") if following is not None and following.tag == "note" else None
                out.append((
                    measure.get("number"), t, el.get("parentheses") == "yes",
                    [(f.findtext("prefix"), f.findtext("figure-number"), f.findtext("suffix"),
                      f.find("extend").get("type") if f.find("extend") is not None else None) for f in el.findall("figure")],
                    Fraction(int(el.findtext("duration")), divisions) if el.findtext("duration") else None,
                    pitch,
                ))
            elif el.tag in ("note", "forward") and el.find("chord") is None:
                t += Fraction(int(el.findtext("duration")), divisions)
            elif el.tag == "backup":
                t -= Fraction(int(el.findtext("duration")), divisions)
    return out


def test_continuo_extenders_held_notes_and_accidentals(lilypond, tmp_path):
    [root], report = convert("continuo", tmp_path, lilypond)
    assert report["dropped"] == []
    assert figures(root.find("part")) == [
        ("1", 0, False, [(None, None, None, None)], 2, "C"),  # <_>: an empty group
        ("1", 2, False, [(None, "6", None, "start")], 2, "D"),
        ("2", 0, False, [(None, None, None, "stop"), (None, "4", None, None)], 2, "E"),
        ("2", 2, False, [(None, "5", None, "start"), (None, "3", None, None)], 2, None),  # over the held E
        ("3", 0, False, [(None, "6", None, None), (None, None, None, "stop")], 2, "F"),
        ("3", 2, False, [("sharp", None, None, None)], 2, "G"),  # <_+>
    ]


def test_marks_brackets_and_figures_above_the_staff(lilypond, tmp_path):
    [root], report = convert("marks", tmp_path, lilypond)
    assert figures(root.find("part")) == [
        ("1", 0, True, [(None, "6", None, None)], 1, "A"),
        ("1", 1, False, [("natural", "7", None, None), (None, "5", "slash", None)], 1, "B"),
        ("1", 2, False, [(None, "6", "plus", None), (None, "4", "back-slash", None)], 1, "C"),
        ("1", 3, False, [(None, None, None, None)], 1, "D"),
        ("2", 0, True, [("flat", "5", None, None), (None, "3", None, None)], 4, "E"),
    ]
    assert [w["message"][:30] for w in report["warnings"]] == ["Brackets around some figures o"]


def test_figures_go_with_the_continuo_not_the_soprano(lilypond, tmp_path):
    [root, inside], report = convert("cantata", tmp_path, lilypond)
    assert report["dropped"] == []
    soprano, continuo = root.findall("part")
    assert figures(soprano) == []
    assert figures(continuo) == [
        ("1", 1, False, [(None, "6", None, None)], 1, "E"),
        ("1", 2, False, [(None, "6", None, None), (None, "4", None, None)], Fraction(1, 2), "G"),
        ("1", Fraction(5, 2), False, [(None, "5", None, None), (None, "3", None, None)], Fraction(1, 2), None),
    ]
    assert [f[3][0][1] for f in figures(inside.find("part"))] == ["5", "6"]


def test_figures_with_no_staff_are_reported(lilypond, tmp_path):
    source = tmp_path / "alone.ly"
    source.write_text('\\version "2.27.6"\n\\score { \\new FiguredBass \\figuremode { <6>4 <5>4 } }\n', encoding="utf-8")
    report_path = tmp_path / "r.json"
    cli.main([str(source), "-o", str(tmp_path / "o.musicxml"), "--report", str(report_path), "--lilypond-bin", str(lilypond)])
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert [(d["kind"], d["counts"]["figures"]) for d in report["dropped"]] == [("figure-unattached", 2)]
