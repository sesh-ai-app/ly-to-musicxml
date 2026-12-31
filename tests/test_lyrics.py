"""Task F8: lyrics (lilypond-conversion Requirement 5), and F8.1 (Property C4)."""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as etree
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from conftest import validate_musicxml
from ly_to_musicxml import cli

ROOT = Path(__file__).resolve().parents[1]
LYRICS = ROOT / "tests" / "fixtures" / "lyrics"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def convert(source: Path, tmp_path: Path, lilypond: Path, *extra: str) -> tuple[list[etree.Element], dict]:
    out = tmp_path / "out.musicxml"
    report_path = tmp_path / "report.json"
    status = cli.main([str(source), "-o", str(out), "--report", str(report_path), "--strict", "--lilypond-bin", str(lilypond), *extra])
    assert status == cli.EXIT_OK, report_path.read_text(encoding="utf-8")
    paths = [out, *sorted((tmp_path / "out.exports").glob("*.musicxml"))]
    for path in paths:
        validate_musicxml(path)
    return [etree.parse(p).getroot() for p in paths], json.loads(report_path.read_text(encoding="utf-8"))


def sung(part: etree.Element) -> list[tuple[str, list[tuple]]]:
    """Per note: its pitch and its lyrics as (number, name, [(syllabic, text)...], extend)."""

    out = []
    for note in part.iter("note"):
        lyrics = []
        for lyric in note.findall("lyric"):
            pieces = []
            syllabic = None
            for child in lyric:
                if child.tag == "syllabic":
                    syllabic = child.text
                elif child.tag == "text":
                    pieces.append((syllabic, child.text))
                    syllabic = None
            extend = lyric.find("extend")
            lyrics.append((lyric.get("number"), lyric.get("name"), pieces, extend.get("type") if extend is not None else None))
        out.append(((note.findtext("pitch/step") or "r") + (note.findtext("pitch/octave") or ""), lyrics))
    return out


def test_melismas_hyphens_and_extenders(lilypond, tmp_path):
    [root], report = convert(LYRICS / "melismas.ly", tmp_path, lilypond)
    assert report["dropped"] == []
    assert sung(root.find("part")) == [
        ("C5", [("1", None, [("begin", "Ky")], None)]),
        ("D5", []),  # slur melisma
        ("E5", [("1", None, [("middle", "ri")], None)]),
        ("E5", []),  # tied: no new syllable
        ("F5", [("1", None, [("end", "e")], "start")]),
        ("G5", []),  # \melisma
        ("A5", [("1", None, [], "stop")]),  # the extender ends here
        ("B5", [("1", None, [("begin", "e")], None)]),
        ("C6", [("1", None, [("end", "lei")], None)]),
        ("B5", []),  # "_" placeholder
        ("A5", [("1", None, [("single", "son")], None)]),
        ("G5", []),
    ]


def test_two_verses_stanzas_elision_and_ignore_melismata(lilypond, tmp_path):
    [root], _ = convert(LYRICS / "verses.ly", tmp_path, lilypond)
    assert sung(root.find("part")) == [
        ("G4", [("1", "1.", [("begin", "Grü")], None), ("2", "2.", [("single", "Je"), ("single", "ich")], None)]),
        ("A4", [("1", "1.", [("end", "ße")], "start"), ("2", "2.", [("begin", "lie")], None)]),
        ("B4", [("1", "1.", [], "stop"), ("2", "2.", [("end", "be")], None)]),
        ("C5", [("1", "1.", [("single", "dich")], None)]),
    ]
    elision = root.find("part").find("measure/note/lyric[@number='2']/elision")
    assert elision is not None


def test_addlyrics_own_durations_and_associated_voice(lilypond, tmp_path):
    [plain, timed, switched], report = convert(LYRICS / "addlyrics.ly", tmp_path, lilypond)
    assert report["dropped"] == []
    assert sung(plain.find("part")) == [
        ("C4", [("1", None, [("begin", "Lob")], None)]),
        ("D4", [("1", None, [("end", "sei")], None)]),
        ("E4", [("1", None, [("single", "Gott")], None)]),
    ]
    assert sung(timed.find("part")) == [
        ("C4", [("1", None, [("single", "Ein")], None)]),
        ("D4", []),
        ("E4", [("1", None, [("single", "fe")], None)]),
    ]
    by_voice = {}
    for note in switched.iter("note"):
        for lyric in note.findall("lyric"):
            by_voice[lyric.findtext("text")] = (note.findtext("voice"), note.findtext("pitch/step"))
    # \set associatedVoice takes effect one syllable later
    assert by_voice == {"Al": ("1", "C"), "le": ("1", "D"), "lu": ("2", "D")}


def test_choir_lyrics_on_their_parts_and_null_voice_alignment(lilypond, tmp_path):
    [root], report = convert(LYRICS / "choir.ly", tmp_path, lilypond)
    assert report["dropped"] == []
    soprano, alto = root.findall("part")
    assert [text for _, lyrics in sung(soprano) for *_, pieces, _ in lyrics for _, text in pieces] == ["A", "men,", "A"]
    assert [text for _, lyrics in sung(alto) for *_, pieces, _ in lyrics for _, text in pieces] == ["Lob,", "Ehr", "und"]
    assert len(list(alto.iter("note"))) == 3  # the NullVoice is not written


def test_language_is_written_on_every_syllable(lilypond, tmp_path):
    [root], _ = convert(LYRICS / "verses.ly", tmp_path, lilypond, "--lyrics-language", "de")
    texts = list(root.iter("text"))
    assert texts and all(t.get(XML_LANG) == "de" for t in texts)


def test_no_language_without_the_option(lilypond, tmp_path):
    [root], _ = convert(LYRICS / "verses.ly", tmp_path, lilypond)
    assert all(t.get(XML_LANG) is None for t in root.iter("text"))


def test_an_invalid_language_tag_is_a_usage_error(tmp_path):
    with pytest.raises(SystemExit) as error:
        cli.main([str(LYRICS / "verses.ly"), "--lyrics-language", "German!"])
    assert error.value.code == cli.EXIT_USAGE


def test_a_syllable_with_no_note_is_reported(lilypond, tmp_path):
    source = tmp_path / "unaligned.ly"
    source.write_text(
        '\\version "2.27.6"\n\\score { << \\new Staff { c\'2 d\'2 } \\new Lyrics \\lyricmode { a4 b c d } >> }\n',
        encoding="utf-8",
    )
    report_path = tmp_path / "r.json"
    status = cli.main([str(source), "-o", str(tmp_path / "o.musicxml"), "--report", str(report_path), "--lilypond-bin", str(lilypond)])
    assert status == cli.EXIT_OK
    report = json.loads(report_path.read_text(encoding="utf-8"))
    unaligned = [d for d in report["dropped"] if d["kind"] == "lyric-unaligned"]
    assert sum(d["counts"]["syllables"] for d in unaligned) == 2  # b and d fall between notes


# -- F8.1: syllable text survives unchanged (Property C4) ------------------------

SYLLABLE = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu", "Ll"),
        whitelist_characters="äöüÄÖÜßéèàçæœ",
    ),
    min_size=1,
    max_size=8,
)


@settings(max_examples=int(os.environ.get("LYRIC_EXAMPLES", "20")), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(syllables=st.lists(SYLLABLE, min_size=1, max_size=8))
def test_property_syllable_text_is_unchanged_and_in_order(lilypond, tmp_path_factory, syllables):
    work = tmp_path_factory.mktemp("lyrics")
    notes = " ".join("c'4" for _ in syllables)
    words = " ".join(f'"{s}"' for s in syllables)
    source = work / "random.ly"
    source.write_text(
        f'\\version "2.27.6"\n\\score {{ << \\new Voice = "v" {{ {notes} }} \\new Lyrics \\lyricsto "v" {{ {words} }} >> }}\n',
        encoding="utf-8",
    )
    [root], report = convert(source, work, lilypond)
    assert report["dropped"] == []
    assert [t.text for t in root.iter("text")] == syllables
