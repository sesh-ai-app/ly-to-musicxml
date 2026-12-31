# Event recorder trial (task F1)

Date: 2026-12-30. LilyPond 2.27.6, the official `lilypond-2.27.6-linux-x86_64.tar.gz` from the GitLab release, SHA-256 `78602d5f28c673bb2488e8731db14b38df4206ef48e9937f141c73edd074a52c` (computed from the download; the release page publishes no checksum). Linux x86-64, 8 cores.

## What was tried

`src/ly_to_musicxml/lily/record-events.ily` adds one Scheme engraver to every Score, staff-group, Staff, Voice, Lyrics, FiguredBass and similar context in the default `\layout`. It writes JSON lines:

- `score-start`, `score-end` around each score of each book and bookpart
- `tree`: an inventory of every note, rest, multi-measure rest, lyric syllable and bass figure in the score's music before translation, with its source location
- `context-start`, `context-end`: each context with its type, `\new … = "id"`, its own number and its parent
- `event`: each music event, recorded once in the deepest context that received it, with its moment (main and grace parts), bar number, position in the bar, context, staff, properties and source location
- `property`: a watched property (time signature, measure length, key, clef, instrument names, associated voice, repeat commands, melisma state, stem direction and others) when it changes in the context that sets it

The wrapper replaces LilyPond's book handler. For each score it writes the inventory and then runs only LilyPond's translation step (`ly:run-translator`) with the score's own layout, or the default layout when the score has none. Nothing is laid out or printed.

`scripts/record_events.py` is the throwaway runner used here, `scripts/inventory_check.py` compares the inventory with what was translated, and `scripts/make_big_score.py` writes the generated score used for the runtime figures. The snippets are in `tests/fixtures/recorder/`.

```sh
LY_TO_MUSICXML_LILYPOND_BIN=/path/to/lilypond-2.27.6/bin/lilypond \
  python scripts/record_events.py tests/fixtures/recorder/q3-lyricsto.ly --brief
```

## Later change (task F6, 2026-12-30)

Translation only (`ly:run-translator`) turned out to fail on some input in LilyPond 2.27.6: any dotted rest raises `Wrong type (expecting real number): #<undefined>`, with or without the recorder. The recorder now processes each score the normal way under `-dno-print-pages`, which records the same events. On the generated 400-bar score that takes about 27 s instead of 13 s.

## Answers

| # | Question | Answer |
|---|---|---|
| 1 | Translation runs without page output; runtime | **Yes.** No PDF, no line breaking. A generated 400-bar, four-voice keyboard score in sixteenths (25,600 notes): 13.1 s with the recorder; 4.7 s for translation alone; 14.6 s for LilyPond with `-dno-print-pages` (what the Converter runs today); 19.0 s for a normal PDF run. The recorder costs about 0.33 ms per note, so a 2,000-note fugue adds under a second. Every snippet takes about 0.2 s |
| 2 | Contexts a score defines itself | **Yes.** `\context { \Voice \name "Upper" \alias "Voice" }` inherits the recorder; its events come with type `Upper` and the id given in `\new Upper = "u"` |
| 3 | `\lyricsto` syllables and melismas | **Yes.** Each syllable arrives at the moment of the note LilyPond sets it under. Notes inside a slur melisma, the tied-to note, and notes inside `\melisma … \melismaEnd` get none. A `_` placeholder arrives as a syllable with text `" "`. Hyphens, extenders and `\stanza` arrive as their own events at the syllable's moment. Each Lyrics context names its voice through `associatedVoiceContext`. Two verses are two Lyrics contexts on the same voice. German text (`Grü`, `ße`) and the elision `Je~ich` arrive unchanged |
| 4 | Repeats, endings and the repeat count | **Yes.** `volta-repeat-start-event` carries `repeat-count`; each ending is an `alternative-event` with `volta-numbers`; `volta-repeat-end-event` carries `return-count`. `repeatCommands` gives `start-repeat` and `end-repeat` at the same moments. The pickup is a `partial-event`, and positions in the pickup bar are negative (`pos=-1/4`) |
| 5 | Grace notes; acciaccatura versus appoggiatura | **Yes.** Grace notes have a negative grace part on their moment (`1/4-1/16g`). `\acciaccatura` and `\slashedGrace` notes have the Flag stroke style `grace`; `\appoggiatura` and `\grace` notes don't. `\acciaccatura` and `\appoggiatura` also have a slur to the main note. With 2.27's grace fix (issue 34), a clef change on another staff at the same beat arrives at the grace moment, before the grace note |
| 6 | `\change Staff` | **Yes.** The voice keeps its context number, and the staff on each note changes from `up` to `down` and back exactly at the `\change Staff` |

Questions 1 to 3 were the condition for going on. All six pass, so design decision C1 stands.

## Other findings

- **Nothing in these snippets was lost.** The inventory check compares every source note, rest, syllable and figure with what was translated. It found everything except one syllable: in `q3-lyricsto.ly`, verse 2 has one more syllable (`den`) than the melody has notes, and **LilyPond drops it without a warning**. The inventory catches this, so the Converter can report it as Dropped_Music (Requirements 2.4 and 5.8). This is how the Converter can find notes and syllables that never make it into the music
- **Nested tuplets are exact.** A 32nd inside `\tuplet 5/4` inside `\tuplet 3/2` arrives with scale `8/15` and length `1/60`, the product of both ratios (Requirement 9.1). Each level also has its own `tuplet-span-event`
- **Figured bass is complete.** Figures arrive with `figure`, `alteration` (`<_+>` is an alteration with no number), `bracket-start` and `bracket-stop` for `[6]`, `diminished` for the slashed `5/`, and an empty event for `<_>`
- **`\partCombine` is captured.** All 8 notes arrive, in the shared, solo and per-part voices the part combiner chose. So part-combined music can be converted instead of being reported as unsupported (Requirement 2.7 can be narrowed)
- **`NullVoice` notes are recorded but never printed.** They exist only to place lyrics. The Converter must not write them as notes, and must not report them as dropped. `NullVoice` aliases `Staff`, so the recorder finds a context's staff by name instead of with `ly:context-find`
- **A score with only `\midi` is recorded too**, with the default layout
- **python-ly's Export_Helper is not needed.** Everything the Converter needs comes from the recorder, which is MIT. So `lily_xml.py` and the GPL `xml-export.ily` can be removed at F5, and the parts of Requirements 1.2, 1.3 and 15.2 about the Export_Helper no longer apply
- `timeSignatureFraction` is deprecated in 2.27 in favor of `timeSignature`; the recorder watches `timeSignature`

## Limits of this trial

- The snippets are hand-written and small. No Mutopia file was run, by the session rules. The pilot is where real files are tested
- Runtime was measured on a generated score in the sandbox, not on the Worker_Job instance
- Events reach a context and every context above it. The recorder keeps each event once, in the deepest context that received it. This relies on LilyPond's own dispatch, which the tests in F5 will cover

## Snippets and their records

Records are shown in the runner's `--brief` form: `t` is the moment in whole notes (with `g` for the grace part), `pos` the position in the bar, then the context and the staff.

#### `tests/fixtures/recorder/q2-custom-context.ly`

```lilypond
\version "2.27.6"
% A score that defines its own Voice-like and Staff-like contexts.
\layout {
  \context { \Voice \name "Upper" \alias "Voice" }
  \context { \Staff \accepts "Upper" }
}
\score {
  \new Staff <<
    \new Upper = "u" \relative c'' { c4 d e f }
    \new Voice = "l" \relative c' { c2 g }
  >>
  \layout { }
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": ["other"]}
TR  score 1: NoteEvent=6
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 Upper#4(u) staff=Staff#3  Upper#4(u) in Staff#3
CS  t=0      bar=1 pos=0 Voice#5(l) staff=Staff#3  Voice#5(l) in Staff#3
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Upper#4(u) staff=Staff#3  note-event c'' dur=1/4
EV  t=0      bar=1 pos=0 Voice#5(l) staff=Staff#3  note-event c' dur=1/2
EV  t=1/4    bar=1 pos=1/4 Upper#4(u) staff=Staff#3  note-event d'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Upper#4(u) staff=Staff#3  note-event e'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#5(l) staff=Staff#3  note-event g dur=1/2
EV  t=3/4    bar=1 pos=3/4 Upper#4(u) staff=Staff#3  note-event f'' dur=1/4
--- score-end 1 {}
```

Inventory check: score 1: 6 source items, 0 never translated []

#### `tests/fixtures/recorder/q3-lyricsto.ly`

```lilypond
\version "2.27.6"
% Melismas by slur, tie, \melisma and "_", a hyphenated word, an extender,
% two verses, a stanza number, an elision and non-ASCII text.
\score {
  <<
    \new Voice = "s" \relative c'' {
      \time 4/4
      c4( d) e e~ | e f \melisma g a \melismaEnd | b2 c
    }
    \new Lyrics \lyricsto "s" {
      \stanza "1." Grü -- ße __ dich _ Je~ich lieb
    }
    \new Lyrics \lyricsto "s" {
      \stanza "2." O Haupt voll Blut und Wun -- den
    }
  >>
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: LyricEvent=13, NoteEvent=10
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 Voice#4(s) staff=Staff#3  Voice#4(s) in Staff#3
CS  t=0      bar=1 pos=0 Lyrics#5 staff=-  Lyrics#5 in Score#1
CS  t=0      bar=1 pos=0 Lyrics#6 staff=-  Lyrics#6 in Score#1
PR  t=0      bar=1 pos=0 Lyrics#5 staff=-  associatedVoiceContext={"n": 4, "type": "Voice", "id": "s"}
PR  t=0      bar=1 pos=0 Lyrics#6 staff=-  associatedVoiceContext={"n": 4, "type": "Voice", "id": "s"}
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#4(s) staff=Staff#3  reference-time-signature-event
EV  t=0      bar=1 pos=0 Voice#4(s) staff=Staff#3  note-event c'' dur=1/4
EV  t=0      bar=1 pos=0 Voice#4(s) staff=Staff#3  slur-event span-direction=-1
EV  t=0      bar=1 pos=0 Lyrics#5 staff=-  stanza-event text=1.
EV  t=0      bar=1 pos=0 Lyrics#5 staff=-  lyric-event dur=1/2 text=Grü
EV  t=0      bar=1 pos=0 Lyrics#5 staff=-  hyphen-event
EV  t=0      bar=1 pos=0 Lyrics#6 staff=-  stanza-event text=2.
EV  t=0      bar=1 pos=0 Lyrics#6 staff=-  lyric-event dur=1/2 text=O
EV  t=1/4    bar=1 pos=1/4 Voice#4(s) staff=Staff#3  note-event d'' dur=1/4
EV  t=1/4    bar=1 pos=1/4 Voice#4(s) staff=Staff#3  slur-event span-direction=1
EV  t=1/2    bar=1 pos=1/2 Voice#4(s) staff=Staff#3  note-event e'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Lyrics#5 staff=-  lyric-event dur=1/2 text=ße
EV  t=1/2    bar=1 pos=1/2 Lyrics#5 staff=-  extender-event
EV  t=1/2    bar=1 pos=1/2 Lyrics#6 staff=-  lyric-event dur=1/2 text=Haupt
EV  t=3/4    bar=1 pos=3/4 Voice#4(s) staff=Staff#3  note-event e'' dur=1/4
EV  t=3/4    bar=1 pos=3/4 Voice#4(s) staff=Staff#3  tie-event
EV  t=3/4    bar=1 pos=3/4 Lyrics#5 staff=-  lyric-event dur=1/2 text=dich
EV  t=3/4    bar=1 pos=3/4 Lyrics#6 staff=-  lyric-event dur=1/2 text=voll
EV  t=1      bar=2 pos=0 Voice#4(s) staff=Staff#3  note-event e'' dur=1/4
EV  t=5/4    bar=2 pos=1/4 Voice#4(s) staff=Staff#3  note-event f'' dur=1/4
EV  t=5/4    bar=2 pos=1/4 Lyrics#5 staff=-  lyric-event dur=1/2 text= 
EV  t=5/4    bar=2 pos=1/4 Lyrics#6 staff=-  lyric-event dur=1/2 text=Blut
PR  t=3/2    bar=2 pos=1/2 Voice#4(s) staff=Staff#3  melismaBusy=true
EV  t=3/2    bar=2 pos=1/2 Voice#4(s) staff=Staff#3  note-event g'' dur=1/4
EV  t=7/4    bar=2 pos=3/4 Voice#4(s) staff=Staff#3  note-event a'' dur=1/4
EV  t=2      bar=3 pos=0 Voice#4(s) staff=Staff#3  note-event b'' dur=1/2
EV  t=2      bar=3 pos=0 Lyrics#5 staff=-  lyric-event dur=1/2 text=Je~ich
EV  t=2      bar=3 pos=0 Lyrics#6 staff=-  lyric-event dur=1/2 text=und
EV  t=5/2    bar=3 pos=1/2 Voice#4(s) staff=Staff#3  note-event c''' dur=1/2
EV  t=5/2    bar=3 pos=1/2 Lyrics#5 staff=-  lyric-event dur=1/2 text=lieb
EV  t=5/2    bar=3 pos=1/2 Lyrics#6 staff=-  lyric-event dur=1/2 text=Wun
EV  t=5/2    bar=3 pos=1/2 Lyrics#6 staff=-  hyphen-event
--- score-end 1 {}
```

Inventory check: score 1: 23 source items, 1 never translated [('LyricEvent', 14, 48)]

#### `tests/fixtures/recorder/q4-volta.ly`

```lilypond
\version "2.27.6"
% A pickup, a repeat with two endings, then a second repeat three times.
\score {
  \new Staff \relative c'' {
    \time 3/4 \partial 4
    \repeat volta 2 {
      g4 | c2 d4 |
      \alternative {
        \volta 1 { e2 d4 | }
        \volta 2 { f2. | }
      }
    }
    \repeat volta 3 { a2 b4 | c2. }
  }
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: NoteEvent=9
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=-1/4 Voice#4 staff=Staff#3  Voice#4 in Staff#3
PR  t=0      bar=1 pos=-1/4 Score#1 staff=-  timeSignature=[3, 4]
PR  t=0      bar=1 pos=-1/4 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=-1/4 Score#1 staff=-  clefPosition=-2
PR  t=0      bar=1 pos=-1/4 Score#1 staff=-  repeatCommands={"start-repeat": [2]}
EV  t=0      bar=1 pos=-1/4 Staff#3 staff=Staff#3  reference-time-signature-event
EV  t=0      bar=1 pos=-1/4 Score#1 staff=-  partial-event dur=1/4
EV  t=0      bar=1 pos=-1/4 Voice#4 staff=Staff#3  volta-repeat-start-event repeat-count=2
EV  t=0      bar=1 pos=-1/4 Voice#4 staff=Staff#3  note-event g' dur=1/4
EV  t=1/4    bar=1 pos=0 Voice#4 staff=Staff#3  note-event c'' dur=1/2
EV  t=3/4    bar=1 pos=1/2 Voice#4 staff=Staff#3  note-event d'' dur=1/4
EV  t=1      bar=2 pos=0 Voice#4 staff=Staff#3  alternative-event volta-numbers=[1]
EV  t=1      bar=2 pos=0 Voice#4 staff=Staff#3  volta-span-event span-direction=-1 repeat-count=2 volta-numbers=[1]
EV  t=1      bar=2 pos=0 Voice#4 staff=Staff#3  note-event e'' dur=1/2
EV  t=3/2    bar=2 pos=1/2 Voice#4 staff=Staff#3  note-event d'' dur=1/4
PR  t=7/4    bar=3 pos=0 Score#1 staff=-  repeatCommands={"end-repeat": [1]}
EV  t=7/4    bar=3 pos=0 Voice#4 staff=Staff#3  volta-span-event span-direction=1 repeat-count=2 volta-numbers=[1]
EV  t=7/4    bar=3 pos=0 Voice#4 staff=Staff#3  volta-repeat-end-event return-count=1
EV  t=7/4    bar=3 pos=0 Voice#4 staff=Staff#3  alternative-event volta-numbers=[2]
EV  t=7/4    bar=3 pos=0 Voice#4 staff=Staff#3  volta-span-event span-direction=-1 repeat-count=2 volta-numbers=[2]
EV  t=7/4    bar=3 pos=0 Voice#4 staff=Staff#3  note-event f'' dur=3/4
PR  t=5/2    bar=4 pos=0 Score#1 staff=-  repeatCommands={"start-repeat": [3]}
EV  t=5/2    bar=4 pos=0 Voice#4 staff=Staff#3  volta-span-event span-direction=1 repeat-count=2 volta-numbers=[2]
EV  t=5/2    bar=4 pos=0 Voice#4 staff=Staff#3  alternative-event
EV  t=5/2    bar=4 pos=0 Voice#4 staff=Staff#3  volta-repeat-start-event repeat-count=3
EV  t=5/2    bar=4 pos=0 Voice#4 staff=Staff#3  note-event a'' dur=1/2
EV  t=3      bar=4 pos=1/2 Voice#4 staff=Staff#3  note-event b'' dur=1/4
EV  t=13/4   bar=5 pos=0 Voice#4 staff=Staff#3  note-event c''' dur=3/4
PR  t=4      bar=6 pos=0 Score#1 staff=-  repeatCommands={"end-repeat": [2]}
EV  t=4      bar=6 pos=0 Voice#4 staff=Staff#3  volta-repeat-end-event repeat-count=3 return-count=2
--- score-end 1 {}
```

Inventory check: score 1: 9 source items, 0 never translated []

#### `tests/fixtures/recorder/q5-grace.ly`

```lilypond
\version "2.27.6"
% Grace kinds in one voice, while a second staff changes clef at the same moment.
\score {
  <<
    \new Staff \relative c'' {
      c4 \grace { d16 } c4 \acciaccatura e8 d4 \appoggiatura f8 e4 |
      \slashedGrace g8 f1
    }
    \new Staff \relative c {
      \clef bass c2 \clef tenor c'2 | c1
    }
  >>
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: NoteEvent=16
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 Voice#4 staff=Staff#3  Voice#4 in Staff#3
CS  t=0      bar=1 pos=0 Staff#5 staff=Staff#5  Staff#5 in Score#1
CS  t=0      bar=1 pos=0 Voice#6 staff=Staff#5  Voice#6 in Staff#5
PR  t=0      bar=1 pos=0 Staff#5 staff=Staff#5  clefGlyph="clefs.F"
PR  t=0      bar=1 pos=0 Staff#5 staff=Staff#5  clefPosition=2
PR  t=0      bar=1 pos=0 Staff#5 staff=Staff#5  clefTransposition=0
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#4 staff=Staff#3  note-event c'' dur=1/4
EV  t=0      bar=1 pos=0 Voice#6 staff=Staff#5  note-event c dur=1/2
EV  t=1/4-1/16g bar=1 pos=1/4 Voice#4 staff=Staff#3  note-event d'' dur=1/16
EV  t=1/4    bar=1 pos=1/4 Voice#4 staff=Staff#3  note-event c'' dur=1/4
PR  t=1/2-1/8g bar=1 pos=1/2 Staff#5 staff=Staff#5  clefGlyph="clefs.C"
EV  t=1/2-1/8g bar=1 pos=1/2 Voice#4 staff=Staff#3  slur-event span-direction=-1
EV  t=1/2-1/8g bar=1 pos=1/2 Voice#4 staff=Staff#3  note-event e'' dur=1/8 flag-stroke=grace
EV  t=1/2    bar=1 pos=1/2 Voice#4 staff=Staff#3  slur-event span-direction=1
EV  t=1/2    bar=1 pos=1/2 Voice#4 staff=Staff#3  note-event d'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#6 staff=Staff#5  note-event c' dur=1/2
EV  t=3/4-1/8g bar=1 pos=3/4 Voice#4 staff=Staff#3  slur-event span-direction=-1
EV  t=3/4-1/8g bar=1 pos=3/4 Voice#4 staff=Staff#3  note-event f'' dur=1/8
EV  t=3/4    bar=1 pos=3/4 Voice#4 staff=Staff#3  slur-event span-direction=1
EV  t=3/4    bar=1 pos=3/4 Voice#4 staff=Staff#3  note-event e'' dur=1/4
EV  t=1-1/8g bar=2 pos=0 Voice#4 staff=Staff#3  note-event g'' dur=1/8 flag-stroke=grace
EV  t=1      bar=2 pos=0 Voice#4 staff=Staff#3  note-event f'' dur=1
EV  t=1      bar=2 pos=0 Voice#6 staff=Staff#5  note-event c' dur=1
--- score-end 1 {}
```

Inventory check: score 1: 16 source items, 0 never translated []

#### `tests/fixtures/recorder/q6-change-staff.ly`

```lilypond
\version "2.27.6"
% A voice that moves to the lower staff and back.
\score {
  \new PianoStaff <<
    \new Staff = "up" \relative c'' {
      c8 b a g \change Staff = "down" f e d c |
      \change Staff = "up" c'1
    }
    \new Staff = "down" { \clef bass s1 | c1 }
  >>
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: NoteEvent=10
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 PianoStaff#3 staff=-  PianoStaff#3 in Score#1
CS  t=0      bar=1 pos=0 Staff#4(up) staff=Staff#4(up)  Staff#4(up) in PianoStaff#3
CS  t=0      bar=1 pos=0 Voice#5 staff=Staff#4(up)  Voice#5 in Staff#4
CS  t=0      bar=1 pos=0 Staff#6(down) staff=Staff#6(down)  Staff#6(down) in PianoStaff#3
CS  t=0      bar=1 pos=0 Voice#7 staff=Staff#6(down)  Voice#7 in Staff#6
PR  t=0      bar=1 pos=0 Staff#6(down) staff=Staff#6(down)  clefGlyph="clefs.F"
PR  t=0      bar=1 pos=0 Staff#6(down) staff=Staff#6(down)  clefPosition=2
PR  t=0      bar=1 pos=0 Staff#6(down) staff=Staff#6(down)  clefTransposition=0
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#5 staff=Staff#4(up)  note-event c'' dur=1/8
EV  t=0      bar=1 pos=0 Voice#7 staff=Staff#6(down)  skip-event dur=1
EV  t=1/8    bar=1 pos=1/8 Voice#5 staff=Staff#4(up)  note-event b' dur=1/8
EV  t=1/4    bar=1 pos=1/4 Voice#5 staff=Staff#4(up)  note-event a' dur=1/8
EV  t=3/8    bar=1 pos=3/8 Voice#5 staff=Staff#4(up)  note-event g' dur=1/8
EV  t=1/2    bar=1 pos=1/2 Voice#5 staff=Staff#6(down)  note-event f' dur=1/8
EV  t=5/8    bar=1 pos=5/8 Voice#5 staff=Staff#6(down)  note-event e' dur=1/8
EV  t=3/4    bar=1 pos=3/4 Voice#5 staff=Staff#6(down)  note-event d' dur=1/8
EV  t=7/8    bar=1 pos=7/8 Voice#5 staff=Staff#6(down)  note-event c' dur=1/8
EV  t=1      bar=2 pos=0 Voice#5 staff=Staff#4(up)  note-event c'' dur=1
EV  t=1      bar=2 pos=0 Voice#7 staff=Staff#6(down)  note-event c dur=1
--- score-end 1 {}
```

Inventory check: score 1: 10 source items, 0 never translated []

#### `tests/fixtures/recorder/x1-figures.ly`

```lilypond
\version "2.27.6"
% Continuo with figures: accidentals, a slashed figure, brackets, an empty
% group, extenders, and a figure change over a held bass note.
\score {
  <<
    \new Staff \relative c { \clef bass c2 d | e1 | f2 g }
    \new FiguredBass \figuremode {
      \bassFigureExtendersOn
      <6>4 <6 4+>4 <_+>2 | <6 5>2 <6 5>2 | <[6]>4 <_>4 <7 5/>2
    }
  >>
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: BassFigureEvent=12, NoteEvent=5
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 FiguredBass#4 staff=-  FiguredBass#4 in Score#1
CS  t=0      bar=1 pos=0 Voice#5 staff=Staff#3  Voice#5 in Staff#3
PR  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  clefGlyph="clefs.F"
PR  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  clefPosition=2
PR  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  clefTransposition=0
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#5 staff=Staff#3  note-event c dur=1/2
EV  t=0      bar=1 pos=0 FiguredBass#4 staff=-  bass-figure-event dur=1/4 figure=6
EV  t=1/4    bar=1 pos=1/4 FiguredBass#4 staff=-  bass-figure-event dur=1/4 figure=6
EV  t=1/4    bar=1 pos=1/4 FiguredBass#4 staff=-  bass-figure-event dur=1/4 figure=4 alteration=1/2
EV  t=1/2    bar=1 pos=1/2 Voice#5 staff=Staff#3  note-event d dur=1/2
EV  t=1/2    bar=1 pos=1/2 FiguredBass#4 staff=-  bass-figure-event dur=1/2 alteration=1/2
EV  t=1      bar=2 pos=0 Voice#5 staff=Staff#3  note-event e dur=1
EV  t=1      bar=2 pos=0 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=6
EV  t=1      bar=2 pos=0 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=5
EV  t=3/2    bar=2 pos=1/2 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=6
EV  t=3/2    bar=2 pos=1/2 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=5
EV  t=2      bar=3 pos=0 Voice#5 staff=Staff#3  note-event f dur=1/2
EV  t=2      bar=3 pos=0 FiguredBass#4 staff=-  bass-figure-event dur=1/4 figure=6
EV  t=9/4    bar=3 pos=1/4 FiguredBass#4 staff=-  bass-figure-event dur=1/4
EV  t=5/2    bar=3 pos=1/2 Voice#5 staff=Staff#3  note-event g dur=1/2
EV  t=5/2    bar=3 pos=1/2 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=7
EV  t=5/2    bar=3 pos=1/2 FiguredBass#4 staff=-  bass-figure-event dur=1/2 figure=5
--- score-end 1 {}
```

Inventory check: score 1: 17 source items, 0 never translated []

#### `tests/fixtures/recorder/x2-voices-tuplets.ly`

```lilypond
\version "2.27.6"
% Two voices by \\, a voice entering mid-bar, spacer rests, nested tuplets.
\score {
  \new Staff \relative c'' {
    << { c4 d e f | g1 } \\ { s2 c,4 d | e1 } >> |
    \tuplet 3/2 { c8 \tuplet 5/4 { d32 e f g a } b8 } c2. |
  }
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: NoteEvent=16
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 Voice#4(1) staff=Staff#3  Voice#4(1) in Staff#3
CS  t=0      bar=1 pos=0 Voice#5(2) staff=Staff#3  Voice#5(2) in Staff#3
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#4(1) staff=Staff#3  note-event c'' dur=1/4
EV  t=0      bar=1 pos=0 Voice#5(2) staff=Staff#3  skip-event dur=1/2
EV  t=1/4    bar=1 pos=1/4 Voice#4(1) staff=Staff#3  note-event d'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#4(1) staff=Staff#3  note-event e'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#5(2) staff=Staff#3  note-event c'' dur=1/4
EV  t=3/4    bar=1 pos=3/4 Voice#4(1) staff=Staff#3  note-event f'' dur=1/4
EV  t=3/4    bar=1 pos=3/4 Voice#5(2) staff=Staff#3  note-event d'' dur=1/4
EV  t=1      bar=2 pos=0 Voice#4(1) staff=Staff#3  note-event g'' dur=1
EV  t=1      bar=2 pos=0 Voice#5(2) staff=Staff#3  note-event e'' dur=1
CS  t=2      bar=3 pos=0 Voice#6 staff=Staff#3  Voice#6 in Staff#3
EV  t=2      bar=3 pos=0 Voice#6 staff=Staff#3  tuplet-span-event span-direction=-1 numerator=2 denominator=3
EV  t=2      bar=3 pos=0 Voice#6 staff=Staff#3  note-event c'' dur=1/12*2/3
EV  t=25/12  bar=3 pos=1/12 Voice#6 staff=Staff#3  tuplet-span-event span-direction=-1 numerator=4 denominator=5
EV  t=25/12  bar=3 pos=1/12 Voice#6 staff=Staff#3  note-event d'' dur=1/60*8/15
EV  t=21/10  bar=3 pos=1/10 Voice#6 staff=Staff#3  note-event e'' dur=1/60*8/15
EV  t=127/60 bar=3 pos=7/60 Voice#6 staff=Staff#3  note-event f'' dur=1/60*8/15
EV  t=32/15  bar=3 pos=2/15 Voice#6 staff=Staff#3  note-event g'' dur=1/60*8/15
EV  t=43/20  bar=3 pos=3/20 Voice#6 staff=Staff#3  note-event a'' dur=1/60*8/15
EV  t=13/6   bar=3 pos=1/6 Voice#6 staff=Staff#3  tuplet-span-event span-direction=1
EV  t=13/6   bar=3 pos=1/6 Voice#6 staff=Staff#3  note-event b'' dur=1/12*2/3
EV  t=9/4    bar=3 pos=1/4 Voice#6 staff=Staff#3  tuplet-span-event span-direction=1
EV  t=9/4    bar=3 pos=1/4 Voice#6 staff=Staff#3  note-event c''' dur=3/4
--- score-end 1 {}
```

Inventory check: score 1: 16 source items, 0 never translated []

#### `tests/fixtures/recorder/x3-partcombine-midi.ly`

```lilypond
\version "2.27.6"
% Part-combined voices, a NullVoice carrying lyrics, and a \midi-only score.
\score {
  \new Staff \partCombine \relative c'' { c4 d e f } \relative c'' { a4 b c c }
}
\score {
  <<
    \new NullVoice = "a" { c'4 c' c'2 }
    \new Staff { c'2 c'2 }
    \new Lyrics \lyricsto "a" { one two three }
  >>
}
\score {
  \new Staff { d'1 }
  \midi { }
}
```

Records (default property values, context ends and bar checks left out):

```
--- score-start 1 {"book": 1, "outputs": []}
TR  score 1: NoteEvent=8
CS  t=0      bar=1 pos=0 Score#1 staff=-  Score#1 in Global#2
CS  t=0      bar=1 pos=0 Staff#3 staff=Staff#3  Staff#3 in Score#1
CS  t=0      bar=1 pos=0 Voice#4(one) staff=Staff#3  Voice#4(one) in Staff#3
CS  t=0      bar=1 pos=0 Voice#5(two) staff=Staff#3  Voice#5(two) in Staff#3
CS  t=0      bar=1 pos=0 Voice#6(shared) staff=Staff#3  Voice#6(shared) in Staff#3
CS  t=0      bar=1 pos=0 Voice#7(solo) staff=Staff#3  Voice#7(solo) in Staff#3
CS  t=0      bar=1 pos=0 NullVoice#8(null) staff=Staff#3  NullVoice#8(null) in Staff#3
PR  t=0      bar=1 pos=0 Score#1 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#1 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#6(shared) staff=Staff#3  note-event c'' dur=1/4
EV  t=0      bar=1 pos=0 Voice#6(shared) staff=Staff#3  note-event a' dur=1/4
EV  t=0      bar=1 pos=0 Voice#4(one) staff=Staff#3  multi-measure-rest-event
EV  t=0      bar=1 pos=0 Voice#6(shared) staff=Staff#3  part-combine-event
EV  t=1/4    bar=1 pos=1/4 Voice#6(shared) staff=Staff#3  note-event d'' dur=1/4
EV  t=1/4    bar=1 pos=1/4 Voice#6(shared) staff=Staff#3  note-event b' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#6(shared) staff=Staff#3  note-event e'' dur=1/4
EV  t=1/2    bar=1 pos=1/2 Voice#6(shared) staff=Staff#3  note-event c'' dur=1/4
EV  t=3/4    bar=1 pos=3/4 Voice#6(shared) staff=Staff#3  note-event f'' dur=1/4
EV  t=3/4    bar=1 pos=3/4 Voice#6(shared) staff=Staff#3  note-event c'' dur=1/4
EV  t=1      bar=2 pos=0 Voice#6(shared) staff=Staff#3  multi-measure-rest-event
--- score-end 1 {}
--- score-start 2 {"book": 1, "outputs": []}
TR  score 2: LyricEvent=3, NoteEvent=5
CS  t=0      bar=1 pos=0 Score#9 staff=-  Score#9 in Global#10
CS  t=0      bar=1 pos=0 Staff#11 staff=Staff#11  Staff#11 in Score#9
CS  t=0      bar=1 pos=0 NullVoice#12(a) staff=Staff#11  NullVoice#12(a) in Staff#11
CS  t=0      bar=1 pos=0 Staff#13 staff=Staff#13  Staff#13 in Score#9
CS  t=0      bar=1 pos=0 Voice#14 staff=Staff#13  Voice#14 in Staff#13
CS  t=0      bar=1 pos=0 Lyrics#15 staff=-  Lyrics#15 in Score#9
PR  t=0      bar=1 pos=0 Lyrics#15 staff=-  associatedVoiceContext={"n": 12, "type": "NullVoice", "id": "a"}
PR  t=0      bar=1 pos=0 Score#9 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#9 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#9 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 NullVoice#12(a) staff=Staff#11  note-event c' dur=1/4
EV  t=0      bar=1 pos=0 Voice#14 staff=Staff#13  note-event c' dur=1/2
EV  t=0      bar=1 pos=0 Lyrics#15 staff=-  lyric-event dur=1/2 text=one
EV  t=1/4    bar=1 pos=1/4 NullVoice#12(a) staff=Staff#11  note-event c' dur=1/4
EV  t=1/4    bar=1 pos=1/4 Lyrics#15 staff=-  lyric-event dur=1/2 text=two
EV  t=1/2    bar=1 pos=1/2 NullVoice#12(a) staff=Staff#11  note-event c' dur=1/2
EV  t=1/2    bar=1 pos=1/2 Voice#14 staff=Staff#13  note-event c' dur=1/2
EV  t=1/2    bar=1 pos=1/2 Lyrics#15 staff=-  lyric-event dur=1/2 text=three
--- score-end 2 {}
--- score-start 3 {"book": 1, "outputs": ["other"]}
TR  score 3: NoteEvent=1
CS  t=0      bar=1 pos=0 Score#16 staff=-  Score#16 in Global#17
CS  t=0      bar=1 pos=0 Staff#18 staff=Staff#18  Staff#18 in Score#16
CS  t=0      bar=1 pos=0 Voice#19 staff=Staff#18  Voice#19 in Staff#18
PR  t=0      bar=1 pos=0 Score#16 staff=-  timeSignature=[4, 4]
PR  t=0      bar=1 pos=0 Score#16 staff=-  clefGlyph="clefs.G"
PR  t=0      bar=1 pos=0 Score#16 staff=-  clefPosition=-2
EV  t=0      bar=1 pos=0 Voice#19 staff=Staff#18  note-event d' dur=1
--- score-end 3 {}
```

Inventory check: score 1: 8 source items, 0 never translated []
score 2: 8 source items, 0 never translated []
score 3: 1 source items, 0 never translated []

