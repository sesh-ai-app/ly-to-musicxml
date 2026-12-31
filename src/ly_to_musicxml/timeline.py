"""Build the converter's score model from the event recorder's records.

LilyPond has already timed every event: each record carries its moment, its bar
and position in the bar, and the context it happened in. This module groups the
records into parts, a measure grid and one written voice per staff, and accounts
for every note, rest, lyric syllable and bass figure: each one is written,
reported as Dropped_Music, or knowingly not printed (``NullVoice`` notes).

Every voice on a staff is written (lilypond-conversion task F6). Voice contexts
that never sound at the same time share one MusicXML voice, numbered in the order
the contexts were created, so the main line keeps voice 1 through a
``<< { } \\ { } >>`` passage. Each measure writes its voices one after another,
with ``backup`` between them, and each voice is padded with ``forward`` so its
durations add up to the measure. Lyrics (task F8) are attached to the note LilyPond sets each syllable under: the
note in the associated voice that starts at the syllable's moment. Figured bass (task F9)
is written in the part of the staff it accompanies. Grace notes (task F13) are
written before their main note, without a duration.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from math import gcd
from typing import Any, Iterable

from .events import BookRecords, Context, Record, ScoreRecords, fraction
from .model import (
    AttributesItem,
    BackupItem,
    BarlineItem,
    Book,
    DirectionItem,
    Figure,
    FiguredBassItem,
    ForwardItem,
    Issue,
    Lyric,
    Measure,
    MeasureItem,
    MetronomeMark,
    Note,
    NoteGroupItem,
    OctaveShift,
    ParsedDocument,
    Part,
    PartGroup,
    Pitch,
    Score,
    VoiceCount,
)

NOTE_STEPS = "CDEFGAB"
NOTE_TYPE_NAMES = {
    -3: "maxima", -2: "long", -1: "breve", 0: "whole", 1: "half", 2: "quarter", 3: "eighth",
    4: "16th", 5: "32nd", 6: "64th", 7: "128th", 8: "256th", 9: "512th", 10: "1024th",
}
STANDARD_DYNAMICS = {
    "p", "pp", "ppp", "pppp", "ppppp", "pppppp", "f", "ff", "fff", "ffff", "fffff", "ffffff",
    "mp", "mf", "sf", "sfp", "sfpp", "fp", "rf", "rfz", "sfz", "sffz", "fz",
}
BARLINE_STYLES = {"|.": "light-heavy", "||": "light-light", ".|": "heavy-light", "|": "regular", ".": "heavy", "!": "dashed", ";": "dotted", "": "none"}
# LilyPond script names -> MusicXML (lilypond-conversion Requirement 10.1).
ARTICULATIONS = {
    "accent": "accent", "staccato": "staccato", "tenuto": "tenuto", "portato": "detached-legato",
    "staccatissimo": "staccatissimo", "marcato": "strong-accent", "espressivo": "soft-accent",
}
TECHNICALS = {
    "upbow": "up-bow", "downbow": "down-bow", "flageolet": "harmonic", "open": "open-string",
    "stopped": "stopped", "thumb": "thumb-position", "snappizzicato": "snap-pizzicato",
    "lheel": "heel", "rheel": "heel", "ltoe": "toe", "rtoe": "toe",
}
FERMATAS = {
    "fermata": "normal", "shortfermata": "angled", "longfermata": "square",
    "verylongfermata": "double-square", "veryshortfermata": "double-angled",
    "henzeshortfermata": "half-curve", "henzelongfermata": "curlew",
}
ORNAMENTS: dict[str, tuple[str, dict[str, str]]] = {
    "trill": ("trill-mark", {}),
    "prall": ("inverted-mordent", {}),
    "mordent": ("mordent", {}),
    "turn": ("turn", {}),
    "reverseturn": ("inverted-turn", {}),
    "slashturn": ("turn", {"slash": "yes"}),
    "haydnturn": ("haydn", {}),
    "prallprall": ("inverted-mordent", {"long": "yes"}),
    "prallmordent": ("mordent", {"long": "yes"}),
    "upprall": ("inverted-mordent", {"long": "yes", "approach": "below"}),
    "downprall": ("inverted-mordent", {"long": "yes", "approach": "above"}),
    "upmordent": ("mordent", {"long": "yes", "approach": "below"}),
    "downmordent": ("mordent", {"long": "yes", "approach": "above"}),
    "pralldown": ("inverted-mordent", {"long": "yes", "departure": "below"}),
    "prallup": ("inverted-mordent", {"long": "yes", "departure": "above"}),
    "lineprall": ("inverted-mordent", {"long": "yes", "approach": "above"}),
}
ACCIDENTAL_NAMES = {Fraction(1, 2): "sharp", Fraction(-1, 2): "flat", Fraction(1): "double-sharp", Fraction(-1): "flat-flat"}

STAFF_TYPES = {"Staff", "RhythmicStaff", "TabStaff", "DrumStaff"}
SINGLE_PART_GROUPS = {"PianoStaff", "GrandStaff"}
# Groups of parts and the MusicXML group-symbol each is drawn with.
PART_GROUPS = {"StaffGroup": "bracket", "ChoirStaff": "bracket"}
CONTENT_KINDS = {
    "note-event": "notes",
    "rest-event": "rests",
    "multi-measure-rest-event": "rests",
    "lyric-event": "syllables",
    "bass-figure-event": "figures",
}
SOUNDING = {"note-event", "rest-event", "multi-measure-rest-event"}
# Events that carry nothing the MusicXML needs, or that are read elsewhere.
QUIET_EVENTS = {
    "bar-check-event", "beam-event", "beam-forbid-event", "beam-break-event", "skip-event",
    "line-break-event", "page-break-event", "page-turn-event", "spacing-section-event",
    "label-event", "apply-output-event", "layout-instruction-event", "reference-time-signature-event",
    "time-signature-event", "partial-event", "measure-length-change-event", "part-combine-event",
    "alternative-event", "volta-span-event", "volta-repeat-start-event", "volta-repeat-end-event",
    "extender-event", "hyphen-event", "stanza-event", "completize-extender-event", "key-change-event",
    "bar-event", "breathing-event", "tie-event", "slur-event", "articulation-event", "tempo-change-event",
    "absolute-dynamic-event", "crescendo-event", "decrescendo-event", "text-script-event", "ottava-event",
    "note-grouping-event", "tuplet-span-event", "trill-span-event", "segno-mark-event", "coda-mark-event", "dal-segno-event",
    "fine-event", "section-event",
}
ZERO = Fraction(0)


def build_document(books: Iterable[BookRecords], lyrics_language: str | None = None, unfolded: bool = False) -> ParsedDocument:
    parsed: list[Book] = []
    warnings: list[str] = []
    for book in books:
        scores = []
        for records in book.scores:
            score = ScoreBuilder(records, book.header, lyrics_language, unfolded).build()
            warnings.extend(score.warnings)
            scores.append(score)
        parsed.append(Book(index=book.number, header=_text_header(book.header), scores=scores))
    return ParsedDocument(books=parsed, warnings=warnings)


def _text_header(header: dict[str, Any]) -> dict[str, str]:
    return {str(k): str(v) for k, v in header.items() if isinstance(v, (str, int, float)) and str(v).strip()}


# -- measure grid ----------------------------------------------------------------


@dataclass(slots=True)
class Grid:
    starts: list[Fraction]
    end: Fraction
    pickup: bool

    def index(self, moment: Fraction) -> int:
        return max(0, bisect_right(self.starts, moment) - 1)

    def bounds(self, index: int) -> tuple[Fraction, Fraction]:
        start = self.starts[index]
        end = self.starts[index + 1] if index + 1 < len(self.starts) else max(self.end, start)
        return start, end

    def number(self, moment: Fraction) -> int:
        return self.index(moment) + 1


def _measure_lengths(records: ScoreRecords) -> list[tuple[Fraction, Fraction]]:
    lengths = sorted(
        (r.moment.main, fraction(r.props.get("value")))
        for r in records.properties
        if r.kind == "measureLength" and r.props.get("value") not in (None, [])
    )
    return lengths or [(ZERO, Fraction(1))]


def build_grid(records: ScoreRecords, end: Fraction) -> Grid:
    lengths = _measure_lengths(records)

    def length_at(moment: Fraction) -> Fraction:
        value = lengths[0][1]
        for at, length in lengths:
            if at <= moment:
                value = length
        return value if value > 0 else Fraction(1)

    known = {ZERO}
    pickup = False
    for record in [*records.events, *records.properties]:
        if record.pos.main < 0 and record.moment.main == 0:
            pickup = True
        start = record.moment.main - record.pos.main
        if start >= 0:
            known.add(start)
    known = sorted(known)
    starts: list[Fraction] = []
    for i, start in enumerate(known):
        starts.append(start)
        limit = known[i + 1] if i + 1 < len(known) else end
        t = start + length_at(start)
        while t < limit:
            starts.append(t)
            t += length_at(t)
    return Grid(starts=sorted(set(starts)), end=end, pickup=pickup)


# -- durations ---------------------------------------------------------------------


def _shape(length: Fraction) -> tuple[int, int] | None:
    """(log, dots) of a plain note of ``length`` whole notes, or None."""

    for log in range(-3, 11):
        base = Fraction(1, 2**log) if log >= 0 else Fraction(2 ** -log)
        value = base
        for dots in range(0, 4):
            if value == length:
                return log, dots
            value += base / 2 ** (dots + 1)
    return None


def _power(log: int) -> Fraction:
    return Fraction(1, 2**log) if log >= 0 else Fraction(2 ** -log)


def split_shapes(length: Fraction) -> list[tuple[Fraction, int, int]]:
    """Plain note values (length, log, dots) that add up to ``length``, longest first."""

    pieces: list[tuple[Fraction, int, int]] = []
    remaining = length
    while remaining > 0:
        shape = _shape(remaining)
        if shape is not None:
            pieces.append((remaining, *shape))
            break
        log = -3
        while log < 10 and _power(log) > remaining:
            log += 1
        if _power(log) > remaining:
            pieces.append((remaining, 10, 0))
            break
        pieces.append((_power(log), log, 0))
        remaining -= _power(log)
    return pieces


# -- helpers -----------------------------------------------------------------------


def _pitch(props: dict[str, Any]) -> Pitch | None:
    pitch = props.get("pitch")
    if not isinstance(pitch, dict):
        return None
    return Pitch(
        step=NOTE_STEPS[int(pitch["step"]) % 7],
        octave=int(pitch["octave"]) + 4,
        alter=fraction(pitch.get("alter")) * 2,
    )


def _key_fifths(pitch_alist: Any) -> int | None:
    if not isinstance(pitch_alist, list):
        return None
    alters = [fraction(pair[1]) for pair in pitch_alist if isinstance(pair, list) and len(pair) == 2]
    sharps = sum(1 for a in alters if a > 0)
    flats = sum(1 for a in alters if a < 0)
    if sharps and flats:
        return None
    return sharps if sharps else -flats


TONIC_FIFTHS = {0: 0, 1: 2, 2: 4, 3: -1, 4: 1, 5: 3, 6: 5}
MODES = {0: "major", 1: "mixolydian", 2: "dorian", 3: "minor", 4: "phrygian", 5: "locrian", -1: "lydian"}


def _key_mode(tonic: Any, fifths: int | None) -> str | None:
    if fifths is None or not isinstance(tonic, dict):
        return None
    major = TONIC_FIFTHS[int(tonic["step"]) % 7] + int(fraction(tonic.get("alter")) * 2) * 7
    return MODES.get(major - fifths)


def _clef(glyph: Any, position: Any, transposition: Any) -> tuple[str, int | None, int | None] | None:
    sign = {"clefs.G": "G", "clefs.F": "F", "clefs.C": "C", "clefs.percussion": "percussion", "clefs.tab": "TAB",
            "clefs.varC": "C", "clefs.tenorG": "G"}.get(glyph if isinstance(glyph, str) else "")
    if sign is None:
        return None
    line = None
    if sign in ("G", "F", "C"):
        line = 3 + int(position) // 2 if isinstance(position, int) else {"G": 2, "F": 4, "C": 3}[sign]
    octave = int(transposition) // 7 if isinstance(transposition, int) and transposition else None
    return sign, line, octave


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _counts(records: Iterable[Record]) -> dict[str, int]:
    counts = {"notes": 0, "rests": 0, "syllables": 0, "figures": 0}
    for record in records:
        key = CONTENT_KINDS.get(record.kind)
        if key:
            counts[key] += 1
    return counts


def _lcm(a: int, b: int) -> int:
    return a * b // gcd(a, b)


# -- one score ---------------------------------------------------------------------


@dataclass(slots=True)
class Placed:
    """An item placed at a moment; ``order`` sorts attributes, directions, notes."""

    moment: Fraction
    order: int
    seq: int
    item: MeasureItem
    voice: int | None = None
    # For figured bass: the voices of the staff it belongs to.
    candidates: tuple[int, ...] = ()


@dataclass(slots=True)
class PartBuild:
    """One MusicXML part: a staff, or the staves of a PianoStaff or GrandStaff."""

    part_id: str
    context: Context
    staves: list["StaffBuild"] = field(default_factory=list)
    name: str | None = None
    abbreviation: str | None = None
    voice_numbers: list[int] = field(default_factory=list)
    active_slurs: dict[int, set[int]] = field(default_factory=lambda: defaultdict(set))

    def new_slur(self, voice: int) -> int:
        """A slur number no other open slur in the part uses. The k-th of n
        voices takes k, k + n, k + 2n, ..., so slurs in different voices never
        share a number, and the numbers stay small (MusicXML allows 1 to 16)."""

        step = max(1, len(self.voice_numbers))
        number = self.voice_numbers.index(voice) + 1 if voice in self.voice_numbers else voice
        while number in self.active_slurs[voice]:
            number += step
        self.active_slurs[voice].add(number)
        return number

    @property
    def multi(self) -> bool:
        return len(self.staves) > 1


@dataclass(slots=True)
class StaffBuild:
    number: int
    context: Context
    part: PartBuild
    index: int = 1
    placed: list[Placed] = field(default_factory=list)
    barlines: dict[Fraction, str] = field(default_factory=dict)
    voices_found: int = 0
    voices_written: int = 0
    layer_of: dict[int, int] = field(default_factory=dict)
    voice_base: int = 0

    @property
    def part_id(self) -> str:
        return self.part.part_id

    @property
    def staff_number(self) -> int | None:
        """The ``staff`` written on notes, directions and clefs; None in a one-staff part."""

        return self.index if self.part.multi else None

    def voice_of(self, context: int) -> int | None:
        layer = self.layer_of.get(context)
        return None if layer is None else self.voice_base + layer + 1


class ScoreBuilder:
    def __init__(self, records: ScoreRecords, book_header: dict[str, Any], lyrics_language: str | None = None, unfolded: bool = False) -> None:
        self.r = records
        self.unfolded = unfolded
        self.lyrics_language = lyrics_language
        # (voice context, moment) -> the first written Note sounding there, and
        # the notes of each voice context in time order, for lyrics.
        self.note_at: dict[tuple[int, Fraction], Note] = {}
        self.voice_notes: dict[int, list[tuple[Fraction, Note]]] = defaultdict(list)
        # A note split at barlines: the original note -> its later tied pieces.
        self.continuations: dict[int, list[Note]] = defaultdict(list)
        self.middle_barlines: dict[str, dict[int, list[Placed]]] = {}
        self.repeat_marks: list[tuple[Fraction, BarlineItem]] = []
        self.header = {**_text_header(book_header), **_text_header(records.header)}
        self.issues: list[Issue] = []
        self.warnings: list[str] = []
        self.status: dict[int, str] = {}
        self.seq = 0
        self.warned: set[tuple] = set()
        self.markers = {item.kind for item in records.inventory}
        content_end = max((e.moment.main + e.duration for e in records.events if e.kind in SOUNDING), default=ZERO)
        self.grid = build_grid(records, max(records.end, content_end))
        self.by_ctx: dict[int, list[Record]] = defaultdict(list)
        for event in records.events:
            if event.kind in ("rest-event", "multi-measure-rest-event") and event.duration == 0 and not event.origin:
                # Generated by LilyPond (for example the part combiner silencing a
                # voice), not written in the source: nothing to write or report.
                self.status[event.index] = "ignored"
                continue
            self.by_ctx[event.ctx].append(event)

    # -- reporting --

    def issue(self, kind: str, message: str, records: list[Record] | None = None, part: str | None = None, dropped: bool = False) -> None:
        first = records[0] if records else None
        counts = _counts(records) if dropped and records else None
        self.warnings.append(message)
        self.issues.append(
            Issue(
                kind=kind,
                message=message,
                part=part,
                measure=self.grid.number(first.moment.main) if first else None,
                origin=first.origin if first else None,
                node=first.kind if first else None,
                counts=counts,
            )
        )
        if dropped and records:
            for record in records:
                if record.kind in CONTENT_KINDS:
                    self.status[record.index] = "dropped"

    def warn_once(self, key: tuple, kind: str, message: str, records: list[Record] | None = None, part: str | None = None) -> None:
        if key not in self.warned:
            self.warned.add(key)
            self.issue(kind, message, records, part)

    def place(self, staff: StaffBuild, moment: Fraction, order: int, item: MeasureItem, voice: int | None = None) -> None:
        if isinstance(item, DirectionItem):
            item.staff = staff.staff_number
        self.seq += 1
        staff.placed.append(Placed(moment, order, self.seq, item, voice))

    # -- structure --

    def staff_of(self, ctx_number: int) -> int | None:
        ctx = self.r.contexts.get(ctx_number)
        while ctx is not None:
            if ctx.type in STAFF_TYPES:
                return ctx.number
            ctx = self.r.contexts.get(ctx.parent) if ctx.parent is not None else None
        return None

    def ancestors(self, ctx_number: int) -> list[Context]:
        out = []
        ctx = self.r.contexts.get(ctx_number)
        while ctx is not None and ctx.parent is not None:
            ctx = self.r.contexts.get(ctx.parent)
            if ctx is not None:
                out.append(ctx)
        return out

    def build(self) -> Score:
        contexts = self.r.contexts
        staves = [c for c in sorted(contexts.values(), key=lambda c: c.number) if c.type in STAFF_TYPES]

        # Parts: a PianoStaff or GrandStaff is one part with a staff per Staff
        # (the nearest such group); any other staff is a part of its own.
        parts: list[PartBuild] = []
        part_of_group: dict[int, PartBuild] = {}
        builds: dict[int, StaffBuild] = {}
        for ctx in staves:
            group = next((a for a in self.ancestors(ctx.number) if a.type in SINGLE_PART_GROUPS), None)
            if group is not None and group.number in part_of_group:
                part = part_of_group[group.number]
            else:
                part = PartBuild(part_id=f"P{len(parts) + 1}", context=group or ctx)
                parts.append(part)
                if group is not None:
                    part_of_group[group.number] = part
            build = StaffBuild(number=ctx.number, context=ctx, part=part, index=len(part.staves) + 1)
            part.staves.append(build)
            builds[ctx.number] = build
        self.builds = builds

        voices_by_staff: dict[int, list[int]] = defaultdict(list)
        lyric_contexts: list[int] = []
        figure_contexts: list[int] = []
        for number, events in sorted(self.by_ctx.items()):
            ctx = contexts.get(number)
            content = [e for e in events if e.kind in CONTENT_KINDS]
            if ctx is None:
                continue
            if ctx.type == "NullVoice":
                for e in content:
                    self.status[e.index] = "ignored"
                continue
            home = self.staff_of(number)
            is_voice = home is not None and number != home and any(e.kind in SOUNDING for e in content) and not any(
                e.kind in ("lyric-event", "bass-figure-event") for e in content
            )
            if is_voice:
                voices_by_staff[home].append(number)
            elif ctx.type == "Lyrics":
                lyric_contexts.append(number)
            elif ctx.type == "FiguredBass":
                figure_contexts.append(number)
            elif content:
                where = ctx.label
                self.issue(
                    "outside-staff",
                    f"Content in {where} was not converted ({', '.join(f'{v} {k}' for k, v in _counts(content).items() if v)}).",
                    content,
                    dropped=True,
                )

        for build in builds.values():
            self.assign_layers(build, voices_by_staff.get(build.number, []))
        for part in parts:
            # Voices 1-4 on staff 1, 5-8 on staff 2 and so on, the usual MusicXML
            # numbering; sequential when a staff has more than four voices.
            wide = any(b.voices_found > 4 for b in part.staves)
            base = 0
            for b in part.staves:
                b.voice_base = base if wide else 4 * (b.index - 1)
                base += b.voices_found
                part.voice_numbers.extend(b.voice_base + k + 1 for k in range(b.voices_found))
            self.part_names(part)
        for build in builds.values():
            self.build_staff(build, voices_by_staff.get(build.number, []))
        self.voices_by_staff = voices_by_staff
        self.repeat_marks = self.collect_repeats()
        if self.unfolded and self.repeat_marks:
            self.warn_once(("manual-repeats",), "other",
                           "Repeats set with repeatCommands cannot be unfolded; they are written as repeat signs.")
        self.attach_lyrics(lyric_contexts)
        for number in figure_contexts:
            self.attach_figures(number)

        self.account()

        written: list[Part] = []
        index_of: dict[str, int] = {}
        for part in parts:
            measures = self.measures_for(part)
            if not measures:
                continue
            index_of[part.part_id] = len(written)
            written.append(
                Part(
                    identifier=part.part_id,
                    name=part.name or part.part_id,
                    abbreviation=part.abbreviation,
                    measures=measures,
                    staves=len(part.staves),
                    voices=[VoiceCount(staff=b.index, found=b.voices_found, written=b.voices_written) for b in part.staves],
                )
            )
        return Score(
            identifier=f"book{self.r.book:02d}-score{self.r.score_in_book:02d}",
            header=self.header,
            parts=written,
            warnings=self.warnings,
            issues=self.issues,
            part_groups=self.part_groups(parts, index_of),
            midi="midi" in self.r.outputs,
        )

    def part_groups(self, parts: list[PartBuild], index_of: dict[str, int]) -> list[PartGroup]:
        groups = []
        for ctx in sorted(self.r.contexts.values(), key=lambda c: c.number):
            symbol = PART_GROUPS.get(ctx.type)
            if symbol is None:
                continue
            members = [
                index_of[p.part_id] for p in parts
                if p.part_id in index_of and any(a.number == ctx.number for a in [p.context, *self.ancestors(p.context.number)])
            ]
            if members:
                name, short = self.names_of(ctx.number)
                groups.append(PartGroup(first=min(members), last=max(members), symbol=symbol, name=name, abbreviation=short))
        return groups

    def names_of(self, ctx_number: int) -> tuple[str | None, str | None]:
        """The first instrumentName and shortInstrumentName set in a context."""

        name = short = None
        for p in sorted(self.r.properties, key=lambda p: (p.moment.main, p.index)):
            if p.ctx != ctx_number:
                continue
            if p.kind == "instrumentName" and name is None:
                name = _text(p.props.get("value"))
            elif p.kind == "shortInstrumentName" and short is None:
                short = _text(p.props.get("value"))
        return name, short

    def part_names(self, part: PartBuild) -> None:
        candidates = [part.context.number] + ([b.number for b in part.staves] if part.multi else [])
        for number in candidates:
            name, short = self.names_of(number)
            part.name = part.name or name
            part.abbreviation = part.abbreviation or short

    # -- one staff --

    def assign_layers(self, staff: StaffBuild, voices: list[int]) -> None:
        """Voice contexts that never sound together share a MusicXML voice. Each
        context goes to the first voice it doesn't overlap, in creation order."""

        layers: list[list[tuple[Fraction, Fraction]]] = []
        for v in voices:
            spans = [
                (e.moment.main, e.moment.main + e.duration)
                for e in self.by_ctx[v]
                if e.kind in SOUNDING and not e.moment.is_grace and e.duration > 0
            ]
            for i, taken in enumerate(layers):
                if not any(a < d and c < b for a, b in spans for c, d in taken):
                    taken.extend(spans)
                    staff.layer_of[v] = i
                    break
            else:
                layers.append(list(spans))
                staff.layer_of[v] = len(layers) - 1
        staff.voices_found = len(layers)
        staff.voices_written = len(layers)

    def build_staff(self, staff: StaffBuild, voices: list[int]) -> None:
        self.staff_attributes(staff)
        for c in self.contexts_in(staff.number):
            for e in self.by_ctx[c]:
                self.staff_event(staff, e, staff.voice_of(c))
        for layer in range(staff.voices_found):
            members = [v for v in voices if staff.layer_of[v] == layer]
            self.write_voice(staff, members, staff.voice_base + layer + 1)

    def contexts_in(self, staff_ctx: int) -> list[int]:
        return [n for n in self.by_ctx if n == staff_ctx or self.staff_of(n) == staff_ctx]

    def staff_attributes(self, staff: StaffBuild) -> None:
        props = [p for p in self.r.properties if p.ctx == staff.number or p.ctx not in self.r.contexts or self.r.contexts[p.ctx].type == "Score"]
        props.sort(key=lambda p: (p.moment.main, p.index))
        state: dict[str, Any] = {}
        staff_defined: set[str] = set()
        last_clef = None
        last_time = None
        moments = sorted({p.moment.main for p in props})
        for moment in moments:
            for p in props:
                if p.moment.main != moment:
                    continue
                own = p.ctx == staff.number
                if own:
                    staff_defined.add(p.kind)
                elif p.kind in staff_defined:
                    continue
                state[p.kind] = p.props.get("value")
            clef = _clef(state.get("clefGlyph"), state.get("clefPosition"), state.get("clefTransposition"))
            if clef is not None and clef != last_clef:
                last_clef = clef
                self.place(staff, moment, 0, AttributesItem(clef_sign=clef[0], clef_line=clef[1], clef_octave_change=clef[2], staff=staff.staff_number))
            time = state.get("timeSignature")
            if isinstance(time, list) and len(time) == 2 and all(isinstance(x, int) for x in time):
                if time != last_time:
                    last_time = time
                    self.place(staff, moment, 0, AttributesItem(beats=time[0], beat_type=time[1], staff=staff.staff_number))

    def staff_event(self, staff: StaffBuild, e: Record, voice: int | None = None) -> None:
        """Key, barline and direction events in the staff's contexts. Directions
        keep the voice that produced them."""

        moment = e.moment.main
        kind = e.kind
        p = e.props
        if kind == "key-change-event":
            fifths = _key_fifths(p.get("pitch-alist"))
            if fifths is None:
                self.warn_once(("key", moment, staff.number), "other", f"A key in {staff.part_id} mixes sharps and flats and was not written.", [e], staff.part_id)
                return
            self.place(staff, moment, 0, AttributesItem(key_fifths=fifths, key_mode=_key_mode(p.get("tonic"), fifths), staff=staff.staff_number))
        elif kind == "bar-event":
            style = BARLINE_STYLES.get(str(p.get("bar-type")))
            if style is None:
                self.warn_once(("bar", p.get("bar-type")), "unsupported-barline", f"Unsupported barline style '{p.get('bar-type')}'.", [e], staff.part_id)
            else:
                staff.barlines[moment] = style
        elif kind == "tempo-change-event":
            self.place(staff, moment, 1, self.tempo(p), voice)
        elif kind == "absolute-dynamic-event":
            text = _text(p.get("text"))
            if text:
                self.place(staff, moment, 1, DirectionItem(dynamics=[text]) if text in STANDARD_DYNAMICS else DirectionItem(words=text), voice)
        elif kind in ("crescendo-event", "decrescendo-event"):
            start = fraction(p.get("span-direction")) == -1
            wedge = ("crescendo" if kind == "crescendo-event" else "diminuendo") if start else "stop"
            self.place(staff, moment, 1, DirectionItem(wedge=wedge), voice)
        elif kind == "text-script-event":
            text = _text(p.get("text"))
            if text:
                direction = p.get("direction")
                placement = None if not isinstance(direction, int) or direction == 0 else ("below" if direction < 0 else "above")
                self.place(staff, moment, 1, DirectionItem(words=text, placement=placement), voice)
        elif kind == "ottava-event":
            n = int(fraction(p.get("ottava-number")))
            shift = OctaveShift("stop", 8) if n == 0 else OctaveShift("down" if n > 0 else "up", 8 * abs(n))
            self.place(staff, moment, 1, DirectionItem(octave_shift=shift), voice)
        elif kind not in QUIET_EVENTS and kind not in CONTENT_KINDS:
            self.warn_once(("event", kind), "unsupported-attachment", f"Event '{kind}' is not converted.", [e], staff.part_id)

    @staticmethod
    def tempo(p: dict[str, Any]) -> DirectionItem:
        text = _text(p.get("text"))
        unit = p.get("tempo-unit")
        count = p.get("metronome-count")
        metronome = None
        if isinstance(unit, dict) and count not in (None, False):
            log = int(unit.get("log", 2))
            dots = int(unit.get("dots", 0))
            length = fraction(unit.get("length"))
            if isinstance(count, list):
                per_minute = "-".join(str(c) for c in count)
                sound = None
            else:
                per_minute = str(count)
                sound = float(fraction(count) * length * 4)
            metronome = MetronomeMark(beat_unit=NOTE_TYPE_NAMES.get(log, "quarter"), beat_unit_dots=dots, per_minute=per_minute, sound_tempo=sound)
        return DirectionItem(words=text, metronome=metronome)

    # -- the written voice --

    def write_voice(self, staff: StaffBuild, voices: list[int], number: int = 1) -> None:
        part = staff.part_id
        events = sorted((e for v in voices for e in self.by_ctx[v]), key=lambda e: (e.moment.key(), e.index))
        groups: dict[tuple[Fraction, Fraction], list[Record]] = defaultdict(list)
        for e in events:
            groups[e.moment.key()].append(e)
        keys = sorted(groups)
        active_ties: set[tuple] = set()
        slur_stack: list[int] = []
        tuplets: list[int] = []  # numbers of the open tuplets, outermost first
        trill_open = False
        last_group: NoteGroupItem | None = None
        cursor = None
        for key in keys:
            group = groups[key]
            moment, is_grace = key[0], key[1] != 0
            # A trill line that stops here ended with the previous note.
            for e in group:
                if e.kind == "trill-span-event" and fraction(e.props.get("span-direction")) == 1 and trill_open:
                    trill_open = False
                    if last_group is not None and last_group.notes:
                        last_group.notes[0].ornaments.append(("wavy-line", {"type": "stop", "number": "1"}))
            # A tuplet that stops here ended with the previous note.
            for e in group:
                if e.kind == "tuplet-span-event" and fraction(e.props.get("span-direction")) == 1 and tuplets:
                    closed = tuplets.pop()
                    if last_group is not None and last_group.notes:
                        last_group.notes[0].tuplet_stops.append(closed)
            notes = [e for e in group if e.kind == "note-event"]
            rests = [e for e in group if e.kind in ("rest-event", "multi-measure-rest-event")]
            sounding = notes or rests
            for e in group:
                if e.kind == "breathing-event":
                    if last_group is not None and last_group.notes:
                        last_group.notes[0].breath_mark = True
                    else:
                        self.warn_once(("breath", moment), "breath-unattached", "A breath mark could not be attached to a note.", [e], part)
            if not sounding:
                continue
            if notes and rests:
                self.issue("other", f"Notes and rests start together in one voice of {part}; the rests were dropped.", rests, part=part, dropped=True)
            unpitched = [e for e in notes if _pitch(e.props) is None]
            if unpitched:
                self.issue("unsupported-node", f"Unpitched notes in {part} are not converted.", unpitched, part=part, dropped=True)
                notes = [e for e in notes if e not in unpitched]
                if not notes and not rests:
                    continue
            members = notes if notes else rests[:1]
            for extra in rests[1:] if not notes else []:
                self.issue("other", f"Two rests start together in one voice of {part}; one was dropped.", [extra], part=part, dropped=True)
            length = max(e.duration for e in members)
            if is_grace:
                pass
            elif cursor is not None and moment < cursor:
                self.warn_once(("overlap", moment, part), "measure-overfilled", f"Notes overlap in one voice of {part} at measure {self.grid.number(moment)}.", members, part)
            if not is_grace:
                cursor = max(cursor or ZERO, moment + length)

            # attachments carried by the group (chord-level) and by each note
            tie_all = any(e.kind == "tie-event" for e in group)
            starts = sum(1 for e in group if e.kind == "slur-event" and fraction(e.props.get("span-direction")) == -1)
            stops = sum(1 for e in group if e.kind == "slur-event" and fraction(e.props.get("span-direction")) == 1)
            group_arts = [str(e.props.get("articulation-type")) for e in group if e.kind == "articulation-event"]

            first = members[0]
            if first.kind == "multi-measure-rest-event" and not is_grace:
                self.place_measure_rests(staff, moment, length, number)
                for e in members:
                    self.status[e.index] = "written"
                last_group = None
                continue

            built: list[Note] = []
            for e in members:
                d = e.props.get("duration") or {}
                is_note = e.kind == "note-event"
                scale = fraction(d.get("scale") if isinstance(d, dict) else 1) or Fraction(1)
                note = Note(
                    pitch=None if e.kind != "note-event" else _pitch(e.props),
                    is_rest=e.kind != "note-event",
                    duration=length,
                    type_name=NOTE_TYPE_NAMES.get(int(d.get("log", 2))) if isinstance(d, dict) else None,
                    dots=int(d.get("dots", 0)) if isinstance(d, dict) else 0,
                    voice=number,
                    stem={1: "up", -1: "down"}.get(e.stem) if e.kind == "note-event" else None,
                    staff=self.note_staff(staff, e),
                    grace=is_grace,
                    grace_slash=is_grace and e.flag_stroke == "grace",
                )
                if scale != 1:
                    note.tuplet_actual, note.tuplet_normal = scale.denominator, scale.numerator
                own = e.props.get("articulations") or []
                if tie_all or any(a.get("name") == "tie-event" for a in own if isinstance(a, dict)):
                    note.tie_start = not note.is_rest
                for a in own:
                    if isinstance(a, dict) and a.get("name") == "articulation-event":
                        self.articulation(note, str(a.get("type")), e, part)
                built.append(note)
                self.status[e.index] = "written"
                if is_note and not is_grace and (e.ctx, moment) not in self.note_at:
                    self.note_at[(e.ctx, moment)] = note
            for art in group_arts:
                self.articulation(built[0], art, group[0], part)
            for e in group:
                if e.kind == "trill-span-event" and fraction(e.props.get("span-direction")) == -1:
                    built[0].ornaments.append(("trill-mark", {}))
                    built[0].ornaments.append(("wavy-line", {"type": "start", "number": "1"}))
                    trill_open = True
                    aux = e.props.get("pitch")
                    if isinstance(aux, dict):
                        name = ACCIDENTAL_NAMES.get(fraction(aux.get("alter")))
                        if name:
                            built[0].accidental_marks.append(name)
            for e in group:
                if e.kind == "tuplet-span-event" and fraction(e.props.get("span-direction")) == -1:
                    numerator, denominator = e.props.get("numerator"), e.props.get("denominator")
                    if isinstance(numerator, int) and isinstance(denominator, int):
                        # Depth d of voice k (of n in the part) is k + d * n, so
                        # tuplets that overlap in different voices never share a number.
                        k = staff.part.voice_numbers.index(number) + 1 if number in staff.part.voice_numbers else 1
                        tuplets.append(k + len(tuplets) * max(1, len(staff.part.voice_numbers)))
                        built[0].tuplet_starts.append((tuplets[-1], denominator, numerator))
            for _ in range(stops):
                if slur_stack:
                    closed = slur_stack.pop()
                    staff.part.active_slurs[number].discard(closed)
                    built[0].slur_stops.append(closed)
                else:
                    self.warn_once(("slur", moment, part, number), "slur-unmatched", "Encountered slur stop without an active slur.", [first], part)
            for _ in range(starts):
                opened = staff.part.new_slur(number)
                built[0].slur_starts.append(opened)
                slur_stack.append(opened)
            for note in built:
                if note.pitch is not None:
                    key = (note.pitch.step, note.pitch.alter, note.pitch.octave)
                    if key in active_ties:
                        note.tie_stop = True
                    if note.tie_start:
                        active_ties.add(key)
                    else:
                        active_ties.discard(key)
            if is_grace:
                group_item = NoteGroupItem(notes=built, duration=ZERO)
                self.place(staff, moment, 2, group_item, number)
                last_group = group_item
                continue
            last_group = self.place_notes(staff, moment, length, built, scale_of(members[0]), number)

    def note_staff(self, staff: StaffBuild, e: Record) -> int | None:
        """The staff a note is on when it sounds: after ``\\change Staff`` or
        ``\\autoChange`` that may be another staff of the same part. A change to a
        staff of another part is warned, and the note stays on its own staff."""

        target = self.builds.get(e.staff) if e.staff is not None else None
        if target is None or target is staff:
            return staff.staff_number
        if target.part is staff.part:
            return target.staff_number
        kind = "autochange" if "AutoChangeMusic" in self.markers else "staff-change"
        self.warn_once(
            ("cross-part", staff.part_id, target.part_id), kind,
            f"Notes in {staff.part_id} move to a staff of {target.part_id}; they are written on their own staff.",
            [e], staff.part_id,
        )
        return staff.staff_number

    # -- repeats --

    @staticmethod
    def volta_text(numbers: list[int], threshold: int = 3) -> str:
        """The label LilyPond prints over an ending (volta-bracket-interface::calc-text):
        "1.", or ranges such as "1.–3." from three numbers on, joined by thin spaces."""

        ranges: list[list[int]] = []
        for n in sorted(numbers):
            if ranges and n == ranges[-1][-1] + 1:
                ranges[-1].append(n)
            else:
                ranges.append([n])
        parts = []
        for r in ranges:
            if len(r) >= threshold:
                parts.append(f"{r[0]}.\u2013{r[-1]}.")
            else:
                parts.append("\u2009".join(f"{n}." for n in r))
        return "\u2009".join(parts)

    def collect_repeats(self) -> list[tuple[Fraction, BarlineItem]]:
        """Repeat signs and endings, for every part (Requirement 7.1, 7.2). They come
        from ``repeatCommands`` (set by ``\\repeat volta`` and by hand) and from
        the volta brackets of ``\\alternative``. Closing marks (backward repeat,
        end of an ending) are listed before opening ones at the same moment."""

        closes: dict[Fraction, BarlineItem] = {}
        opens: dict[Fraction, BarlineItem] = {}
        seen: set[tuple] = set()

        def at(table: dict, moment: Fraction) -> BarlineItem:
            return table.setdefault(moment, BarlineItem())

        for p in sorted(self.r.properties, key=lambda p: (p.moment.main, p.index)):
            if p.kind != "repeatCommands" or not isinstance(p.props.get("value"), list):
                continue
            m = p.moment.main
            for command in p.props["value"]:
                if not isinstance(command, list) or not command:
                    continue
                name, args = command[0], command[1:]
                key = (m, name, json_key(args))
                if key in seen:
                    continue
                seen.add(key)
                if name == "start-repeat":
                    at(opens, m).repeat = "forward"
                elif name == "end-repeat":
                    mark = at(closes, m)
                    mark.repeat = "backward"
                    if args and isinstance(args[0], int) and not isinstance(args[0], bool):
                        mark.times = args[0] + 1
                elif name == "volta" and args:
                    if args[0] is False:
                        at(closes, m).ending_type = "stop?"
                    else:
                        text = str(args[0])
                        numbers = [int(n) for n in re.findall(r"\d+", text)]
                        mark = at(opens, m)
                        mark.ending_type, mark.ending_text = "start", text
                        mark.ending_number = ", ".join(str(n) for n in numbers) or " "
        for e in sorted(self.r.events, key=lambda e: (e.moment.main, e.index)):
            if e.kind != "volta-span-event":
                continue
            m = e.moment.main
            numbers = [int(n) for n in e.props.get("volta-numbers") or [] if isinstance(n, int)]
            direction = int(fraction(e.props.get("span-direction")))
            key = (m, "span", direction, tuple(numbers))
            if key in seen:
                continue
            seen.add(key)
            if direction == -1:
                mark = at(opens, m)
                mark.ending_type, mark.ending_text = "start", self.volta_text(numbers)
                mark.ending_number = ", ".join(str(n) for n in numbers) or " "
            else:
                mark = at(closes, m)
                mark.ending_type = "stop?"
                mark.ending_number = ", ".join(str(n) for n in numbers) or None
        # An ending that ends with a backward repeat is closed with a hook ("stop");
        # the last one, with no repeat after it, is open ("discontinue").
        open_number: str | None = None
        marks: list[tuple[Fraction, BarlineItem]] = []
        for m in sorted(set(closes) | set(opens)):
            close = closes.get(m)
            if close is not None:
                if close.ending_type == "stop?":
                    close.ending_type = "stop" if close.repeat == "backward" else "discontinue"
                    close.ending_number = close.ending_number or open_number or " "
                    open_number = None
                marks.append((m, close))
            mark = opens.get(m)
            if mark is not None:
                if mark.ending_type == "start":
                    open_number = mark.ending_number
                if mark.repeat == "forward" and m == 0:
                    mark.repeat = None  # not printed at the start of the piece
                if mark.repeat or mark.ending_type:
                    marks.append((m, mark))
        return marks

    # -- figured bass --

    ACCIDENTALS = {Fraction(0): "natural", Fraction(1, 2): "sharp", Fraction(-1, 2): "flat", Fraction(1): "double-sharp", Fraction(-1): "flat-flat"}

    def figure_staff(self, fb: int) -> StaffBuild | None:
        """The staff a FiguredBass context accompanies (Requirement 6.2): the staff
        it is inside; otherwise, of the staves directly above and below it, the one
        whose notes start with more of its figure groups; on a tie, the one above,
        where continuo figures are usually written."""

        inside = self.staff_of(fb)
        if inside in self.builds:
            return self.builds[inside]
        order = sorted(self.builds)
        above = max((n for n in order if n < fb), default=None)
        below = min((n for n in order if n > fb), default=None)
        onsets = {e.moment.main for e in self.by_ctx[fb] if e.kind == "bass-figure-event" and not e.moment.is_grace}

        def matches(staff: int | None) -> int:
            if staff is None:
                return -1
            starts = {at for v in self.voices_by_staff.get(staff, []) for at, _ in self.voice_notes.get(v, [])}
            return len(onsets & starts)

        best = max((c for c in (above, below) if c is not None), key=lambda c: (matches(c), c == above), default=None)
        return self.builds.get(best) if best is not None else None

    def figure_property(self, fb: int, name: str, moment: Fraction, default: Any) -> Any:
        value = default
        for p in sorted((p for p in self.r.properties if p.kind == name and p.moment.main <= moment), key=lambda p: (p.moment.main, p.index)):
            if p.ctx == fb or self.r.contexts.get(p.ctx) is not None and self.r.contexts[p.ctx].type == "Score":
                value = p.props.get("value")
        return value

    def attach_figures(self, fb: int) -> None:
        # A rest in \\figuremode is a gap in the figures, not music: it is not
        # written, and it ends every continuation line, as in LilyPond.
        rests = {e.moment.main for e in self.by_ctx[fb] if e.kind in ("rest-event", "multi-measure-rest-event")}
        for e in self.by_ctx[fb]:
            if e.kind in ("rest-event", "multi-measure-rest-event"):
                self.status[e.index] = "ignored"
        events = [e for e in self.by_ctx[fb] if e.kind == "bass-figure-event"]
        graces = [e for e in events if e.moment.is_grace]
        if graces:
            self.issue("unsupported-node", "Figures on grace notes are not converted.", graces, dropped=True)
        events = [e for e in events if not e.moment.is_grace]
        staff = self.figure_staff(fb)
        if staff is None:
            if events:
                self.issue("figure-unattached", "Figured bass with no staff to accompany was not converted.", events, dropped=True)
            return
        candidates = tuple(staff.voice_base + k + 1 for k in range(staff.voices_found))
        groups: dict[Fraction, list[Record]] = defaultdict(list)
        for e in events:
            groups[e.moment.main].append(e)

        previous: tuple[Fraction, list[Record], list[Figure]] | None = None
        for moment in sorted(groups):
            group = groups[moment]
            length = max(e.duration for e in group)
            extenders = bool(self.figure_property(fb, "useBassFigureExtenders", moment, False))
            alteration_side = self.figure_property(fb, "figuredBassAlterationDirection", moment, -1)
            figures = []
            for e in group:
                figures.append(self.figure(e, alteration_side, staff))
            if previous is not None and any(previous[0] <= r < moment for r in rests):
                previous = None
            if extenders and previous is not None and previous[0] + max(x.duration for x in previous[1]) == moment:
                # As LilyPond's Figured_bass_engraver: a figure equal to any not
                # yet continued figure of the previous group continues it.
                used: set[int] = set()
                for i, (e, figure) in enumerate(zip(group, figures)):
                    if figure.number is None or e.props.get("no-continuation"):
                        continue
                    j = next((j for j, before in enumerate(previous[1]) if j not in used and self.same_figure(before, e)), None)
                    if j is None:
                        continue
                    used.add(j)
                    earlier = previous[2][j]
                    earlier.extend = "continue" if earlier.extend in ("stop", "continue") else "start"
                    figures[i] = Figure(extend="stop")
            brackets = [bool(e.props.get("bracket-start") or e.props.get("bracket-stop")) for e in group]
            inside = self.bracketed(group)
            if any(brackets) and not all(inside):
                self.warn_once(("figure-brackets", fb), "other",
                               "Brackets around some figures of a group are written as parentheses around the whole group.",
                               group, staff.part_id)
            for e in group:
                if e.props.get("alteration-bracket"):
                    self.warn_once(("alteration-bracket", fb), "other", "Brackets around a figure's accidental are not written.", group, staff.part_id)
            _, m_end = self.grid.bounds(self.grid.index(moment))
            item = FiguredBassItem(figures=figures, duration=min(length, m_end - moment), parentheses=any(brackets))
            self.seq += 1
            staff.placed.append(Placed(moment, 1, self.seq, item, None, candidates))
            for e in group:
                self.status[e.index] = "written"
            previous = (moment, group, figures)

    @staticmethod
    def bracketed(group: list[Record]) -> list[bool]:
        inside, depth = [], False
        for e in group:
            if e.props.get("bracket-start"):
                depth = True
            inside.append(depth)
            if e.props.get("bracket-stop"):
                depth = False
        return inside

    @staticmethod
    def same_figure(a: Record, b: Record) -> bool:
        keys = ("figure", "alteration", "augmented", "diminished", "augmented-slash", "text")
        return all(a.props.get(k) == b.props.get(k) for k in keys)

    def figure(self, e: Record, alteration_side: Any, staff: StaffBuild) -> Figure:
        p = e.props
        number = p.get("figure") if isinstance(p.get("figure"), int) and not isinstance(p.get("figure"), bool) else None
        figure = Figure(number=number)
        suffixes = []
        if "alteration" in p and p.get("alteration") is not False:
            name = self.ACCIDENTALS.get(fraction(p.get("alteration")))
            if name is None:
                self.warn_once(("figure-alteration", p.get("alteration")), "other", f"A figure alteration of {p.get('alteration')} is not written.", [e], staff.part_id)
            elif number is None or alteration_side != 1:
                figure.prefix = name
            else:
                suffixes.append(name)
        if p.get("augmented"):
            suffixes.append("plus")
        if p.get("diminished"):
            suffixes.append("slash")
        if p.get("augmented-slash"):
            suffixes.append("back-slash")
        if suffixes:
            figure.suffix = suffixes[0]
            if len(suffixes) > 1:
                self.warn_once(("figure-suffixes", e.index), "other",
                               f"A figure has several marks after it ({', '.join(suffixes)}); only {suffixes[0]} is written.", [e], staff.part_id)
        return figure

    # -- lyrics --

    def attach_lyrics(self, lyric_contexts: list[int]) -> None:
        """Attach every syllable to its note (lilypond-conversion Requirement 5).

        A Lyrics context names its voice through ``associatedVoiceContext``,
        which changes with ``\\set associatedVoice``. ``\\addlyrics`` names a
        Staff instead; then any voice on that staff with a note at the syllable's
        moment is used. A Lyrics context with no voice (its own durations) uses
        the nearest staff above it. Lines are numbered per voice, in the order
        their Lyrics contexts were created.
        """

        for number, notes in self.note_at.items():
            self.voice_notes[number[0]].append((number[1], notes))
        for v in self.voice_notes.values():
            v.sort(key=lambda pair: pair[0])
        line_number: dict[int, dict[int, int]] = defaultdict(dict)  # voice ctx -> lyrics ctx -> number
        staves = sorted(self.builds)
        for lyr in sorted(lyric_contexts):
            props = sorted((p for p in self.r.properties if p.ctx == lyr), key=lambda p: (p.moment.main, p.index))
            associations = [(p.moment.main, p.props.get("value")) for p in props if p.kind == "associatedVoiceContext"]
            stanza = next((_text(e.props.get("text")) for e in self.by_ctx[lyr] if e.kind == "stanza-event"), None)
            if stanza is None:
                stanza = next((_text(p.props.get("value")) for p in props if p.kind == "stanza"), None)
            events = sorted(self.by_ctx[lyr], key=lambda e: (e.moment.key(), e.index))
            syllables = [e for e in events if e.kind == "lyric-event"]
            hyphen_at = {e.moment.main for e in events if e.kind == "hyphen-event"}
            extend_at = {e.moment.main for e in events if e.kind == "extender-event"}
            above = max((n for n in staves if n < lyr), default=staves[0] if staves else None)

            previous_hyphen = False
            placed: list[tuple[int, Fraction, Lyric]] = []
            for e in syllables:
                moment = e.moment.main
                target = None
                for at, value in associations:
                    if at <= moment and isinstance(value, dict):
                        target = int(value["n"])
                text = e.props.get("text")
                text = text if isinstance(text, str) else ""
                if text.strip() == "":
                    # "_" in lyrics: a melisma placeholder, not a syllable. It
                    # takes no note's text and keeps the word going.
                    self.status[e.index] = "written"
                    continue
                voice_ctx, note = self.find_note(target, moment, above)
                hyphen = moment in hyphen_at
                syllabic = ("middle" if previous_hyphen else "begin") if hyphen else ("end" if previous_hyphen else "single")
                previous_hyphen = hyphen
                if note is None:
                    self.issue(
                        "lyric-unaligned",
                        f"No note starts under the syllable {text!r} in measure {self.grid.number(moment)}; it was not written.",
                        [e],
                        dropped=True,
                    )
                    continue
                lines = line_number[voice_ctx]
                if lyr not in lines:
                    lines[lyr] = len(lines) + 1
                pieces = text.split("~")
                parts = self.elision_parts(pieces, syllabic) if len(pieces) > 1 else [(text, syllabic)]
                lyric = Lyric(number=lines[lyr], parts=parts, name=stanza, language=self.lyrics_language)
                if moment in extend_at:
                    lyric.extend = "start"
                note.lyrics.append(lyric)
                self.status[e.index] = "written"
                placed.append((voice_ctx, moment, lyric))
            self.close_extenders(placed, syllables)

    @staticmethod
    def elision_parts(pieces: list[str], syllabic: str) -> list[tuple[str, str | None]]:
        """An elision joins words: the first piece ends a word only if the
        syllable is ``end`` or ``single``; the last starts one only if it is
        ``begin`` or ``single``."""

        first = {"single": "single", "begin": "single", "middle": "end", "end": "end"}[syllabic]
        last = {"single": "single", "begin": "begin", "middle": "begin", "end": "single"}[syllabic]
        return [(pieces[0], first), *[(p, "single") for p in pieces[1:-1]], (pieces[-1], last)]

    def find_note(self, target: int | None, moment: Fraction, above: int | None) -> tuple[int | None, Note | None]:
        """The voice context and note a syllable at ``moment`` goes on."""

        ctx = self.r.contexts.get(target) if target is not None else None
        if ctx is not None and ctx.type not in STAFF_TYPES and ctx.number in self.r.contexts:
            note = self.note_at.get((target, moment))
            if note is not None:
                return target, note
            if ctx.type == "NullVoice":
                staff = self.staff_of(target)
                return self.note_on_staff(staff, moment)
            return target, None
        staff = target if ctx is not None and ctx.type in STAFF_TYPES else above
        return self.note_on_staff(staff, moment)

    def note_on_staff(self, staff: int | None, moment: Fraction) -> tuple[int | None, Note | None]:
        for voice in self.voices_by_staff.get(staff, []) if staff is not None else []:
            note = self.note_at.get((voice, moment))
            if note is not None:
                return voice, note
        return None, None

    def close_extenders(self, placed: list[tuple[int, Fraction, Lyric]], syllables: list[Record]) -> None:
        """An extender ends on the last note of its voice before the next syllable
        of the line. If that is a later note, it gets ``extend type="stop"``."""

        for k, (voice_ctx, moment, lyric) in enumerate(placed):
            if lyric.extend != "start":
                continue
            following = placed[k + 1][1] if k + 1 < len(placed) else None
            notes = [n for at, n in self.voice_notes.get(voice_ctx, []) if at >= moment and (following is None or at < following)]
            if not notes:
                continue
            last = notes[-1]
            pieces = self.continuations.get(id(last), [])
            if pieces:
                last = pieces[-1]
            elif len(notes) == 1:
                continue  # the extender ends on the syllable's own note
            last.lyrics.append(Lyric(number=lyric.number, parts=[], name=lyric.name, extend_only=True))

    def articulation(self, note: Note, kind: str, record: Record, part: str) -> None:
        if kind in ARTICULATIONS:
            if ARTICULATIONS[kind] not in note.articulations:
                note.articulations.append(ARTICULATIONS[kind])
        elif kind in TECHNICALS:
            if TECHNICALS[kind] not in note.technicals:
                note.technicals.append(TECHNICALS[kind])
        elif kind in FERMATAS:
            note.fermata = True
            note.fermata_shape = FERMATAS[kind]
        elif kind in ORNAMENTS:
            name, attributes = ORNAMENTS[kind]
            note.ornaments.append((name, dict(attributes)))
        else:
            self.warn_once(("articulation", kind), "unsupported-attachment", f"Articulation '{kind}' is not converted.", [record], part)

    def place_measure_rests(self, staff: StaffBuild, start: Fraction, length: Fraction, voice: int = 1) -> None:
        for a, b in self.pieces(start, start + length):
            index = self.grid.index(a)
            m_start, m_end = self.grid.bounds(index)
            whole = a == m_start and b == m_end
            shapes = [(b - a, None, 0)] if whole else split_shapes(b - a)
            t = a
            for piece, log, dots in shapes:
                rest = Note(
                    pitch=None, is_rest=True, duration=piece, dots=dots, measure_rest=whole, voice=voice, staff=staff.staff_number,
                    type_name=NOTE_TYPE_NAMES.get(log) if log is not None else None,
                )
                self.place(staff, t, 2, NoteGroupItem(notes=[rest], duration=piece), voice)
                t += piece

    def pieces(self, start: Fraction, end: Fraction) -> list[tuple[Fraction, Fraction]]:
        out = []
        t = start
        while t < end:
            _, m_end = self.grid.bounds(self.grid.index(t))
            b = min(end, m_end) if m_end > t else end
            out.append((t, b))
            t = b
        return out

    def place_notes(self, staff: StaffBuild, moment: Fraction, length: Fraction, notes: list[Note], scale: Fraction, voice: int = 1) -> NoteGroupItem:
        """Place a note group, split at barlines into tied notes of plain values."""

        pieces = self.pieces(moment, moment + length)
        if len(pieces) == 1:
            group = NoteGroupItem(notes=notes, duration=length)
            self.place(staff, moment, 2, group, voice)
            return group
        shapes: list[tuple[Fraction, Fraction, int, int]] = []
        for a, b in pieces:
            for piece, log, dots in split_shapes((b - a) / scale):
                shapes.append((a, piece * scale, log, dots))
                a += piece * scale
        group = None
        source_ties = {id(note): note.tie_start for note in notes}
        for k, (at, duration, log, dots) in enumerate(shapes):
            first, last = k == 0, k == len(shapes) - 1
            copies = []
            for note in notes:
                tie_start = (not note.is_rest) and (source_ties[id(note)] if last else True)
                if first:
                    # The original note object is written as the first piece, so
                    # anything attached to it later (lyrics) is written too.
                    copy = note
                    copy.duration, copy.type_name, copy.dots = duration, NOTE_TYPE_NAMES.get(log), dots
                else:
                    copy = Note(
                        pitch=note.pitch, is_rest=note.is_rest, duration=duration,
                        type_name=NOTE_TYPE_NAMES.get(log), dots=dots,
                        tuplet_actual=note.tuplet_actual, tuplet_normal=note.tuplet_normal,
                        voice=note.voice, stem=note.stem, staff=note.staff,
                    )
                    copy.tie_stop = not note.is_rest
                    self.continuations[id(note)].append(copy)
                copy.tie_start = tie_start
                copies.append(copy)
            group = NoteGroupItem(notes=copies, duration=duration)
            self.place(staff, at, 2, group, voice)
        return group

    # -- accounting --

    def account(self) -> None:
        unaccounted = [e for e in self.r.events if e.kind in CONTENT_KINDS and e.index not in self.status]
        if unaccounted:
            self.issue(
                "other",
                "Some content was neither written nor reported: "
                + ", ".join(f"{v} {k}" for k, v in _counts(unaccounted).items() if v) + ".",
                unaccounted,
                dropped=True,
            )
        translated = {
            (e.origin.get("file"), e.origin.get("line"), e.origin.get("column"))
            for e in self.r.events
            if e.kind in CONTENT_KINDS and e.origin
        }
        content_inventory = [i for i in self.r.inventory if i.kind in ("NoteEvent", "RestEvent", "MultiMeasureRestEvent", "LyricEvent", "BassFigureEvent")]
        missing = [i for i in content_inventory if i.origin_key() is not None and i.origin_key() not in translated]
        if missing:
            counts = {"notes": 0, "rests": 0, "syllables": 0, "figures": 0}
            names = {"NoteEvent": "notes", "RestEvent": "rests", "MultiMeasureRestEvent": "rests", "LyricEvent": "syllables", "BassFigureEvent": "figures"}
            for item in missing:
                counts[names[item.kind]] += 1
            message = (
                "LilyPond did not translate some of the source's music (for example lyric syllables beyond the end of their melody): "
                + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + "."
            )
            self.warnings.append(message)
            self.issues.append(Issue(kind="not-translated", message=message, origin=missing[0].origin, node=missing[0].kind, counts=counts))
        if "SegnoRepeatedMusic" in self.markers and not self.unfolded:
            self.warn_once(("segno",), "unsupported-node", "\\repeat segno is written once, without segno, coda or D.S. signs.")
        for marker, name in (("PercentRepeatedMusic", "percent"), ("TremoloRepeatedMusic", "tremolo")):
            if marker in self.markers:
                self.warn_once(("unfolded", name), "unsupported-node", f"\\repeat {name} is written unfolded.")

    # -- measures --

    def measures_for(self, part: PartBuild) -> list[Measure]:
        placed = [p for b in part.staves for p in b.placed]
        notes = [p for p in placed if isinstance(p.item, NoteGroupItem)]
        if not notes:
            return []
        grid = self.grid
        last = max(grid.index(p.moment) for p in notes)
        by_measure: dict[int, dict[int, list[Placed]]] = defaultdict(lambda: defaultdict(list))
        others: dict[int, list[Placed]] = defaultdict(list)
        for p in placed:
            index = min(grid.index(p.moment), last)
            if isinstance(p.item, NoteGroupItem):
                by_measure[index][p.voice or 1].append(p)
            else:
                others[index].append(p)

        divisions = 1
        for p in placed:
            start, _ = grid.bounds(min(grid.index(p.moment), last))
            divisions = _lcm(divisions, ((p.moment - start) * 4).denominator)
            if isinstance(p.item, (NoteGroupItem, FiguredBassItem)):
                divisions = _lcm(divisions, (p.item.duration * 4).denominator)
        for index in range(last + 1):
            start, end = grid.bounds(index)
            divisions = _lcm(divisions, ((end - start) * 4).denominator)

        self.middle_barlines[part.part_id] = defaultdict(list)
        self.place_repeats(part, [Measure(number=i + 1) for i in range(last + 1)], last, middle_only=True)
        for index, placed_bars in self.middle_barlines[part.part_id].items():
            others[index].extend(placed_bars)
        measures = []
        for index in range(last + 1):
            measure = Measure(number=index + 1, implicit=index == 0 and grid.pickup)
            measure.items = self.measure_items(part, index, by_measure[index], self.merge_shared(part, others[index]))
            if index == 0:
                measure.items.insert(0, AttributesItem(divisions=divisions))
            measures.append(measure)

        barlines = {m: st for b in part.staves for m, st in b.barlines.items()}
        for moment, style in barlines.items():
            index = grid.index(moment)
            start, _ = grid.bounds(index)
            if moment == start and index > 0:
                index -= 1
            if index <= last:
                measures[index].right_barline = style
        self.place_repeats(part, measures, last)
        return measures

    def place_repeats(self, part: PartBuild, measures: list[Measure], last: int, middle_only: bool = False) -> None:
        """Opening marks at a barline go on the left of the measure after it,
        closing marks on the right of the measure before it. A mark inside a
        measure is a middle barline at its moment (Requirement 7.5)."""

        grid = self.grid
        for moment, mark in self.repeat_marks:
            index = min(grid.index(moment), last)
            start, end = grid.bounds(index)
            closing = mark.repeat == "backward" or mark.ending_type in ("stop", "discontinue")
            item = BarlineItem()
            item.merge(mark)
            inside = start < moment < end
            if middle_only != inside:
                continue
            if closing and moment == start and index > 0:
                item.location = "right"
                target = measures[index - 1]
                target.right = target.right or BarlineItem()
                target.right.merge(item)
            elif closing and moment >= end:
                item.location = "right"
                target = measures[index]
                target.right = target.right or BarlineItem()
                target.right.merge(item)
            elif not closing and moment == start:
                item.location = "left"
                target = measures[index]
                target.left = target.left or BarlineItem(location="left")
                target.left.merge(item)
            else:
                item.location = "middle"
                self.seq += 1
                self.middle_barlines[part.part_id][index].append(Placed(moment, 0 if closing else 1, self.seq, item))

    @staticmethod
    def staff_of_voice(part: PartBuild, voice: int) -> int | None:
        for b in part.staves:
            if b.voice_base < voice <= b.voice_base + b.voices_found:
                return b.staff_number
        return None

    def merge_shared(self, part: PartBuild, others: list[Placed]) -> list[Placed]:
        """In a part with several staves, a key or time that every staff has at
        the same moment is written once, for all staves."""

        if not part.multi:
            return others
        out: list[Placed] = []
        seen: dict[tuple, list[Placed]] = defaultdict(list)
        for p in others:
            item = p.item
            if isinstance(item, AttributesItem) and item.clef_sign is None and (item.key_fifths is not None or item.beats is not None):
                seen[(p.moment, item.key_fifths, item.key_mode, item.beats, item.beat_type)].append(p)
            else:
                out.append(p)
        for group in seen.values():
            if len({p.item.staff for p in group}) == len(part.staves):
                first = group[0]
                first.item.staff = None
                out.append(first)
            else:
                out.extend(group)
        return out

    def measure_items(
        self, part: PartBuild, index: int, voices: dict[int, list[Placed]], others: list[Placed]
    ) -> list[MeasureItem]:
        """One measure: its opening attributes, then each voice in turn, with
        ``backup`` between voices and ``forward`` filling every silent span."""

        start, end = self.grid.bounds(index)
        numbers = sorted(voices)
        streams = {v: sorted(voices[v], key=lambda p: (p.moment, p.seq)) for v in numbers}

        def inside_note(v: int, moment: Fraction) -> bool:
            return any(p.moment < moment < p.moment + p.item.duration for p in streams[v])

        lead: list[MeasureItem] = []
        assigned: dict[int, list[Placed]] = defaultdict(list)
        loose_figures: list[Placed] = []
        for p in sorted(others, key=lambda p: (p.moment, p.order, p.seq)):
            if isinstance(p.item, BarlineItem):
                free = [v for v in numbers if not inside_note(v, p.moment)]
                if free:
                    assigned[free[0]].append(p)
                else:
                    loose_figures.append(p)
                continue
            if isinstance(p.item, FiguredBassItem):
                # Before the bass note that starts with it (the lowest such voice),
                # otherwise in a pass of its own after the voices.
                starting = [v for v in p.candidates if v in streams and any(q.moment == p.moment for q in streams[v])]
                if starting:
                    assigned[starting[-1]].append(p)
                else:
                    loose_figures.append(p)
                continue
            at_start = p.moment <= start
            if isinstance(p.item, AttributesItem):
                if at_start or not numbers:
                    lead.append(p.item)
                    continue
                own = [v for v in numbers if self.staff_of_voice(part, v) == p.item.staff] if p.item.staff is not None else []
                target = next((v for v in own + numbers if not inside_note(v, p.moment)), None)
                if target is None:
                    target = (own or numbers)[0]
                    self.warn_once(
                        ("attributes-mid-note", part.part_id, index), "other",
                        f"A clef, key or time change in measure {index + 1} of {part.part_id} falls inside a note in every voice; it is written after that note.",
                        part=part.part_id,
                    )
                assigned[target].append(p)
            else:
                if p.voice in streams:
                    assigned[p.voice].append(p)
                elif at_start or not numbers:
                    lead.append(p.item)
                else:
                    target = next((v for v in numbers if not inside_note(v, p.moment)), numbers[0])
                    assigned[target].append(p)

        items: list[MeasureItem] = list(lead)
        if not numbers:
            items.append(ForwardItem(duration=end - start, voice=1))
            self.loose_figure_pass(items, loose_figures, start, end)
            return items
        for k, v in enumerate(numbers):
            if k > 0:
                items.append(BackupItem(duration=end - start))
            entries = sorted(streams[v] + assigned[v], key=lambda p: (p.moment, p.order, p.seq))
            t = start
            for p in entries:
                if isinstance(p.item, NoteGroupItem):
                    if p.moment > t:
                        items.append(ForwardItem(duration=p.moment - t, voice=v))
                        t = p.moment
                    items.append(p.item)
                    t = max(t, p.moment + p.item.duration)
                    continue
                if p.moment > t:
                    items.append(ForwardItem(duration=p.moment - t, voice=v))
                    t = p.moment
                if isinstance(p.item, DirectionItem):
                    p.item.voice = v
                    p.item.offset = p.moment - t if p.moment != t else None
                items.append(p.item)
            if t < end:
                items.append(ForwardItem(duration=end - t, voice=v))
            elif t > end:
                message = f"Measure {index + 1} overfilled by {t - end} in voice {v}; preserving note order in output."
                self.warnings.append(message)
                self.issues.append(Issue(kind="measure-overfilled", message=message, part=part.part_id, measure=index + 1))
        self.loose_figure_pass(items, loose_figures, start, end)
        return items

    @staticmethod
    def loose_figure_pass(items: list[MeasureItem], figures: list[Placed], start: Fraction, end: Fraction) -> None:
        """Figures with no note starting under them: back to the start of the
        measure, then forward to each figure's position (Requirement 6.5)."""

        if not figures:
            return
        items.append(BackupItem(duration=end - start))
        t = start
        for p in sorted(figures, key=lambda p: (p.moment, p.seq)):
            if p.moment > t:
                items.append(ForwardItem(duration=p.moment - t, voice=None))
                t = p.moment
            items.append(p.item)
        if t < end:
            items.append(ForwardItem(duration=end - t, voice=None))


def json_key(value: Any) -> str:
    import json

    return json.dumps(value, sort_keys=True, default=str)


def scale_of(record: Record) -> Fraction:
    d = record.props.get("duration")
    scale = fraction(d.get("scale")) if isinstance(d, dict) else Fraction(1)
    return scale or Fraction(1)
