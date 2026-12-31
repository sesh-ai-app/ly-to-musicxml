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
- `--xml-export`: optional path to python-ly's `xml-export.ily`. Otherwise `LY_TO_MUSICXML_XML_EXPORT`, then the copy in a checkout of this repository
- `--expect-lilypond-version VERSION`: fail unless LilyPond reports exactly `VERSION` (for example `2.27.6`)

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