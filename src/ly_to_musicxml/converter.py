from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil
import tempfile

from . import convert_ly as convert_ly_module

from .lilypond import lilypond_version, record_events, resolve_lilypond_binary, check_lilypond_version
from .model import Issue
from .musicxml_writer import write_score
from .timeline import build_document
from .report import OutputRecord, ReportData, ScoreIssues


class ConversionError(RuntimeError):
    """The conversion failed after LilyPond ran. ``report`` holds what is known."""

    def __init__(self, message: str, report: ReportData) -> None:
        super().__init__(message)
        self.report = report


@dataclass(slots=True)
class ConversionResult:
    written_files: list[Path]
    warnings: list[str] = field(default_factory=list)
    lilypond_version: str | None = None
    report: ReportData | None = None


def convert_file(
    input_path: str | Path,
    output_path: str | Path | None = None,
    lilypond_bin: str | Path | None = None,
    *,
    expect_lilypond_version: str | None = None,
    lyrics_language: str | None = None,
    unfold_repeats: bool = False,
    convert_ly: bool = False,
    keep_converted: str | Path | None = None,
    assume_version: str | None = None,
) -> ConversionResult:
    input_file = Path(input_path).resolve()
    primary_output = Path(output_path).resolve() if output_path else input_file.with_suffix(".musicxml")
    if not convert_ly:
        return _convert(input_file, primary_output, lilypond_bin, expect_lilypond_version, lyrics_language, unfold_repeats, None)

    lilypond = resolve_lilypond_binary(lilypond_bin)
    version = lilypond_version(lilypond)
    check_lilypond_version(version, expect_lilypond_version)
    if keep_converted is not None:
        work = Path(keep_converted).resolve()
        if work.exists() and any(work.iterdir()):
            raise convert_ly_module.ConvertLyError(f"--keep-converted directory is not empty: {work}")
        conversion = convert_ly_module.prepare(input_file, lilypond, version, work, assume_version=assume_version)
        return _convert(input_file, primary_output, lilypond, expect_lilypond_version, lyrics_language, unfold_repeats, conversion)
    with tempfile.TemporaryDirectory(prefix="ly-to-musicxml-convert-") as temp:
        conversion = convert_ly_module.prepare(input_file, lilypond, version, Path(temp), assume_version=assume_version)
        return _convert(input_file, primary_output, lilypond, expect_lilypond_version, lyrics_language, unfold_repeats, conversion)


def _convert(
    input_file: Path,
    primary_output: Path,
    lilypond_bin: str | Path | None,
    expect_lilypond_version: str | None,
    lyrics_language: str | None,
    unfold_repeats: bool,
    conversion: "convert_ly_module.Conversion | None",
) -> ConversionResult:

    extraction = record_events(
        conversion.main if conversion is not None else input_file,
        lilypond_bin=lilypond_bin,
        expect_lilypond_version=expect_lilypond_version,
        unfold_repeats=unfold_repeats,
    )
    report = ReportData(
        unfolded=unfold_repeats,
        input_path=input_file,
        lilypond_binary=extraction.lilypond_path,
        lilypond_version=extraction.lilypond_version,
    )
    if conversion is not None:
        report.convert_ly = {"ran": conversion.ran, "files": [f.to_json() for f in conversion.files]}
    for line in extraction.warnings:
        kind = "scheme" if line.startswith("Score contains embedded Scheme") else "lilypond-warning"
        report.general_issues.append(Issue(kind=kind, message=line))

    parsed = build_document(extraction.books, lyrics_language=lyrics_language, unfolded=unfold_repeats)
    if conversion is not None:
        _point_at_originals(parsed, report, conversion)

    warnings = list(extraction.warnings)
    warnings.extend(parsed.warnings)

    scores_to_write = []
    for book in parsed.books:
        for score_index, score in enumerate(book.scores, start=1):
            issues = list(score.issues)
            if score.is_empty:
                message = f"Skipping empty score from book {book.index}, score {score_index}."
                warnings.append(message)
                issues.append(Issue(kind="empty-score", message=message))
            report.score_issues.append(ScoreIssues(book=book.index, score=score_index, issues=issues))
            if not score.is_empty:
                scores_to_write.append((book.index, score_index, score))

    if not scores_to_write:
        report.status = "converter-error"
        report.error = "No non-empty scores were produced from the LilyPond input."
        raise ConversionError(report.error, report)

    _cleanup_previous_outputs(primary_output)

    written_files: list[Path] = []
    for output_index, (book_index, score_index, score) in enumerate(scores_to_write):
        if output_index == 0:
            target_path = primary_output
        else:
            target_path = _additional_output_path(primary_output, book_index, score_index)
            message = (
                f"Input contains multiple scores; wrote an additional MusicXML file to "
                f"{target_path.relative_to(primary_output.parent)}."
            )
            warnings.append(message)
            report.general_issues.append(Issue(kind="multiple-scores", message=message))
        write_score(score, target_path)
        written_files.append(target_path)
        report.outputs.append(OutputRecord(path=target_path, book=book_index, score=score_index, parsed=score))

    return ConversionResult(
        written_files=written_files,
        warnings=warnings,
        lilypond_version=extraction.lilypond_version,
        report=report,
    )


def _point_at_originals(parsed, report: ReportData, conversion: "convert_ly_module.Conversion") -> None:
    """Issues name the original files, not the working copies. Line numbers
    refer to the convert-ly output, which can differ from the original."""

    names = {str(copy): str(original) for copy, original in conversion.originals.items()}

    def fix(issue: Issue) -> None:
        if issue.origin and issue.origin.get("file") in names:
            issue.origin = {**issue.origin, "file": names[issue.origin["file"]]}
        for copy, original in names.items():
            issue.message = issue.message.replace(copy, original)

    for issue in report.general_issues:
        fix(issue)
    for book in parsed.books:
        for score in book.scores:
            for issue in score.issues:
                fix(issue)


def _additional_output_path(primary_output: Path, book_index: int, score_index: int) -> Path:
    export_dir = primary_output.parent / f"{primary_output.stem}.exports"
    return export_dir / f"book-{book_index:02d}-score-{score_index:02d}{primary_output.suffix}"


def _cleanup_previous_outputs(primary_output: Path) -> None:
    export_dir = primary_output.parent / f"{primary_output.stem}.exports"
    if export_dir.exists():
        shutil.rmtree(export_dir)

    legacy_pattern = f"{primary_output.stem}.book*.score*{primary_output.suffix}"
    for legacy_file in primary_output.parent.glob(legacy_pattern):
        if legacy_file.is_file():
            legacy_file.unlink()
