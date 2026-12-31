# ly-to-musicxml limitations

Scope note: this audit covers the converter surface reviewed in this prompt, not the full LilyPond or MusicXML vendor submodules.

| File path | Audit status | Date last audited |
| --- | --- | --- |
| README.md | audited | 2026-05-02 |
| pyproject.toml | audited | 2026-12-30 |
| src/ly_to_musicxml/__init__.py | audited | 2026-04-30 |
| src/ly_to_musicxml/__main__.py | audited | 2026-05-02 |
| src/ly_to_musicxml/cli.py | audited | 2026-05-02 |
| src/ly_to_musicxml/converter.py | audited | 2026-05-02 |
| src/ly_to_musicxml/lilypond.py | audited | 2026-05-02 |
| src/ly_to_musicxml/events.py | audited | 2026-12-30 |
| src/ly_to_musicxml/timeline.py | audited | 2026-12-30 |
| src/ly_to_musicxml/lily/record-events.ily | audited | 2026-12-30 |
| src/ly_to_musicxml/model.py | audited | 2026-04-30 |
| src/ly_to_musicxml/report.py | audited | 2026-12-30 |
| src/ly_to_musicxml/convert_ly.py | audited | 2026-12-30 |
| src/ly_to_musicxml/musicxml_writer.py | audited | 2026-05-02 |
| python-ly/ly/xml/xml-export-init.ly | audited | 2026-04-30 |
| tests/fixtures/minimal.ly | audited | 2026-04-30 |
| tests/fixtures/ottava.ly | audited | 2026-05-02 |
| tests/test_converter.py | audited | 2026-05-02 |
| docs/index.md | audited | 2026-05-02 |
| docs/getting-started.md | audited | 2026-05-02 |
| docs/cli.md | audited | 2026-05-02 |
| docs/architecture.md | audited | 2026-05-02 |
| docs/troubleshooting.md | audited | 2026-05-02 |
| docs/publishing.md | audited | 2026-05-02 |
| docs/ly-to-musicxml-limitations.md | audited | 2026-05-02 |

## README.md

Documents the compiler-assisted approach, LilyPond binary selection, CLI usage, multi-score output behavior, interpreter guidance, and both local-source and TestPyPI validation flows.

## pyproject.toml

Provides package metadata (version 0.2.0) and the `ly-to-musicxml` console script entry point. The tests build the wheel and convert a score with it installed in a fresh virtual environment.

## src/ly_to_musicxml/__init__.py

Re-exports the main extraction, parsing, and conversion entry points.

## src/ly_to_musicxml/__main__.py

Lets the package run as `python -m ly_to_musicxml`.

## src/ly_to_musicxml/cli.py

Implements the command-line interface. It supports the required input and output flow plus explicit LilyPond binary selection.

## src/ly_to_musicxml/converter.py

Orchestrates extraction, parsing, score selection, cleanup, and output writing. Multi-score inputs preserve additional non-empty scores in a sibling `stem.exports/` directory instead of silently dropping them.

Known limits:

- Additional outputs are still identified generically as `book-NN-score-NN` because the Lily runtime metadata available here does not reliably expose human-friendly movement or layout names for every emitted score.

## src/ly_to_musicxml/lilypond.py

Runs LilyPond with the event recorder (`lily/record-events.ily`) and `-dno-print-pages`. LilyPond resolves includes, variables, `\relative` and Scheme, then processes each score; nothing is printed. A 400-bar, four-voice test score (25,600 notes) takes about 27 s, against about 17 s for LilyPond alone. It warns when Scheme syntax is present because the output reflects one runtime evaluation.

LilyPond is found from `--lilypond-bin`, `LY_TO_MUSICXML_LILYPOND_BIN` or `PATH`, with no machine-specific default, and its version is read from `lilypond --version`. The wrapper declares that version. Scores with no length are not translated.

## src/ly_to_musicxml/convert_ly.py

With `--convert-ly`, copies the input and every file it `\include`s (found next to the including file, then next to the main file) into a working directory with the same relative paths, and updates each copy whose `\version` is older than LilyPond with that installation's `convert-ly`. The originals are never changed. `--keep-converted DIR` keeps the copies.

- An included file with no `\version` is converted from the main file's version. A main file with no `\version` is converted only with `--assume-version VERSION`; otherwise it runs as it is and the report says why.
- The report lists, per file, the declared version, the version converted to, and every message `convert-ly` printed, including the rules it could not apply ("Not smart enough to convert ..."), which may need a manual fix.
- Issues name the original files, but their line numbers refer to the converted text.
- Includes of LilyPond's own files (`articulate.ly` and similar) are not copied or converted.

## src/ly_to_musicxml/lily/record-events.ily

The event recorder (MIT). It adds an engraver to every score, staff, voice, lyrics and figured-bass context and writes one JSON line per event, with its moment, bar, position in the bar, context and source location, plus the book and score headers and an inventory of the source's notes, rests, syllables and figures. Percent and tremolo repeats are unfolded before translation; the music is copied for that only when the score has such a repeat, because copying is slow. Each score is processed the normal way, not with translation only (`ly:run-translator`), which fails on some input in 2.27.6, for example dotted rests. Properties are read at the end of each time step.

## src/ly_to_musicxml/events.py and timeline.py

`events.py` reads the recorder's records. `timeline.py` builds parts, a measure grid and the written notes from them, and accounts for every note, rest, syllable and figure: each one is written, reported as Dropped_Music, or knowingly left out (`NullVoice` notes, which exist only to carry lyrics, and the silent rests the part combiner generates).

Pitch accidentals are converted from LilyPond's internal alteration units to MusicXML semitone alter values. Ottava is written as true pitches plus a semantic `<octave-shift>` direction. Notes that cross a barline are split and tied. Clefs come from LilyPond's clef properties (`clefGlyph`, `clefPosition`, `clefTransposition`), so every clef LilyPond knows is written by its sign, line and octave change (tested: treble, violin, french, `treble_8`, `treble^8`, `treble_15`, soprano, mezzosoprano, alto, tenor, baritone, varbaritone, bass, `bass_8`, subbass, percussion). A clef change is written right before the note it precedes, in a voice of its own staff; key modes come from the key's tonic and accidentals.

Known limits:

- Every voice on a staff is written. Voice contexts that never sound together share one MusicXML voice, numbered in the order the contexts were created, so the main line keeps voice 1 through a `<< { } \\ { } >>` passage. Voices are written one after another in each measure with `backup`, and every silent span, including spacer rests, is a `forward`, so each voice fills the measure. Stems follow `\voiceOne`–`\voiceFour` and `\stemUp`/`\stemDown`. Directions keep the voice that produced them, with an `offset` when they fall inside one of that voice's notes. A clef, key or time change that falls inside a note in every voice is written after that note, with a warning.
- Slur numbers are interleaved by voice (voice v of n uses v, v + n, ...), so voices never share a slur number.
- The staves of a `PianoStaff` or `GrandStaff` are one part, with `staves` and a `staff` number on every note, direction and clef, numbered top to bottom. Voices are numbered 1–4 on staff 1, 5–8 on staff 2 and so on (sequentially if a staff has more than four). A key or time every staff has at the same moment is written once; otherwise per staff. Any other staff is its own part.
- A `StaffGroup` or `ChoirStaff` is written as a `part-group` with a bracket, with its `instrumentName` as the group name.
- Part names and abbreviations come from `instrumentName` and `shortInstrumentName`, on the `PianoStaff` or else its first staff that has one.
- After `\change Staff` or `\autoChange`, a note is written on the staff it sounds on, in its own voice. A change to a staff of another part is warned (`staff-change` or `autochange`) and the note stays on its own staff.
- Every output is checked against the MusicXML schema in `musicxml/schema/` by the tests, not at run time.
- Lyrics are written on the note LilyPond sets each syllable under: the note that starts at the syllable's moment in the associated voice. `\lyricsto`, `\addlyrics` (which names a staff, so any voice on it with a note there is used), `\set associatedVoice` (effective one syllable later, as in LilyPond), a `NullVoice` aligner (the syllable goes on a written voice of the same staff), and a `Lyrics` context with its own durations (the nearest staff above it) are supported.
- `syllabic` comes from `--` hyphens; `__` writes `extend type="start"`, and `extend type="stop"` on the last note of the voice before the next syllable, where that is a later note. `_` placeholders are not written. Elisions (`~`) are written as two texts joined by `elision`.
- Lines are numbered per voice from 1, in the order their Lyrics contexts were created; `\stanza` is the lyric's `name`. `--lyrics-language` writes `xml:lang` on every `text` (MusicXML puts the language on the text, not on `lyric`). Text is written exactly as LilyPond resolved it.
- A syllable with no note starting under it is reported as Dropped_Music (`lyric-unaligned`).
- Ornaments: `\trill` trill-mark, `\prall` inverted-mordent, `\mordent` mordent, `\turn` turn, `\reverseturn` inverted-turn, `\slashturn` turn with a slash, `\haydnturn` haydn, `\prallprall` long inverted-mordent, `\prallmordent` long mordent, and the compound forms (`\upprall`, `\downprall`, `\upmordent`, `\downmordent`, `\pralldown`, `\prallup`, `\lineprall`) as long mordents with `approach` or `departure`. Articulations, bowings and other technical marks map to their MusicXML names (portato is `detached-legato`, `\marcato` is `strong-accent`, `\espressivo` is `soft-accent`); fermata variants map to fermata shapes. Anything else is warned and not written.
- `\startTrillSpan` and `\stopTrillSpan` write a trill-mark with `wavy-line` start and stop. A `\pitchedTrill` writes the trill pitch's sharp or flat as an `accidental-mark`; a natural trill pitch is not marked. Accidentals written as markup above an ornament (`^\markup { \sharp }`) are written as text, not as an `accidental-mark`.
- Grace notes are written before their main note with `grace` and no duration, so they don't count toward the measure: `\acciaccatura` and `\slashedGrace` with `slash="yes"`, `\acciaccatura` and `\appoggiatura` with their slur to the main note. `\afterGrace` notes are written between the held note and the next one, without `steal-time` attributes.
- Figured bass is written as `figured-bass` in the part of the staff it accompanies: the staff the FiguredBass context is inside, otherwise the adjacent staff above or below whose notes start with more of its figure groups (above on a tie). A group goes right before the bass note that starts with it; a group with no note starting under it (a figure change over a held note) is written in a pass of its own after the voices, positioned with `backup` and `forward`.
- Figures: numbers; accidentals as `prefix` (or `suffix` when `figuredBassAlterationDirection` is RIGHT), an accidental alone (`<_+>`) as a prefix; `\+` as suffix `plus`, `/` as `slash`, `\\` as `back-slash`; `<_>` as an empty `figure`. Brackets set `parentheses` on the whole group (with a warning when only some figures are bracketed); brackets around an accidental are not written (warning). Only the first of several marks after one number is written (warning).
- With `\bassFigureExtendersOn`, a figure equal to one in the directly preceding group continues it, as LilyPond's Figured_bass_engraver decides (equal number, accidental, marks and text; `\!` stops it; a rest in the figures ends every line): the first figure gets `extend type="start"`, later ones `continue`, and the continuing figure is written with no number and `extend type="stop"`.
- A figure group longer than the rest of its measure is written with its duration cut at the barline. Rests in `\figuremode` are not written. Figures on grace notes are reported as Dropped_Music.
- Volta repeats are written as notation: a forward repeat where the repeat starts (not at the very start of the piece, as LilyPond prints it), a backward repeat with `times` where it ends, and each `\alternative` as an `ending` with its numbers and the label LilyPond prints ("1.", "1. 2." with thin spaces, "1.–3." for three or more in a row). An ending followed by a backward repeat is closed (`stop`); the last one is open (`discontinue`). Repeats and endings set by hand with `\set Score.repeatCommands` are read the same way. A repeat that starts or ends inside a measure is a `middle` barline at that moment; measure numbers don't change. The signs are written in every part.
- `--unfold-repeats` writes all repeats unfolded, as `\unfoldRepeats` does (for comparing with MIDI). Repeats set by hand with `repeatCommands` can't be unfolded; they stay as signs, with a warning. The tests check that playing the written repeats gives the same notes as `--unfold-repeats`.
- `\repeat segno` is written once, without segno, coda or D.S. signs (warning). Percent and tremolo repeats are written unfolded (warning).
- Each tuplet level gets `tuplet` start and stop notations. Nested tuplets get the product of their ratios as `time-modification`, and an inner level writes its own ratio in `tuplet-actual` and `tuplet-normal`. Tuplet numbers are interleaved by voice like slur numbers. Brackets and numbers are left to the reader's defaults.
- When LilyPond itself drops source music (for example lyric syllables beyond the end of their melody), it is reported as Dropped_Music (`not-translated`), found by comparing the inventory with what was translated.
- Measures are numbered 1, 2, 3 in order, with a pickup as an implicit measure 1.

## src/ly_to_musicxml/report.py

Builds the Conversion_Report (`--report`), described by `docs/conversion-report.schema.json`: input, declared `\version`, LilyPond and converter versions and commit, outputs with parts and voice counts, warnings, and Dropped_Music with counts and source locations. The schema is checked by the tests, not at run time, so the package keeps no runtime dependencies.

Known limits:

- Voice counts are per staff of each part: `found` and `written` are the number of MusicXML voices on that staff.

## src/ly_to_musicxml/model.py

Holds the converter's score, measure, note, direction, and attribute dataclasses.

## src/ly_to_musicxml/musicxml_writer.py

Serializes the intermediate representation to MusicXML 4.0. The writer currently focuses on playback-relevant content and common notation signals used by the provided scores.

Known limits:

- Tuplet timing is preserved through `time-modification`, but explicit MusicXML tuplet bracket notation is not emitted yet.
- The writer emits additional directions in each part rather than deduplicating globally shared directions across a score.

## python-ly/ly/xml/xml-export-init.ly

Patched for LilyPond 2.26 compatibility. The converter does not use python-ly at run time.

## tests/fixtures/minimal.ly

A focused single-score regression fixture used to validate the basic end-to-end pipeline quickly.

## tests/fixtures/ottava.ly

Focused regression fixture that protects the current ottava mapping behavior: true note pitches plus semantic MusicXML octave-shift directions.

## tests/test_converter.py

Focused regression tests covering output cleanup, minimal conversion, and ottava emission behavior.

## docs/index.md

Entry point for the documentation set.

## docs/getting-started.md

Documents source installs, PyPI and TestPyPI installs, and the preferred interpreter setup.

## docs/cli.md

Documents the console and module entry points plus multi-score output layout.

## docs/architecture.md

Documents the wrapper-based compiler-assisted pipeline and the current module split.

## docs/troubleshooting.md

Documents LilyPond path issues, stale-output confusion, and VS Code interpreter-selection problems.

## docs/publishing.md

Documents manual builds, TestPyPI uploads, trusted publishing, and post-publish smoke tests.