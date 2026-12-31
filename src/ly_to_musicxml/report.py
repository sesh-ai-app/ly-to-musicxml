"""The Conversion_Report: a JSON record of one conversion (lilypond-conversion Requirement 2).

The report lists the input, the LilyPond and Converter versions, every output with
its parts and voice counts, every warning, and every Dropped_Music item (music the
Converter did not write) with its kind, place, source location and counts. Its
shape is defined by ``docs/conversion-report.schema.json``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any

from .model import Issue, Score

SCHEMA_VERSION = 1
COMMIT_ENV = "LY_TO_MUSICXML_COMMIT"

# The closed list of warning and Dropped_Music kinds (Requirement 2.3).
ISSUE_KINDS = frozenset(
    {
        "unsupported-node",
        "unsupported-context",
        "unsupported-attachment",
        "unsupported-barline",
        "outside-staff",
        "not-translated",
        "voice-dropped",
        "partcombine",
        "autochange",
        "staff-change",
        "nested-tuplet",
        "lyric-unaligned",
        "figure-unattached",
        "event-chord-empty",
        "time-signature-missing",
        "measure-overfilled",
        "slur-unmatched",
        "breath-unattached",
        "empty-score",
        "multiple-scores",
        "scheme",
        "lilypond-warning",
        "other",
    }
)

STATUSES = ("converted", "converted-with-drops", "lilypond-failed", "converter-error")
_VERSION = re.compile(r'\\version\s+"([^"]+)"')


@dataclass(slots=True)
class OutputRecord:
    path: Path
    book: int
    score: int
    parsed: Score


@dataclass(slots=True)
class ScoreIssues:
    book: int
    score: int
    issues: list[Issue]


@dataclass(slots=True)
class ReportData:
    input_path: Path
    lilypond_binary: Path | None = None
    lilypond_version: str | None = None
    outputs: list[OutputRecord] = field(default_factory=list)
    score_issues: list[ScoreIssues] = field(default_factory=list)
    general_issues: list[Issue] = field(default_factory=list)
    status: str = "converted"
    error: str | None = None
    unfolded: bool = False
    convert_ly: dict[str, Any] | None = None


def declared_version(path: Path) -> str | None:
    """The ``\\version`` the source declares, if any."""

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _VERSION.search(text)
    return match.group(1) if match else None


def converter_version() -> str | None:
    try:
        return metadata.version("ly-to-musicxml")
    except metadata.PackageNotFoundError:
        return None


def converter_commit() -> str | None:
    """``LY_TO_MUSICXML_COMMIT`` (set by images), else the Git commit of a checkout."""

    configured = os.environ.get(COMMIT_ENV)
    if configured:
        return configured
    package_dir = Path(__file__).resolve().parent
    try:
        done = subprocess.run(
            ["git", "-C", str(package_dir), "rev-parse", "HEAD"], capture_output=True, text=True, check=False, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    commit = done.stdout.strip()
    return commit if done.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", commit) else None


def _issue_json(issue: Issue, book: int | None, score: int | None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "kind": issue.kind if issue.kind in ISSUE_KINDS else "other",
        "message": issue.message,
        "book": book,
        "score": score,
        "part": issue.part,
        "measure": issue.measure,
        "origin": issue.origin,
        "node": issue.node,
    }
    if issue.dropped:
        entry["counts"] = {key: int(issue.counts.get(key, 0)) for key in ("notes", "rests", "syllables", "figures")}
    return entry


def has_dropped(data: ReportData) -> bool:
    return any(issue.dropped for group in data.score_issues for issue in group.issues) or any(
        issue.dropped for issue in data.general_issues
    )


def build_report(data: ReportData) -> dict[str, Any]:
    warnings: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    for issue in data.general_issues:
        (dropped if issue.dropped else warnings).append(_issue_json(issue, None, None))
    for group in data.score_issues:
        for issue in group.issues:
            (dropped if issue.dropped else warnings).append(_issue_json(issue, group.book, group.score))

    outputs = []
    for output in data.outputs:
        outputs.append(
            {
                "path": str(output.path),
                "book": output.book,
                "score": output.score,
                "unfolded": data.unfolded,
                "midi": output.parsed.midi,
                "parts": [
                    {
                        "id": part.identifier,
                        "name": part.name,
                        "staves": max((v.staff for v in part.voices), default=1),
                        "measures": len(part.measures),
                        "voices": [{"staff": v.staff, "found": v.found, "written": v.written} for v in part.voices],
                    }
                    for part in output.parsed.parts
                ],
            }
        )

    return {
        "schemaVersion": SCHEMA_VERSION,
        "status": data.status,
        "error": data.error,
        "input": str(data.input_path),
        "declaredVersion": declared_version(data.input_path),
        "converter": {"version": converter_version(), "commit": converter_commit()},
        "lilypond": {
            "version": data.lilypond_version,
            "binary": str(data.lilypond_binary) if data.lilypond_binary else None,
        },
        "convertLy": data.convert_ly or {"ran": False, "files": []},
        "outputs": outputs,
        "warnings": warnings,
        "dropped": dropped,
    }


def write_report(data: ReportData, path: str | Path) -> dict[str, Any]:
    report = build_report(data)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
