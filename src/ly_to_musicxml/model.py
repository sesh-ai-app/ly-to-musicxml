from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction


@dataclass(slots=True)
class Pitch:
    step: str
    octave: int
    alter: Fraction = Fraction(0)


@dataclass(slots=True)
class MetronomeMark:
    beat_unit: str
    beat_unit_dots: int
    per_minute: str
    sound_tempo: float | None = None


@dataclass(slots=True)
class OctaveShift:
    shift_type: str
    size: int


@dataclass(slots=True)
class MeasureItem:
    pass


@dataclass(slots=True)
class AttributesItem(MeasureItem):
    divisions: int | None = None
    key_fifths: int | None = None
    key_mode: str | None = None
    beats: int | None = None
    beat_type: int | None = None
    clef_sign: str | None = None
    clef_line: int | None = None
    clef_octave_change: int | None = None
    staves: int | None = None
    # The staff a clef, key or time belongs to, in a part with several staves.
    # None means all staves.
    staff: int | None = None


@dataclass(slots=True)
class DirectionItem(MeasureItem):
    words: str | None = None
    dynamics: list[str] = field(default_factory=list)
    wedge: str | None = None
    metronome: MetronomeMark | None = None
    octave_shift: OctaveShift | None = None
    placement: str | None = None
    voice: int | None = None
    offset: Fraction | None = None
    staff: int | None = None


@dataclass(slots=True)
class Lyric:
    """One syllable on a note. ``parts`` holds the syllable's pieces with their
    syllabic values; more than one piece means an elision (``Je~ich``)."""

    number: int
    parts: list[tuple[str, str | None]]
    extend: str | None = None  # "start" or None; stops are written as their own lyric
    name: str | None = None
    language: str | None = None
    extend_only: bool = False


@dataclass(slots=True)
class Note:
    pitch: Pitch | None
    is_rest: bool
    duration: Fraction
    type_name: str | None
    dots: int
    voice: int = 1
    tie_start: bool = False
    tie_stop: bool = False
    slur_starts: list[int] = field(default_factory=list)
    slur_stops: list[int] = field(default_factory=list)
    articulations: list[str] = field(default_factory=list)
    technicals: list[str] = field(default_factory=list)
    fermata: bool = False
    breath_mark: bool = False
    tuplet_actual: int | None = None
    tuplet_normal: int | None = None
    measure_rest: bool = False
    stem: str | None = None
    staff: int | None = None
    lyrics: list[Lyric] = field(default_factory=list)
    # (number, actual, normal) of each tuplet starting / numbers of those stopping here
    tuplet_starts: list[tuple[int, int, int]] = field(default_factory=list)
    tuplet_stops: list[int] = field(default_factory=list)
    # MusicXML ornament element names with their attributes, in order
    ornaments: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    accidental_marks: list[str] = field(default_factory=list)
    fermata_shape: str = "normal"
    grace: bool = False
    grace_slash: bool = False


@dataclass(slots=True)
class NoteGroupItem(MeasureItem):
    notes: list[Note]
    duration: Fraction


@dataclass(slots=True)
class ForwardItem(MeasureItem):
    """Time in a voice where nothing is written (MusicXML ``forward``). A
    forward with no voice moves the position for figured bass only."""

    duration: Fraction
    voice: int | None = 1


@dataclass(slots=True)
class Figure:
    """One figure of a figured-bass group, top to bottom. ``number`` is None for
    an accidental alone (``<_+>``), an empty group (``<_>``) or a continuation."""

    number: int | None = None
    prefix: str | None = None
    suffix: str | None = None
    extend: str | None = None  # start, continue or stop


@dataclass(slots=True)
class FiguredBassItem(MeasureItem):
    """A figured-bass group at the current position; it does not advance time."""

    figures: list[Figure]
    duration: Fraction
    parentheses: bool = False


@dataclass(slots=True)
class BackupItem(MeasureItem):
    """Move back in time before the next voice of a measure (MusicXML ``backup``)."""

    duration: Fraction


@dataclass(slots=True)
class BarlineItem(MeasureItem):
    """A barline: at the left or right of a measure, or in the middle at the
    current position. ``repeat`` is "forward" or "backward"; ``ending_type`` is
    "start", "stop" or "discontinue"."""

    style: str | None = None
    location: str = "right"
    repeat: str | None = None
    times: int | None = None
    ending_number: str | None = None
    ending_type: str | None = None
    ending_text: str | None = None

    def merge(self, other: "BarlineItem") -> None:
        for name in ("style", "repeat", "times", "ending_number", "ending_type", "ending_text"):
            if getattr(other, name) is not None:
                setattr(self, name, getattr(other, name))


@dataclass(slots=True)
class Measure:
    number: int
    implicit: bool = False
    items: list[MeasureItem] = field(default_factory=list)
    right_barline: str | None = None
    left: BarlineItem | None = None
    right: BarlineItem | None = None


@dataclass(slots=True)
class Issue:
    """A warning, or Dropped_Music when ``counts`` has any non-zero value."""

    kind: str
    message: str
    part: str | None = None
    measure: int | None = None
    origin: dict[str, object] | None = None
    node: str | None = None
    counts: dict[str, int] | None = None
    item_index: int | None = None

    @property
    def dropped(self) -> bool:
        return bool(self.counts) and any(self.counts.values())


@dataclass(slots=True)
class VoiceCount:
    staff: int
    found: int
    written: int


@dataclass(slots=True)
class Part:
    identifier: str
    name: str
    measures: list[Measure]
    voices: list[VoiceCount] = field(default_factory=list)
    abbreviation: str | None = None
    staves: int = 1


@dataclass(slots=True)
class PartGroup:
    """Parts ``first``..``last`` (indexes into ``Score.parts``) shown with a bracket."""

    first: int
    last: int
    symbol: str
    name: str | None = None
    abbreviation: str | None = None


@dataclass(slots=True)
class Score:
    identifier: str
    header: dict[str, str]
    parts: list[Part]
    warnings: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    part_groups: list[PartGroup] = field(default_factory=list)
    # Whether the score has a \midi block, so LilyPond writes a MIDI file for it.
    midi: bool = False

    @property
    def is_empty(self) -> bool:
        return not any(
            isinstance(item, NoteGroupItem)
            for part in self.parts
            for measure in part.measures
            for item in measure.items
        )


@dataclass(slots=True)
class Book:
    index: int
    header: dict[str, str]
    scores: list[Score]


@dataclass(slots=True)
class ParsedDocument:
    books: list[Book]
    warnings: list[str] = field(default_factory=list)