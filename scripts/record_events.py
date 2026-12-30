"""Throwaway trial runner for task F1: run LilyPond with the event recorder on one
file and print the records. Not part of the package.

    python scripts/record_events.py tests/fixtures/recorder/q3-lyricsto.ly [--filter event] [--print-pages]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDER = ROOT / "src" / "ly_to_musicxml" / "lily" / "record-events.ily"


def lilypond_bin() -> str:
    return os.environ.get("LY_TO_MUSICXML_LILYPOND_BIN", "lilypond")


def lilypond_version(binary: str) -> str:
    first = subprocess.run([binary, "--version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]
    return first.split()[2]


def record(score: Path, *, print_pages: bool = False) -> tuple[list[dict], float, str]:
    binary = lilypond_bin()
    version = lilypond_version(binary)
    with tempfile.TemporaryDirectory(prefix="record-events-", dir=os.environ.get("TRIAL_TMP")) as tmp:
        out = Path(tmp) / "events.jsonl"
        wrapper = Path(tmp) / "wrapper.ly"
        wrapper.write_text(
            f'\\version "{version}"\n'
            f'#(define recorder-output-path "{out.as_posix()}")\n'
            f'\\include "{RECORDER.as_posix()}"\n'
            "#(ly:parser-define! 'toplevel-book-handler recorder-book-handler)\n"
            f'\\include "{score.resolve().as_posix()}"\n',
            encoding="utf-8",
        )
        command = [binary, "-dno-point-and-click", "-o", str(Path(tmp) / "out")]
        if not print_pages:
            command.insert(1, "-dno-print-pages")
        command.append(str(wrapper))
        start = time.monotonic()
        done = subprocess.run(command, capture_output=True, text=True, cwd=score.parent)
        elapsed = time.monotonic() - start
        if done.returncode != 0:
            sys.stderr.write(done.stderr)
            raise SystemExit(done.returncode)
        records = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
        return records, elapsed, done.stderr


def _ctx(n, contexts) -> str:
    c = contexts.get(n)
    if not c:
        return "-"
    return f"{c['type']}#{n}" + (f"({c['id']})" if c["id"] and c["id"] != "\\new" else "")


def _pitch(p) -> str:
    names = "cdefgab"
    alter = {"1/2": "is", "-1/2": "es", 1: "isis", -1: "eses", 0: ""}.get(p["alter"], str(p["alter"]))
    octave = p["octave"] + 1
    return names[p["step"]] + alter + ("'" * octave if octave > 0 else "," * -octave)


def brief(rec, contexts) -> str:
    m = rec.get("moment") or {}
    when = f"{m.get('main')}" + (f"{m.get('grace')}g" if m.get("grace") not in (0, None) else "")
    where = f"t={when:<6} bar={rec.get('bar')} pos={(rec.get('pos') or {}).get('main')} {_ctx(rec.get('ctx'), contexts)} staff={_ctx(rec.get('staff'), contexts)}"
    if rec["rec"] == "event":
        props = rec["props"] if isinstance(rec["props"], dict) else {}
        bits = [rec["kind"]]
        if "pitch" in props:
            bits.append(_pitch(props["pitch"]))
        if "duration" in props:
            d = props["duration"]
            bits.append(f"dur={d['length']}" + (f"*{d['scale']}" if d["scale"] != 1 else ""))
        for key in ("text", "span-direction", "articulation-type", "repeat-count", "return-count", "volta-numbers", "figure", "alteration", "numerator", "denominator", "grace-slash"):
            if key in props:
                bits.append(f"{key}={props[key]}")
        if props.get("articulations"):
            bits.append("art=" + ",".join(a.get("type") or a.get("name") for a in props["articulations"]))
        if rec.get("flag-stroke") and rec["kind"] == "note-event":
            bits.append(f"flag-stroke={rec['flag-stroke']}")
        return f"EV  {where}  " + " ".join(str(b) for b in bits)
    if rec["rec"] == "property":
        return f"PR  {where}  {rec['name']}={json.dumps(rec['value'], ensure_ascii=False)}"
    if rec["rec"] in ("score-start", "score-end"):
        return f"--- {rec['rec']} {rec['score']} " + json.dumps({k: v for k, v in rec.items() if k not in ('rec', 'score')})
    if rec["rec"] == "tree":
        return f"TR  score {rec['score']}: " + ", ".join(f"{k}={v}" for k, v in sorted(__import__('collections').Counter(i['kind'] for i in rec['items']).items()))
    if rec["rec"] == "context-start":
        return f"CS  {where}  {_ctx(rec['context']['n'], contexts)} in {rec['parent']['type']}#{rec['parent']['n']}"
    return f"CE  {where}  {_ctx(rec['context']['n'], contexts)}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("score", type=Path)
    parser.add_argument("--filter", default=None, help="only records of this rec type")
    parser.add_argument("--print-pages", action="store_true")
    parser.add_argument("--log", action="store_true", help="print LilyPond's log")
    parser.add_argument("--brief", action="store_true", help="one short line per record")
    args = parser.parse_args()
    records, elapsed, log = record(args.score, print_pages=args.print_pages)
    contexts = {r["context"]["n"]: r["context"] for r in records if r["rec"] == "context-start"}
    if args.log:
        sys.stderr.write(log)
    for rec in records:
        if args.filter and rec["rec"] != args.filter:
            continue
        print(brief(rec, contexts) if args.brief else json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
    print(f"# {len(records)} records in {elapsed:.2f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
