"""Update sources written for older LilyPond versions with ``convert-ly``
(lilypond-conversion Requirement 12).

The input and every file it ``\\include``s from the same piece are copied into a
working directory, keeping their relative paths. Each copy whose ``\\version`` is
older than the LilyPond that runs is updated with that LilyPond's ``convert-ly``.
The original files are never changed.

An included file with no ``\\version`` of its own is taken to be written for the
main file's version, since it belongs to the same piece. A main file with no
``\\version`` is converted only when ``assume_version`` is given.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

_VERSION = re.compile(r'\\version\s+"([^"]+)"')
_INCLUDE = re.compile(r'\\include\s+"([^"]+)"')
_BLOCK_COMMENT = re.compile(r"%\{.*?%\}", re.S)
_LINE_COMMENT = re.compile(r"%[^\n]*")
_VERSION_LIST = re.compile(r"^[\d., ]+$")
MAX_FILES = 200


class ConvertLyError(RuntimeError):
    pass


@dataclass(slots=True)
class FileConversion:
    path: Path  # the original file
    declared: str | None
    converted_to: str | None = None
    ran: bool = False
    reason: str | None = None
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "path": str(self.path),
            "declared": self.declared,
            "convertedTo": self.converted_to,
            "ran": self.ran,
            "reason": self.reason,
            "warnings": self.warnings,
        }


@dataclass(slots=True)
class Conversion:
    work_dir: Path
    main: Path  # the working copy of the main file
    files: list[FileConversion]
    originals: dict[Path, Path]  # working copy -> original

    @property
    def ran(self) -> bool:
        return any(f.ran for f in self.files)


def _code(text: str) -> str:
    return _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))


def declared_version(text: str) -> str | None:
    match = _VERSION.search(_code(text))
    return match.group(1) if match else None


def version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def find_convert_ly(lilypond: Path) -> Path:
    """``convert-ly`` from the same LilyPond installation, else from ``PATH``."""

    sibling = lilypond.parent / "convert-ly"
    if sibling.exists():
        return sibling
    found = shutil.which("convert-ly")
    if found:
        return Path(found)
    raise ConvertLyError(f"convert-ly was not found next to {lilypond} or on PATH")


def included_files(main: Path) -> list[Path]:
    """The main file and every file it includes, directly or not, that exists on
    disk. Includes are looked up next to the including file, then next to the
    main file. LilyPond's own include files (for example ``articulate.ly``) are not
    found there and are left alone."""

    seen: list[Path] = []
    queue = [main.resolve()]
    while queue and len(seen) < MAX_FILES:
        path = queue.pop(0)
        if path in seen:
            continue
        seen.append(path)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for name in _INCLUDE.findall(_code(text)):
            for base in (path.parent, main.parent):
                candidate = (base / name).resolve()
                if candidate.is_file():
                    queue.append(candidate)
                    break
    return seen


def _warnings(stderr: str) -> list[str]:
    messages: list[str] = []
    for line in stderr.splitlines():
        text = line.strip()
        if (
            not text
            or text.startswith("convert-ly (GNU LilyPond)")
            or text.startswith("convert-ly: Processing")
            or text.startswith("Applying conversion")
            or _VERSION_LIST.match(text)
        ):
            continue
        starts = text.startswith("Not smart enough") or re.search(r"\b(warning|error)\b", text, re.I)
        if starts or not messages:
            messages.append(text)
        else:
            messages[-1] += " " + text
    return messages


def prepare(
    main: Path,
    lilypond: Path,
    lilypond_version: str,
    work_dir: Path,
    *,
    assume_version: str | None = None,
) -> Conversion:
    """Copy the piece into ``work_dir`` and update the copies that need it."""

    files = included_files(main)
    root = Path(os.path.commonpath([str(p.parent) for p in files]))
    work_dir.mkdir(parents=True, exist_ok=True)
    copies: dict[Path, Path] = {}
    for path in files:
        target = work_dir / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        copies[path] = target

    convert_ly = find_convert_ly(lilypond)
    target_version = version_tuple(lilypond_version)
    main_text = main.read_text(encoding="utf-8", errors="replace")
    main_declared = declared_version(main_text)
    results: list[FileConversion] = []
    for path in files:
        copy = copies[path]
        declared = declared_version(path.read_text(encoding="utf-8", errors="replace"))
        result = FileConversion(path=path, declared=declared)
        results.append(result)
        source_version = declared
        if source_version is None:
            if path == files[0]:
                if assume_version is None:
                    result.reason = "no \\version; pass --assume-version to convert it"
                    continue
                source_version = assume_version
            else:
                source_version = main_declared or assume_version
                if source_version is None:
                    result.reason = "no \\version, and none in the main file"
                    continue
        if version_tuple(source_version) >= target_version:
            result.reason = "already current"
            continue
        command = [str(convert_ly), "--from", source_version, "--to", lilypond_version, str(copy)]
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        result.warnings = _warnings(done.stderr)
        if done.returncode != 0:
            result.reason = f"convert-ly failed with exit code {done.returncode}"
            continue
        copy.write_text(done.stdout, encoding="utf-8")
        result.ran = True
        result.converted_to = declared_version(done.stdout) or lilypond_version
    return Conversion(
        work_dir=work_dir,
        main=copies[files[0]],
        files=results,
        originals={copy: original for original, copy in copies.items()},
    )
