from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback

from .converter import ConversionError, convert_file
from .convert_ly import ConvertLyError
from .lilypond import LilyPondError
from .report import ReportData, has_dropped, write_report

import re

_BCP47 = re.compile(r"[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*")

# Exit statuses (Requirement 2.6, docs/cli.md). argparse exits with 2 on a usage error.
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_DROPPED = 3
EXIT_LILYPOND = 4
EXIT_CONVERTER = 5


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Convert LilyPond files to MusicXML.")
    parser.add_argument("input_file", help="Path to the input .ly file")
    parser.add_argument("-o", "--output", help="Path to the output .musicxml file")
    parser.add_argument(
        "--lilypond-bin",
        help="Path to the LilyPond executable. Overrides LY_TO_MUSICXML_LILYPOND_BIN; otherwise lilypond on PATH is used.",
    )
    parser.add_argument(
        "--expect-lilypond-version",
        metavar="VERSION",
        help="Fail unless LilyPond reports exactly this version, for example 2.27.6.",
    )
    parser.add_argument(
        "--lyrics-language",
        metavar="TAG",
        help="BCP 47 language tag (for example de or la) written as xml:lang on every lyric syllable.",
    )
    parser.add_argument(
        "--unfold-repeats",
        action="store_true",
        help="Write every repeat unfolded, as LilyPond's \\unfoldRepeats does (for comparing with MIDI).",
    )
    parser.add_argument(
        "--convert-ly",
        action="store_true",
        help="Update copies of the input and its included files with convert-ly when their \\version is older than LilyPond's. The originals are not changed.",
    )
    parser.add_argument(
        "--keep-converted",
        metavar="DIR",
        help="With --convert-ly, write the updated copies to DIR (which must be empty or not exist).",
    )
    parser.add_argument(
        "--assume-version",
        metavar="VERSION",
        help="With --convert-ly, convert a main file with no \\version as if written for VERSION.",
    )
    parser.add_argument(
        "--report",
        metavar="PATH",
        help="Write the Conversion_Report (JSON) to PATH, also when the conversion fails.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=f"Exit with status {EXIT_DROPPED} if any notes, rests, lyric syllables or figures were not written.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.lyrics_language is not None and not _BCP47.fullmatch(args.lyrics_language):
        parser.error(f"--lyrics-language: {args.lyrics_language!r} is not a BCP 47 language tag")
    if (args.keep_converted or args.assume_version) and not args.convert_ly:
        parser.error("--keep-converted and --assume-version need --convert-ly")
    if args.assume_version is not None and not re.fullmatch(r"\d+\.\d+(\.\d+)?", args.assume_version):
        parser.error(f"--assume-version: {args.assume_version!r} is not a LilyPond version")
    input_path = Path(args.input_file).expanduser().resolve()

    def finish(data: ReportData, status: int) -> int:
        if args.report:
            write_report(data, args.report)
        return status

    try:
        result = convert_file(
            input_path,
            output_path=args.output,
            lilypond_bin=args.lilypond_bin,
            expect_lilypond_version=args.expect_lilypond_version,
            lyrics_language=args.lyrics_language,
            unfold_repeats=args.unfold_repeats,
            convert_ly=args.convert_ly,
            keep_converted=args.keep_converted,
            assume_version=args.assume_version,
        )
    except (LilyPondError, ConvertLyError) as exc:
        print(str(exc), file=sys.stderr)
        return finish(ReportData(input_path=input_path, status="lilypond-failed", error=_tail(str(exc))), EXIT_LILYPOND)
    except ConversionError as exc:
        print(str(exc), file=sys.stderr)
        return finish(exc.report, EXIT_CONVERTER)
    except Exception as exc:  # any other failure is a Converter error
        traceback.print_exc(file=sys.stderr)
        data = ReportData(input_path=input_path, status="converter-error", error=f"{type(exc).__name__}: {exc}")
        return finish(data, EXIT_CONVERTER)

    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for path in result.written_files:
        print(path)

    data = result.report
    dropped = has_dropped(data)
    if dropped:
        data.status = "converted-with-drops"
    return finish(data, EXIT_DROPPED if dropped and args.strict else EXIT_OK)


def _tail(text: str, lines: int = 40) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


if __name__ == "__main__":  # pragma: no cover - CLI surface
    raise SystemExit(main())
