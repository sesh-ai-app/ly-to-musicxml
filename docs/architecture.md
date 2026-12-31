# Architecture

## Pipeline

The converter is compiler-assisted rather than text-only.

1. Resolve the LilyPond executable and read its version.
2. Generate a temporary wrapper file that includes the event recorder (`src/ly_to_musicxml/lily/record-events.ily`), installs the recorder's book handler, and includes the score.
3. Run LilyPond with `-dno-print-pages`. For each score it resolves the music and processes it; the recorder writes one JSON line per event, with its moment, bar, position in the bar, context and source location.
4. Build the score model from the records (`timeline.py`): parts, the measure grid, every voice with `backup` and `forward`, directions, and an account of every note, rest, syllable and figure.
5. Serialize the model to MusicXML 4.0, and optionally write the Conversion_Report.

## Main modules

- `src/ly_to_musicxml/lilypond.py`: LilyPond invocation and recording
- `src/ly_to_musicxml/lily/record-events.ily`: the event recorder, run inside LilyPond
- `src/ly_to_musicxml/events.py`: typed access to the records
- `src/ly_to_musicxml/timeline.py`: records to the score model
- `src/ly_to_musicxml/model.py`: dataclasses for score, measure, note, and direction state
- `src/ly_to_musicxml/musicxml_writer.py`: MusicXML serialization
- `src/ly_to_musicxml/report.py`: the Conversion_Report
- `src/ly_to_musicxml/converter.py`: end-to-end orchestration and output naming
- `src/ly_to_musicxml/cli.py`: command-line interface

## Why record events

LilyPond decides when each event happens only while it translates the music: which note a lyric syllable is sung on, which staff a voice is on after `\change Staff`, how part-combined voices split, how long a note inside nested tuplets lasts. Reading the music before translation would mean re-implementing those rules. The recorder gets LilyPond's own answers. See `docs/event-recorder-trial.md`.

## Behavioral notes

- Ottava is written as semantic MusicXML: note pitches stay at true pitch and `<octave-shift>` carries the printed shift.
- Additional non-empty scores are preserved in `stem.exports/` rather than being dropped.
