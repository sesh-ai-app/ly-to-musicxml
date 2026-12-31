# Changelog

## 0.2.0 (sesh-ai-app fork)

The converter now records LilyPond's own events while LilyPond processes each score, instead of reading the music tree before LilyPond has timed it. See `docs/architecture.md` and `docs/event-recorder-trial.md`. Tested against LilyPond 2.27.6.

- **No silent loss.** `--report` writes a JSON Conversion_Report (`docs/conversion-report.schema.json`) with every warning and every note, rest, syllable or figure not written, with its place in the source. `--strict` exits 3 when anything was not written. Music LilyPond itself drops (for example lyric syllables beyond their melody) is reported too.
- **Voices:** every voice on a staff, with `backup`, `forward` and stems.
- **Staves:** `PianoStaff` and `GrandStaff` as one part with several staves; `StaffGroup` and `ChoirStaff` as bracketed part groups; part names; `\change Staff` and `\autoChange`.
- **Lyrics:** syllables on the notes LilyPond sets them under, `syllabic`, extenders, verses, stanza numbers, elisions, `--lyrics-language`.
- **Figured bass**, with accidentals, slashes, brackets and continuation lines.
- **Repeats** as repeat signs and endings (also set by hand with `repeatCommands`), including inside measures; `--unfold-repeats`.
- **Clefs** from LilyPond's clef properties, all clefs; **nested tuplets** with notations per level; **ornaments**, trill lines and **grace notes**.
- **Report:** each output says whether its score has a `\midi` block (`midi`), so MIDI files can be paired with outputs.
- **Old sources:** `--convert-ly`, `--keep-converted`, `--assume-version`.
- **Packaging:** runs from an installed wheel; LilyPond from `--lilypond-bin`, `LY_TO_MUSICXML_LILYPOND_BIN` or `PATH`, with no machine-specific default; `--expect-lilypond-version`. python-ly's GPL export helper is no longer used.
- **Fixes:** the header listed `encoding` before `creator`, so files with a composer were invalid MusicXML; voices that changed context after `<< >>` were only right by accident; the sign of `clef-octave-change` for `treble_8`.
- **Tests** run in GitHub Actions with LilyPond 2.27.6, and every output is checked against the MusicXML schema.

## 0.1.1

Upstream release by xvb8.
