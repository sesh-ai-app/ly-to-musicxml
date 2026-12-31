"""Requirement 1: the Converter runs from an installed package."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

import pytest

from ly_to_musicxml import cli
from ly_to_musicxml.lilypond import (
    LILYPOND_BIN_ENV,
    XML_EXPORT_ENV,
    LilyPondError,
    LilyPondVersionError,
    _build_wrapper_source,
    check_lilypond_version,
    lilypond_version,
    resolve_lilypond_binary,
    resolve_xml_export,
)

ROOT = Path(__file__).resolve().parents[1]
EXPORT_HELPER = ROOT / "python-ly" / "ly" / "xml" / "xml-export.ily"


def fake_lilypond(directory: Path, version: str = "2.27.6", name: str = "lilypond") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(f'#!/bin/sh\necho "GNU LilyPond {version} (running Guile 3.0)"\n', encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


# -- finding LilyPond (1.4) ---------------------------------------------------


def test_explicit_path_wins_over_environment_and_path(tmp_path, monkeypatch):
    explicit = fake_lilypond(tmp_path / "explicit")
    from_env = fake_lilypond(tmp_path / "env")
    on_path = fake_lilypond(tmp_path / "path")
    monkeypatch.setenv(LILYPOND_BIN_ENV, str(from_env))
    monkeypatch.setenv("PATH", str(on_path.parent))
    assert resolve_lilypond_binary(explicit) == explicit.resolve()


def test_environment_wins_over_path(tmp_path, monkeypatch):
    from_env = fake_lilypond(tmp_path / "env")
    on_path = fake_lilypond(tmp_path / "path")
    monkeypatch.setenv(LILYPOND_BIN_ENV, str(from_env))
    monkeypatch.setenv("PATH", str(on_path.parent))
    assert resolve_lilypond_binary() == from_env.resolve()


def test_path_is_the_last_resort(tmp_path, monkeypatch):
    on_path = fake_lilypond(tmp_path / "path")
    monkeypatch.delenv(LILYPOND_BIN_ENV, raising=False)
    monkeypatch.setenv("PATH", str(on_path.parent))
    assert resolve_lilypond_binary() == on_path.resolve()


def test_no_machine_specific_default(tmp_path, monkeypatch):
    monkeypatch.delenv(LILYPOND_BIN_ENV, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(LilyPondError) as error:
        resolve_lilypond_binary()
    assert "PATH" in str(error.value)
    assert "C:\\" not in str(error.value)
    source = (ROOT / "src" / "ly_to_musicxml" / "lilypond.py").read_text(encoding="utf-8")
    assert "C:\\Users" not in source


def test_missing_configured_paths_are_listed(tmp_path, monkeypatch):
    monkeypatch.setenv(LILYPOND_BIN_ENV, str(tmp_path / "nope"))
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(LilyPondError) as error:
        resolve_lilypond_binary(tmp_path / "also-nope")
    message = str(error.value)
    assert "--lilypond-bin" in message and LILYPOND_BIN_ENV in message and "PATH" in message


# -- version (1.5, 1.6) -------------------------------------------------------


def test_version_is_read_from_lilypond(tmp_path):
    assert lilypond_version(fake_lilypond(tmp_path, "2.27.6")) == "2.27.6"


def test_unexpected_version_fails():
    check_lilypond_version("2.27.6", None)
    check_lilypond_version("2.27.6", "2.27.6")
    with pytest.raises(LilyPondVersionError):
        check_lilypond_version("2.26.0", "2.27.6")


def test_wrapper_declares_the_running_version(tmp_path):
    source = _build_wrapper_source(tmp_path / "a.ly", tmp_path / "o.xml", tmp_path / "x.ily", "2.27.6")
    assert '\\version "2.27.6"' in source
    assert "2.26.0" not in source


def test_cli_fails_on_unexpected_version(tmp_path, capsys):
    fake = fake_lilypond(tmp_path / "bin", "2.26.0")
    score = tmp_path / "a.ly"
    score.write_text('\\version "2.26.0"\n{ c4 }\n', encoding="utf-8")
    status = cli.main([str(score), "--lilypond-bin", str(fake), "--expect-lilypond-version", "2.27.6"])
    assert status != 0
    assert "2.27.6 was expected" in capsys.readouterr().err


# -- python-ly's export helper (1.2) -------------------------------------------


def test_xml_export_explicit_then_environment(tmp_path, monkeypatch):
    explicit = tmp_path / "explicit.ily"
    from_env = tmp_path / "env.ily"
    explicit.write_text("% x", encoding="utf-8")
    from_env.write_text("% y", encoding="utf-8")
    monkeypatch.setenv(XML_EXPORT_ENV, str(from_env))
    assert resolve_xml_export(explicit) == explicit.resolve()
    assert resolve_xml_export() == from_env.resolve()


def test_xml_export_falls_back_to_the_checkout(monkeypatch):
    monkeypatch.delenv(XML_EXPORT_ENV, raising=False)
    assert resolve_xml_export() == EXPORT_HELPER.resolve()


# -- the wheel (1.1, 1.3) -----------------------------------------------------

GPL_MARKERS = ("python-ly", "xml-export", "lilypond/", "COPYING")


@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--quiet", "--no-deps", "--wheel-dir", str(out), str(ROOT)],
        check=True,
    )
    return next(out.glob("ly_to_musicxml-*.whl"))


def test_wheel_ships_the_recorder_and_no_gpl_files(wheel):
    names = zipfile.ZipFile(wheel).namelist()
    assert "ly_to_musicxml/lily/record-events.ily" in names
    assert not [n for n in names if any(marker in n for marker in GPL_MARKERS)]


def test_installed_wheel_converts_a_score_outside_the_checkout(wheel, lilypond, fixtures, tmp_path):
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True).create(env_dir)
    python = env_dir / ("Scripts" if os.name == "nt" else "bin") / "python"
    subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--no-deps", str(wheel)], check=True)

    work = tmp_path / "elsewhere"
    work.mkdir()
    score = work / "minimal.ly"
    shutil.copy(fixtures / "minimal.ly", score)
    env = {**os.environ, LILYPOND_BIN_ENV: str(lilypond), XML_EXPORT_ENV: str(EXPORT_HELPER)}
    env.pop("PYTHONPATH", None)
    done = subprocess.run(
        [str(python), "-m", "ly_to_musicxml", str(score), "-o", str(work / "out.musicxml")],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert (work / "out.musicxml").read_text(encoding="utf-8").count("<note") > 0
    located = subprocess.run(
        [str(python), "-c", "import ly_to_musicxml, pathlib; print(pathlib.Path(ly_to_musicxml.__file__).parent)"],
        env=env, cwd=work, capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert str(ROOT) not in located
