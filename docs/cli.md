# CLI reference

## Command

```powershell
ly-to-musicxml "input.ly" -o "output.musicxml"
```

Module form:

```powershell
python -m ly_to_musicxml "input.ly" -o "output.musicxml"
```

## Arguments

- `input.ly`: input LilyPond file
- `-o`, `--output`: optional output MusicXML path
- `--lilypond-bin`: optional explicit LilyPond executable path. Otherwise `LY_TO_MUSICXML_LILYPOND_BIN`, then `lilypond` on `PATH`
- `--expect-lilypond-version VERSION`: fail unless LilyPond reports exactly `VERSION` (for example `2.27.6`)
- `--lyrics-language TAG`: a BCP 47 tag (for example `de`, `la`) written as `xml:lang` on every lyric syllable. Without it, no language is written
- `--unfold-repeats`: write every repeat unfolded, as LilyPond's `\unfoldRepeats` does. The report marks each output `unfolded`
- `--convert-ly`: update copies of the input and its included files with `convert-ly` when their `\version` is older than the LilyPond that runs. The originals are not changed
- `--keep-converted DIR`: with `--convert-ly`, keep the updated copies in `DIR`, which must be empty or not exist
- `--assume-version VERSION`: with `--convert-ly`, convert a main file that has no `\version` as if written for `VERSION`
- `--report PATH`: write the Conversion_Report, a JSON file described by `docs/conversion-report.schema.json`. It is written whenever the conversion gets past argument parsing, including when LilyPond or the converter fails
- `--strict`: exit with status `3` if any notes, rests, lyric syllables or bass figures were not written (Dropped_Music). The MusicXML and the report are still written

## Exit statuses

| Status | Meaning |
|---|---|
| `0` | Converted. Under `--strict`, also nothing was dropped |
| `2` | Usage error (bad arguments) |
| `3` | Converted, but Dropped_Music was recorded and `--strict` was given |
| `4` | LilyPond failed: not found, wrong version, or it could not compile the input |
| `5` | Converter error: LilyPond ran, but the converter failed or produced no scores |

## Conversion_Report

The report lists the input and the `\version` it declares, the LilyPond and converter versions and commit, each output with its book and score number and its parts (with measures and the voices found and written per staff), every warning, and every Dropped_Music item.

Each warning and Dropped_Music item has a `kind` from a closed list (for example `unsupported-node`, `voice-dropped`, `outside-staff`, `partcombine`, `nested-tuplet`), and the part, measure and source location (file, line, column) where they are known. A Dropped_Music item also has `counts`: how many notes, rests, syllables and figures it held.

As a safety net, the converter compares the notes, rests, syllables and figures in each score's music with what it wrote and reported. Anything left over is reported as kind `other`.

The converter commit comes from `LY_TO_MUSICXML_COMMIT` when set, otherwise from `git rev-parse HEAD` in a checkout, otherwise `null`.

## Output behavior

If `--output` is omitted, the converter writes the first output next to the input file using the same stem and a `.musicxml` extension.

If the LilyPond input produces multiple non-empty scores, the converter writes:

- the first score to the requested output path
- additional scores to a sibling `stem.exports/` directory

Additional outputs use this pattern:

```text
stem.exports/book-NN-score-NN.musicxml
```

On rerun, the converter clears that `stem.exports/` directory and any legacy flat `stem.bookNN.scoreNN.musicxml` files for the same output stem before writing new output.

Warnings you may see during a valid run:

- empty scores are skipped with warnings
- multi-score inputs report each additional output path
- files containing embedded Scheme may warn that output reflects one runtime evaluation