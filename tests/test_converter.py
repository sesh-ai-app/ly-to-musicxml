from __future__ import annotations

import xml.etree.ElementTree as etree
from pathlib import Path

from ly_to_musicxml.converter import _additional_output_path, _cleanup_previous_outputs, convert_file


def test_additional_outputs_use_exports_directory(tmp_path: Path) -> None:
    primary = tmp_path / "score.musicxml"
    export_dir = tmp_path / "score.exports"
    legacy = tmp_path / "score.book02.score01.musicxml"

    export_dir.mkdir()
    (export_dir / "book-02-score-01.musicxml").write_text("new", encoding="utf-8")
    legacy.write_text("old", encoding="utf-8")

    assert _additional_output_path(primary, 2, 1) == export_dir / "book-02-score-01.musicxml"

    _cleanup_previous_outputs(primary)

    assert not export_dir.exists()
    assert not legacy.exists()


def test_minimal_score_converts(lilypond: Path, fixtures: Path, tmp_path: Path) -> None:
    output = tmp_path / "minimal.musicxml"
    result = convert_file(fixtures / "minimal.ly", output, lilypond_bin=lilypond)

    assert result.written_files == [output]
    root = etree.parse(output).getroot()
    assert root.tag == "score-partwise"
    assert root.attrib.get("version") == "4.0"
    assert len(root.findall("part")) == 1
    assert len(root.findall(".//note")) > 0


def test_ottava_writes_true_pitches(lilypond: Path, fixtures: Path, tmp_path: Path) -> None:
    output = tmp_path / "ottava.musicxml"
    result = convert_file(fixtures / "ottava.ly", output, lilypond_bin=lilypond)

    assert result.written_files == [output]
    root = etree.parse(output).getroot()
    octaves = [note.findtext("pitch/octave") for note in root.findall(".//note")]
    shifts = [direction.attrib for direction in root.findall(".//direction-type/octave-shift")]
    assert octaves == ["4", "5", "4"]
    assert shifts == [{"type": "down", "size": "8"}, {"type": "stop", "size": "8"}]
