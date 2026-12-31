from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil

from .lilypond import record_events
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
) -> ConversionResult:
    input_file = Path(input_path).resolve()
    primary_output = Path(output_path).resolve() if output_path else input_file.with_suffix(".musicxml")

    extraction = record_events(
        input_file,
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
    for line in extraction.warnings:
        kind = "scheme" if line.startswith("Score contains embedded Scheme") else "lilypond-warning"
        report.general_issues.append(Issue(kind=kind, message=line))

    parsed = build_document(extraction.books, lyrics_language=lyrics_language, unfolded=unfold_repeats)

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
