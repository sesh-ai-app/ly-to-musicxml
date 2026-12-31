"""Run LilyPond with the event recorder and collect its records.

LilyPond runs as a separate process. A temporary wrapper file includes the
package's ``lily/record-events.ily`` (MIT), replaces LilyPond's book handler with
the recorder's, and then includes the score. For every score LilyPond resolves the
music (``\\include``, variables, ``\\relative``, Scheme) and runs only its
translation step; the recorder writes one JSON line per event. Nothing is laid out
or printed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import textwrap

from .events import BookRecords, read_records

LILYPOND_BIN_ENV = "LY_TO_MUSICXML_LILYPOND_BIN"
RECORDER = Path(__file__).resolve().parent / "lily" / "record-events.ily"


class LilyPondError(RuntimeError):
    pass


class LilyPondVersionError(LilyPondError):
    pass


@dataclass(frozen=True)
class RecordingResult:
    books: list[BookRecords]
    compiler_output: str
    warnings: tuple[str, ...]
    command: tuple[str, ...]
    input_path: Path
    contains_scheme: bool
    lilypond_path: Path
    lilypond_version: str


def resolve_lilypond_binary(explicit_path: str | Path | None = None) -> Path:
    """Find LilyPond from, in order: the explicit path, ``LY_TO_MUSICXML_LILYPOND_BIN``,
    then ``lilypond`` on ``PATH``. There is no machine-specific default."""

    checked: list[str] = []
    for label, value in (("--lilypond-bin", explicit_path), (LILYPOND_BIN_ENV, os.environ.get(LILYPOND_BIN_ENV))):
        if value:
            candidate = Path(value).expanduser()
            if candidate.exists():
                return candidate.resolve()
            checked.append(f"{label}: {candidate} (not found)")
    on_path = shutil.which("lilypond")
    if on_path:
        return Path(on_path).resolve()
    checked.append("PATH: no lilypond executable")
    raise LilyPondError(
        "Unable to locate a LilyPond binary. Pass --lilypond-bin, set LY_TO_MUSICXML_LILYPOND_BIN, or put lilypond on PATH.\n"
        "Checked:\n" + "\n".join(checked)
    )


def lilypond_version(lilypond_path: str | Path) -> str:
    """The version LilyPond reports, for example ``2.27.6``."""

    completed = subprocess.run([str(lilypond_path), "--version"], capture_output=True, text=True, check=False)
    match = re.search(r"GNU LilyPond (\d+\.\d+\.\d+)", completed.stdout)
    if completed.returncode != 0 or not match:
        raise LilyPondError(f"Could not read the version of {lilypond_path}:\n{(completed.stdout + completed.stderr).strip()}")
    return match.group(1)


def check_lilypond_version(actual: str, expected: str | None) -> None:
    if expected is not None and actual != expected:
        raise LilyPondVersionError(f"LilyPond {actual} was found, but {expected} was expected (--expect-lilypond-version).")


def record_events(
    input_path: str | Path,
    lilypond_bin: str | Path | None = None,
    *,
    expect_lilypond_version: str | None = None,
    unfold_repeats: bool = False,
) -> RecordingResult:
    score_path = Path(input_path).expanduser().resolve()
    if not score_path.exists():
        raise LilyPondError(f"Input file does not exist: {score_path}")

    lilypond_path = resolve_lilypond_binary(lilypond_bin)
    version = lilypond_version(lilypond_path)
    check_lilypond_version(version, expect_lilypond_version)
    contains_scheme = _score_contains_scheme(score_path)

    with tempfile.TemporaryDirectory(prefix="ly-to-musicxml-") as temp_dir_str:
        temp_dir = Path(temp_dir_str)
        records_path = temp_dir / "events.jsonl"
        wrapper_path = temp_dir / "record-wrapper.ly"
        wrapper_path.write_text(_build_wrapper_source(score_path, records_path, version, unfold_repeats), encoding="utf-8")

        command = (
            str(lilypond_path),
            "-dno-print-pages",
            "-dno-point-and-click",
            "-o",
            str(temp_dir / "out"),
            str(wrapper_path),
        )
        completed = subprocess.run(command, cwd=str(score_path.parent), text=True, capture_output=True, check=False)
        compiler_output = completed.stdout + (completed.stderr or "")

        if completed.returncode != 0:
            raise LilyPondError(f"LilyPond extraction failed with exit code {completed.returncode}.\n{compiler_output.strip()}")
        if not records_path.exists():
            raise LilyPondError(
                "LilyPond completed successfully but wrote no event records.\n"
                f"Compiler output:\n{compiler_output.strip()}"
            )
        books = read_records(records_path)

    if not any(book.scores for book in books):
        raise LilyPondError(f"LilyPond produced no top-level books or scores to convert.\nCompiler output:\n{compiler_output.strip()}")

    return RecordingResult(
        books=books,
        compiler_output=compiler_output,
        warnings=tuple(_extract_warning_lines(compiler_output, contains_scheme)),
        command=command,
        input_path=score_path,
        contains_scheme=contains_scheme,
        lilypond_path=lilypond_path,
        lilypond_version=version,
    )


def _build_wrapper_source(score_path: Path, records_path: Path, version: str, unfold_repeats: bool = False) -> str:
    return textwrap.dedent(
        f"""\
        \\version "{version}"

        #(define recorder-output-path "{_scheme_path_literal(records_path)}")
        #(define recorder-unfold-all {"#t" if unfold_repeats else "#f"})
        \\include "{_scheme_path_literal(RECORDER)}"
        #(ly:parser-define! 'toplevel-book-handler recorder-book-handler)

        #(define old-option-relative-includes (ly:get-option 'relative-includes))
        #(ly:set-option 'relative-includes #t)
        \\include "{_scheme_path_literal(score_path)}"
        #(ly:set-option 'relative-includes old-option-relative-includes)
        """
    )


def _scheme_path_literal(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace('"', r"\"")


def _score_contains_scheme(score_path: Path) -> bool:
    text = score_path.read_text(encoding="utf-8", errors="ignore")
    return any(marker in text for marker in ("#(", "$(", "#{", "#'", '#"'))


def _extract_warning_lines(compiler_output: str, contains_scheme: bool) -> list[str]:
    warnings: list[str] = []
    for line in compiler_output.splitlines():
        if re.search(r"(^warning:|: warning:)", line, re.IGNORECASE):
            warnings.append(line.strip())
    if contains_scheme:
        warnings.append(
            "Score contains embedded Scheme. Output reflects one compiler evaluation and may vary if the Scheme is nondeterministic."
        )
    return warnings
