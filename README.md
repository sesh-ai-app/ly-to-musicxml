# ly-to-musicxml

Compiler-assisted conversion from LilyPond `.ly` files to MusicXML 4.0.

This is the sesh-ai-app fork of [xvb8/ly-to-musicxml](https://github.com/xvb8/ly-to-musicxml). Version 0.2.0 reads LilyPond's own timing of the music, writes every voice, keyboard staves, lyrics, figured bass, repeats, ornaments and grace notes, reports anything it can't write, and can update old sources with `convert-ly`. See `CHANGELOG.md`. Version 0.2.0 is not on PyPI; the `ly-to-musicxml` package there is upstream's 0.1.1.

Unlike similar software, this program can parse dynamic LilyPond. It runs LilyPond itself in a no-print extraction mode, lets LilyPond resolve `\include` files and embedded Scheme, records every event as LilyPond times the music, then writes MusicXML from those records. This makes this program more reliable than other implementations for converting when the input is not entirely static.

An example conversion of Shostakovitch's 8th String Quartet is in this repository.

## Quick start

Install this fork from a commit:

```sh
pip install "ly-to-musicxml @ https://github.com/sesh-ai-app/ly-to-musicxml/archive/<commit>.tar.gz"
```

Run a conversion:

```powershell
ly-to-musicxml "input.ly" -o "output.musicxml"
```

If LilyPond is not on `PATH`, pass it explicitly:

```powershell
ly-to-musicxml "input.ly" -o "output.musicxml" --lilypond-bin "C:\path\to\lilypond.exe"
```

Installing with `pip` only installs the Python package and CLI. LilyPond remains an external runtime dependency.

## Requirements

- Python 3.10 or newer
- A working LilyPond installation available through `--lilypond-bin`, `LY_TO_MUSICXML_LILYPOND_BIN`, or `lilypond` on `PATH`. The tests run against LilyPond 2.27.6

The converter executes LilyPond during every run, so a missing or incompatible LilyPond install is the most common setup problem.

For packaging, testing, and documentation tasks, use a standard CPython install or a normal virtual environment. Avoid using LilyPond's bundled Python as your main project interpreter because it does not include normal packaging tooling such as `pip`, `build`, or `twine`.

## Installation

Install from source in editable mode:

```powershell
pip install -e .
```

Run directly from the repository without installation:

```powershell
$env:PYTHONPATH = (Resolve-Path .\src)
python -m ly_to_musicxml "input.ly" -o "output.musicxml"
```

## Usage

Console entry point:

```powershell
ly-to-musicxml "input.ly" -o "output.musicxml"
```

Module entry point:

```powershell
python -m ly_to_musicxml "input.ly" -o "output.musicxml"
```

If `-o` is omitted, the converter writes the first output file next to the input using the same stem and a `.musicxml` extension.

Useful options (all in `docs/cli.md`):

```sh
ly-to-musicxml piece.ly -o piece.musicxml \
  --convert-ly \                     # update copies of old sources first
  --report piece.report.json \       # everything written, warned about, or not written
  --strict \                         # exit 3 if any note, rest, syllable or figure was not written
  --lyrics-language de \             # xml:lang on every syllable
  --expect-lilypond-version 2.27.6
ly-to-musicxml piece.ly -o piece-unfolded.musicxml --unfold-repeats   # repeats played through, for comparing with MIDI
```

## Approach

This converter does not statically parse LilyPond source and it does not use PDF or optical music recognition.
It runs LilyPond itself in a no-print extraction mode, lets LilyPond resolve `\include` files and embedded Scheme, records every note, rest and other event with its exact time, voice and staff as LilyPond translates the music, then writes MusicXML from those records. The converter never re-implements LilyPond's timing.

That is the main difference between this project and most other LilyPond-to-MusicXML attempts. Many alternatives either:

- parse LilyPond text directly and try to reconstruct musical meaning from source syntax
- convert from rendered notation or PDF output after LilyPond has already laid the music out
- depend on partial format bridges that lose information once LilyPond-specific runtime behavior appears
- Use odd formatting or merge parts

This project instead uses LilyPond itself as the front end. That means `\include` resolution, variable expansion, repeats, many context properties, and embedded Scheme are handled by the real LilyPond runtime before conversion begins. The converter still has documented limits, but it is working from the compiler-resolved score structure rather than from treating it as static.

Normal conversion does not generate PDF output.

## LilyPond Binary Selection

The converter looks for LilyPond in this order:

1. `--lilypond-bin`
2. `LY_TO_MUSICXML_LILYPOND_BIN`
3. `lilypond` on `PATH`

There is no built-in default path. `--expect-lilypond-version 2.27.6` makes the run fail unless LilyPond reports exactly that version. The extraction wrapper declares the version of the LilyPond that runs it.

## Multi-Score Inputs

If the input produces multiple non-empty scores or books, the converter preserves them by writing multiple MusicXML files.

- The first non-empty score is written to the requested output path.
- Additional non-empty scores are written into a sibling directory named `stem.exports/` using the pattern `book-NN-score-NN.musicxml`.
- Empty scores are skipped with warnings.

If you rerun the converter for the same output path, it clears the previous `stem.exports/` directory and any legacy `stem.bookNN.scoreNN.musicxml` files before writing fresh outputs.

Example output layout for a multi-score input:

```text
Shostakovich-String-Quartet-8.musicxml
Shostakovich-String-Quartet-8.exports/
	book-01-score-02.musicxml
	book-02-score-01.musicxml
	...
```

## What Is Currently Mapped

The current translator maps these runtime LilyPond constructs to MusicXML:

- Parts and staves
- Notes, rests, chords, tuplets, and unfolded repeats
- Key signatures, time signatures, pickups, and barlines
- Ties, slurs, dynamics, text directions, tempo marks, and wedges
- Breath marks, ottava shifts, fermatas, and common articulation/bowing marks

See [docs/ly-to-musicxml-limitations.md](docs/ly-to-musicxml-limitations.md) for the current boundary conditions and known gaps.

## Scheme Handling

If the source file contains embedded Scheme syntax, the converter emits a warning that the output reflects one compiler evaluation.
This is intentional: the converter uses the actual LilyPond runtime result instead of guessing what the Scheme might do.

## Troubleshooting

If the CLI reports that it cannot find LilyPond:

```powershell
$env:LY_TO_MUSICXML_LILYPOND_BIN = "C:\path\to\lilypond.exe"
ly-to-musicxml "input.ly" -o "output.musicxml"
```

If a conversion writes multiple files unexpectedly, check for a sibling `stem.exports/` directory next to the main output file. That directory contains additional non-empty scores extracted from the same LilyPond input.

If the output looks wrong in another notation program, first confirm you are opening the newly generated `.musicxml` file rather than an older export from a previous run.

If VS Code auto-selects LilyPond's bundled Python for this workspace, switch to a standard CPython interpreter or a normal venv before doing package builds, `pip install`, or `twine upload`. The bundled interpreter can run LilyPond internals but is not a good development environment for this project.

## Validation

Run the focused regression test with:

```powershell
python -m unittest tests.test_converter
```

Manual local-source smoke test:

```powershell
$env:PYTHONPATH = (Resolve-Path .\src)
python -m ly_to_musicxml --help
python -m ly_to_musicxml "Shostakovich-String-Quartet-8.ly" -o "local-manual-smoke.musicxml" --lilypond-bin "C:\Users\kkris\Documents\lilypond-2.26.0-mingw-x86_64\lilypond-2.26.0\bin\lilypond.exe"
```

Real PyPI smoke test:

```powershell
py -3.13 -m venv .pypi-venv
.\.pypi-venv\Scripts\python.exe -m pip install --upgrade pip
.\.pypi-venv\Scripts\python.exe -m pip install ly-to-musicxml
.\.pypi-venv\Scripts\ly-to-musicxml.exe "Shostakovich-String-Quartet-8.ly" -o "pypi-smoke.musicxml" --lilypond-bin "C:\Users\kkris\Documents\lilypond-2.26.0-mingw-x86_64\lilypond-2.26.0\bin\lilypond.exe"
```

TestPyPI smoke test:

```powershell
py -3.13 -m venv .testpypi-venv
.\.testpypi-venv\Scripts\python.exe -m pip install --upgrade pip
.\.testpypi-venv\Scripts\python.exe -m pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple ly-to-musicxml
.\.testpypi-venv\Scripts\ly-to-musicxml.exe "Shostakovich-String-Quartet-8.ly" -o "testpypi-smoke.musicxml" --lilypond-bin "C:\Users\kkris\Documents\lilypond-2.26.0-mingw-x86_64\lilypond-2.26.0\bin\lilypond.exe"
```
## Licensing

The `ly_to_musicxml` package and its wheel are MIT (`LICENSE`). The wheel contains only `src/ly_to_musicxml`, including the MIT event recorder `lily/record-events.ily`.

This repository also contains third-party files that are **not** MIT and are not in the wheel:

| Path | What | License |
|---|---|---|
| `lilypond/` | A copy of the LilyPond 2.27.1 source tree, for reference | GPL-3.0-or-later (`lilypond/COPYING`) |
| `python-ly/` | python-ly, kept for reference; not used at run time | GPL (`python-ly/README.rst`, `python-ly/LICENSES/`) |
| `musicxml/` | MusicXML schema and samples | See the files in `musicxml/` |
| `Shostakovich-String-Quartet-8*`, `movement-*.ly` | Example score | See `License for Shostakovitch String Quartet 8 LilyPond Files` |

LilyPond only ever runs as a separate process; the converter never imports it.
