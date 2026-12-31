"""Task F6: every voice on a staff is written (lilypond-conversion Requirement 3).

Snippet tests check voice numbers, backup and forward, stems and slurs note by
note. The property test (F6.1, Properties C1 and C2) converts random two- and
three-voice snippets and checks that every note is written and that every
voice fills every measure.
"""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import validate_musicxml
from ly_to_musicxml import cli

ROOT = Path(__file__).resolve().parents[1]
VOICES = ROOT / "tests" / "fixtures" / "voices"


def convert(source: Path, out_dir: Path, lilypond: Path) -> tuple[etree.Element, dict]:
    out = out_dir / "out.musicxml"
    report_path = out_dir / "report.json"
    status = cli.main([str(source), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK
    validate_musicxml(out)
    return etree.parse(out).getroot(), json.loads(report_path.read_text(encoding="utf-8"))


def items(root: etree.Element) -> list[list[str]]:
    """Per measure: notes as ``[+]PitchOctave:duration:voice[:stem]``, plus backup and forward."""

    out = []
    for measure in root.find("part").findall("measure"):
        row = []
        for el in measure:
            if el.tag == "note":
                pitch = "r" if el.find("rest") is not None else el.findtext("pitch/step") + el.findtext("pitch/octave")
                text = ("+" if el.find("chord") is not None else "") + f"{pitch}:{el.findtext('duration')}:v{el.findtext('voice')}"
                if el.findtext("stem"):
                    text += f":{el.findtext('stem')}"
                row.append(text)
            elif el.tag in ("backup", "forward"):
                row.append(f"{el.tag}:{el.findtext('duration')}" + (f":v{el.findtext('voice')}" if el.findtext("voice") else ""))
        out.append(row)
    return out


def voice_fill(root: etree.Element) -> list[dict[str, Fraction]]:
    """Per measure, per voice: the time its notes and forwards cover."""

    rows = []
    divisions = 1
    for part in root.findall("part"):
        for measure in part.findall("measure"):
            if measure.findtext("attributes/divisions"):
                divisions = int(measure.findtext("attributes/divisions"))
            fill: dict[str, Fraction] = {}
            for el in measure:
                if el.tag in ("note", "forward") and el.find("chord") is None and el.find("grace") is None:
                    voice = el.findtext("voice") or "1"
                    fill[voice] = fill.get(voice, Fraction(0)) + Fraction(int(el.findtext("duration")), divisions)
            rows.append(fill)
    return rows


def test_backslash_voices_keep_the_main_line_as_voice_1(lilypond, tmp_path):
    root, report = convert(VOICES / "backslash.ly", tmp_path, lilypond)
    assert items(root) == [
        ["C5:4:v1"],
        ["E5:1:v1:up", "D5:1:v1:up", "C5:2:v1:up", "backup:4", "G4:2:v2:down", "A4:2:v2:down"],
        ["B4:4:v1"],
    ]
    assert report["outputs"][0]["parts"][0]["voices"] == [{"staff": 1, "found": 2, "written": 2}]


def test_three_voices_with_a_chord(lilypond, tmp_path):
    root, report = convert(VOICES / "three-voices.ly", tmp_path, lilypond)
    assert items(root) == [
        [
            "E5:2:v1:up", "+G5:2:v1:up", "F5:2:v1:up", "backup:4",
            "C5:1:v2:up", "D5:1:v2:up", "E5:1:v2:up", "F5:1:v2:up", "backup:4",
            "G4:4:v3:down",
        ]
    ]
    assert report["outputs"][0]["parts"][0]["voices"] == [{"staff": 1, "found": 3, "written": 3}]


def test_a_voice_entering_and_leaving_mid_bar_is_padded_with_forward(lilypond, tmp_path):
    root, _ = convert(VOICES / "entering.ly", tmp_path, lilypond)
    assert items(root) == [
        ["C5:1:v1:up", "D5:1:v1:up", "E5:1:v1:up", "F5:1:v1:up", "backup:4", "forward:2:v2", "E4:1:v2:down", "F4:1:v2:down"],
        ["G5:1:v1:up", "A5:1:v1:up", "B5:1:v1:up", "C6:1:v1:up", "backup:4", "G4:1:v2:down", "forward:1:v2", "G4:1:v2:down", "forward:1:v2"],
    ]
    slurs = [(s.get("type"), s.get("number"), n.findtext("voice")) for n in root.iter("note") for s in n.iter("slur")]
    open_in_voice_2 = [number for kind, number, voice in slurs if voice == "2" and kind == "start"]
    open_in_voice_1 = [number for kind, number, voice in slurs if voice == "1" and kind == "start"]
    assert not set(open_in_voice_1) & set(open_in_voice_2)


def test_directions_and_clefs_go_where_their_time_is(lilypond, tmp_path):
    root, _ = convert(VOICES / "dynamics.ly", tmp_path, lilypond)
    first, second = root.find("part").findall("measure")
    children = [el.tag for el in first]
    dynamic = first.find("direction")
    assert dynamic.findtext("voice") == "2" and dynamic.find("offset") is None
    # the p comes after voice 2's first half note, so at beat 3
    assert children.index("direction") > children.index("backup")
    clef_at = [el.tag for el in second].index("attributes")
    before = [el for el in list(second)[:clef_at] if el.tag == "note"]
    assert [n.findtext("voice") for n in before] == ["1", "2"]
    assert second.find("attributes/clef/sign").text == "C"


@pytest.mark.parametrize("name", ["backslash", "three-voices", "entering", "dynamics"])
def test_every_voice_fills_every_measure(lilypond, tmp_path, name):
    root, _ = convert(VOICES / f"{name}.ly", tmp_path, lilypond)
    for fill in voice_fill(root):
        assert set(fill.values()) == {Fraction(4)}


# -- F6.1: property test ----------------------------------------------------------

DURATIONS = {"4": Fraction(1, 4), "8": Fraction(1, 8), "2": Fraction(1, 2), "8.": Fraction(3, 16), "16": Fraction(1, 16)}
PITCHES = ["c", "d", "e", "f", "g", "a", "b"]


@st.composite
def voice_line(draw, bars: int) -> tuple[str, int]:
    """A line of random notes, rests and spacers filling ``bars`` bars of 4/4."""

    tokens, notes = [], 0
    for _ in range(bars):
        left = Fraction(1)
        while left > 0:
            choices = [d for d, v in DURATIONS.items() if v <= left]
            duration = draw(st.sampled_from(choices))
            kind = draw(st.sampled_from(["note", "note", "note", "rest", "spacer"]))
            if kind == "note":
                tokens.append(f"{draw(st.sampled_from(PITCHES))}'{duration}")
                notes += 1
            else:
                tokens.append(("r" if kind == "rest" else "s") + duration)
            left -= DURATIONS[duration]
        tokens.append("|")
    return " ".join(tokens), notes


@st.composite
def snippet(draw) -> tuple[str, int, int]:
    bars = draw(st.integers(1, 3))
    count = draw(st.integers(2, 3))
    lines = [draw(voice_line(bars)) for _ in range(count)]
    voices = "\n".join(f"    \\new Voice {{ {line} }}" for line, _ in lines)
    source = f'\\version "2.27.6"\n\\score {{\n  \\new Staff <<\n{voices}\n  >>\n}}\n'
    return source, sum(n for _, n in lines), bars


@settings(max_examples=int(os.environ.get("VOICE_EXAMPLES", "30")), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(case=snippet())
def test_property_random_voices_are_written_in_full(lilypond, tmp_path_factory, case):
    """Properties C1 and C2: notes written equal notes generated, nothing is
    dropped, and every voice fills every measure."""

    source, notes, bars = case
    work = tmp_path_factory.mktemp("voices")
    path = work / "random.ly"
    path.write_text(source, encoding="utf-8")
    root, report = convert(path, work, lilypond)
    assert report["dropped"] == []
    written = sum(1 for n in root.iter("note") if n.find("pitch") is not None)
    assert written == notes, source
    fills = voice_fill(root)
    assert len(fills) == bars, source
    for fill in fills:
        assert all(value == Fraction(4) for value in fill.values()), source
