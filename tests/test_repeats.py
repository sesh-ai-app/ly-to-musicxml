"""Task F10: repeats and voltas (lilypond-conversion Requirement 7), with the
property that unfolding the written repeats gives the same notes as
``--unfold-repeats`` (7.7, Property C3)."""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as etree
from fractions import Fraction
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import validate_musicxml
from ly_to_musicxml import cli

ROOT = Path(__file__).resolve().parents[1]
REPEATS = ROOT / "tests" / "fixtures" / "repeats"


def convert(source: Path, out_dir: Path, lilypond: Path, *extra: str) -> tuple[list[etree.Element], dict]:
    out = out_dir / ("unfolded.musicxml" if extra else "out.musicxml")
    report_path = out_dir / ("unfolded.json" if extra else "report.json")
    status = cli.main([str(source), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond), *extra])
    assert status == cli.EXIT_OK, report_path.read_text(encoding="utf-8")
    paths = [out, *sorted((out_dir / f"{out.stem}.exports").glob("*.musicxml"))]
    for path in paths:
        validate_musicxml(path)
    return [etree.parse(p).getroot() for p in paths], json.loads(report_path.read_text(encoding="utf-8"))


def barlines(part: etree.Element) -> list[tuple]:
    out = []
    for measure in part.findall("measure"):
        for bar in measure.findall("barline"):
            ending, repeat = bar.find("ending"), bar.find("repeat")
            out.append((
                measure.get("number"), bar.get("location"),
                (repeat.get("direction"), repeat.get("times")) if repeat is not None else None,
                (ending.get("number"), ending.get("type"), ending.text) if ending is not None else None,
            ))
    return out


def unfold(part: etree.Element) -> list[tuple[str, Fraction]]:
    """Play a part as written, following repeats and endings, and return its
    notes as (pitch, duration in quarters). Measures are cut into segments at
    middle barlines, so repeats inside a measure are followed too."""

    divisions = 1
    segments = []  # [forward, backward times, ending numbers, notes]
    current_ending: list[int] | None = None
    for m in part.findall("measure"):
        if m.findtext("attributes/divisions"):
            divisions = int(m.findtext("attributes/divisions"))
        segment = [False, None, None, []]
        started = False
        for el in m:
            if el.tag == "barline":
                repeat, ending = el.find("repeat"), el.find("ending")
                if ending is not None and ending.get("type") == "start":
                    current_ending = [int(n) for n in ending.get("number").replace(" ", "").split(",")]
                    segment[2] = current_ending
                if repeat is not None and repeat.get("direction") == "backward":
                    segment[1] = int(repeat.get("times") or 2)
                if ending is not None and ending.get("type") in ("stop", "discontinue"):
                    current_ending = None
                if el.get("location") == "middle" and (segment[3] or segment[1]):
                    segments.append(segment)
                    segment = [False, None, current_ending, []]
                if repeat is not None and repeat.get("direction") == "forward":
                    segment[0] = True
            elif el.tag == "note" and el.find("chord") is None:
                if not started and segment[2] is None:
                    segment[2] = current_ending
                started = True
                pitch = "r" if el.find("rest") is not None else el.findtext("pitch/step") + el.findtext("pitch/octave")
                segment[3].append((pitch, Fraction(int(el.findtext("duration")), divisions)))
        if segment[2] is None:
            segment[2] = current_ending
        segments.append(segment)

    played: list[tuple[str, Fraction]] = []
    i, start, done, current, entered = 0, 0, {}, 1, set()
    while i < len(segments):
        forward, backward, numbers, notes = segments[i]
        if forward and i not in entered:
            start, current = i, 1
            entered.add(i)
        if numbers is not None and current not in numbers:
            i += 1
            continue
        played.extend(notes)
        if backward and done.get(i, 1) < backward:
            done[i] = done.get(i, 1) + 1
            current += 1
            i = start
            continue
        i += 1
    return played


def written(part: etree.Element) -> list[tuple[str, Fraction]]:
    divisions = 1
    out = []
    for m in part.findall("measure"):
        if m.findtext("attributes/divisions"):
            divisions = int(m.findtext("attributes/divisions"))
        out.extend(
            ("r" if n.find("rest") is not None else n.findtext("pitch/step") + n.findtext("pitch/octave"),
             Fraction(int(n.findtext("duration")), divisions))
            for n in m.findall("note") if n.find("chord") is None
        )
    return out


def test_dance_with_pickup_has_repeat_signs_inside_measures(lilypond, tmp_path):
    [root], report = convert(REPEATS / "dance.ly", tmp_path, lilypond)
    assert report["dropped"] == [] and report["warnings"] == []
    assert barlines(root.find("part")) == [
        ("3", "middle", ("backward", "2"), None),
        ("3", "middle", ("forward", None), None),
        ("5", "right", ("backward", "2"), None),
    ]
    assert [m.get("number") for m in root.find("part").findall("measure")] == ["1", "2", "3", "4", "5"]


def test_endings_numbers_types_and_text(lilypond, tmp_path):
    [root], _ = convert(REPEATS / "endings.ly", tmp_path, lilypond)
    assert barlines(root.find("part")) == [
        ("2", "left", None, ("1", "start", "1.")),
        ("2", "right", ("backward", "2"), ("1", "stop", None)),
        ("3", "left", None, ("2", "start", "2.")),
        ("3", "right", None, ("2", "discontinue", None)),
        ("4", "left", ("forward", None), None),
        ("5", "left", None, ("1, 2", "start", "1.\u20092.")),
        ("5", "right", ("backward", "3"), ("1, 2", "stop", None)),
        ("6", "left", None, ("3", "start", "3.")),
        ("6", "right", None, ("3", "discontinue", None)),
        ("7", "right", None, None),
    ]
    assert root.find("part").findall("measure")[6].findtext("barline/bar-style") == "light-heavy"


def test_manual_repeat_commands(lilypond, tmp_path):
    [root], report = convert(REPEATS / "manual.ly", tmp_path, lilypond)
    assert barlines(root.find("part")) == [
        ("2", "left", ("forward", None), None),
        ("3", "left", None, ("1", "start", "1.")),
        ("3", "right", ("backward", None), ("1", "stop", None)),
        ("4", "left", None, ("2", "start", "2.")),
        ("4", "right", None, ("2", "discontinue", None)),
    ]
    [unfolded], report = convert(REPEATS / "manual.ly", tmp_path, lilypond, "--unfold-repeats")
    assert any("repeatCommands cannot be unfolded" in w["message"] for w in report["warnings"])


def test_a_shared_repeat_reaches_every_staff_and_segno_warns(lilypond, tmp_path):
    [piano, segno], report = convert(REPEATS / "two-staves.ly", tmp_path, lilypond)
    assert [b for b in barlines(piano.find("part")) if b[2] or b[3]][:2] == [
        ("2", "left", None, ("1", "start", "1.")),
        ("2", "right", ("backward", "2"), ("1", "stop", None)),
    ]
    assert [w["kind"] for w in report["warnings"] if w["kind"] != "multiple-scores"] == ["unsupported-node"]


def test_unfold_repeats_is_reported_and_matches_the_notation(lilypond, tmp_path):
    for name in ("dance", "endings"):
        work = tmp_path / name
        work.mkdir()
        [notation], _ = convert(REPEATS / f"{name}.ly", work, lilypond)
        [unfolded], report = convert(REPEATS / f"{name}.ly", work, lilypond, "--unfold-repeats")
        assert report["outputs"][0]["unfolded"] is True
        assert [b for b in barlines(unfolded.find("part")) if b[2] or b[3]] == []
        assert unfold(notation.find("part")) == written(unfolded.find("part"))


# -- Property C3 ------------------------------------------------------------------

PITCHES = "cdefgab"


@st.composite
def repeat_structure(draw) -> str:
    def bar() -> str:
        return " ".join(f"{draw(st.sampled_from(PITCHES))}'4" for _ in range(4))

    parts = []
    for _ in range(draw(st.integers(1, 3))):
        kind = draw(st.sampled_from(["plain", "repeat", "alternatives"]))
        if kind == "plain":
            parts.append(bar())
            continue
        times = draw(st.integers(2, 3))
        body = " | ".join(bar() for _ in range(draw(st.integers(1, 2))))
        if kind == "repeat":
            parts.append(f"\\repeat volta {times} {{ {body} }}")
        else:
            endings = draw(st.integers(2, times))
            alts = " ".join(f"{{ {bar()} }}" for _ in range(endings))
            parts.append(f"\\repeat volta {times} {{ {body} }} \\alternative {{ {alts} }}")
    return " | ".join(parts)


@settings(max_examples=int(os.environ.get("REPEAT_EXAMPLES", "20")), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(music=repeat_structure())
def test_property_unfolding_the_notation_equals_unfold_repeats(lilypond, tmp_path_factory, music):
    work = tmp_path_factory.mktemp("repeats")
    source = work / "random.ly"
    source.write_text(f'\\version "2.27.6"\n\\score {{ \\new Staff {{ {music} }} }}\n', encoding="utf-8")
    [notation], _ = convert(source, work, lilypond)
    [unfolded], _ = convert(source, work, lilypond, "--unfold-repeats")
    assert unfold(notation.find("part")) == written(unfolded.find("part")), music
