from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback

from .converter import ConversionError, convert_file
from .lilypond import LilyPondError
from .report import ReportData, has_dropped, write_report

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
        "--xml-export",
        help="Path to python-ly's xml-export.ily. Overrides LY_TO_MUSICXML_XML_EXPORT.",
    )
    parser.add_argument(
        "--expect-lilypond-version",
        metavar="VERSION",
        help="Fail unless LilyPond reports exactly this version, for example 2.27.6.",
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
            xml_export=args.xml_export,
            expect_lilypond_version=args.expect_lilypond_version,
        )
    except LilyPondError as exc:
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
