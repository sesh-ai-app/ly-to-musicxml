from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as etree

from .model import AttributesItem, BackupItem, BarlineItem, DirectionItem, FiguredBassItem, ForwardItem, MeasureItem, MetronomeMark, Note, NoteGroupItem, OctaveShift, Part, Pitch, Score


def write_score(score: Score, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tree = build_musicxml_tree(score)
    etree.indent(tree, space="  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def build_musicxml_tree(score: Score) -> etree.ElementTree:
    root = etree.Element("score-partwise", version="4.0")
    _append_header(root, score)
    part_list = etree.SubElement(root, "part-list")
    starts: dict[int, list] = {}
    stops: dict[int, list] = {}
    for number, group in enumerate(score.part_groups, start=1):
        starts.setdefault(group.first, []).append((number, group))
        stops.setdefault(group.last, []).append(number)
    for index, part in enumerate(score.parts):
        for number, group in starts.get(index, []):
            element = etree.SubElement(part_list, "part-group", type="start", number=str(number))
            if group.name:
                etree.SubElement(element, "group-name").text = group.name
            if group.abbreviation:
                etree.SubElement(element, "group-abbreviation").text = group.abbreviation
            etree.SubElement(element, "group-symbol").text = group.symbol
            etree.SubElement(element, "group-barline").text = "yes"
        score_part = etree.SubElement(part_list, "score-part", id=part.identifier)
        part_name = etree.SubElement(score_part, "part-name")
        part_name.text = part.name
        if part.abbreviation:
            etree.SubElement(score_part, "part-abbreviation").text = part.abbreviation
        for number in reversed(stops.get(index, [])):
            etree.SubElement(part_list, "part-group", type="stop", number=str(number))

    for part in score.parts:
        _append_part(root, part)

    return etree.ElementTree(root)


def _append_header(root: etree.Element, score: Score) -> None:
    title = score.header.get("title") or score.header.get("movement-title")
    if title:
        movement_title = etree.SubElement(root, "movement-title")
        movement_title.text = title

    # MusicXML order: creator, rights, encoding.
    identification = etree.SubElement(root, "identification")
    composer = score.header.get("composer")
    if composer:
        creator = etree.SubElement(identification, "creator", type="composer")
        creator.text = composer

    lyricist = score.header.get("poet") or score.header.get("lyricist")
    if lyricist:
        creator = etree.SubElement(identification, "creator", type="lyricist")
        creator.text = lyricist

    rights = score.header.get("copyright")
    if rights:
        rights_elem = etree.SubElement(identification, "rights")
        rights_elem.text = rights

    encoding = etree.SubElement(identification, "encoding")
    software = etree.SubElement(encoding, "software")
    software.text = "ly-to-musicxml"


def _append_part(root: etree.Element, part: Part) -> None:
    part_elem = etree.SubElement(root, "part", id=part.identifier)
    current_divisions = 1
    has_emitted_clef = False
    for position, measure in enumerate(part.measures):
        measure_elem = etree.SubElement(part_elem, "measure", number=str(measure.number))
        if measure.implicit:
            measure_elem.set("implicit", "yes")
        if measure.left is not None:
            _append_barline(measure_elem, measure.left)
        index = 0
        opening: list[AttributesItem] = []
        opening_directions: list[DirectionItem] = []

        while index < len(measure.items):
            item = measure.items[index]
            if isinstance(item, AttributesItem):
                if item.divisions is not None:
                    current_divisions = item.divisions
                opening.append(item)
                index += 1
                continue
            if isinstance(item, DirectionItem) and item.offset is None:
                opening_directions.append(item)
                index += 1
                continue
            break

        if not has_emitted_clef and not any(a.clef_sign for a in opening) and part.staves == 1:
            opening.append(AttributesItem(clef_sign="G", clef_line=2))
        if position == 0 and part.staves > 1:
            opening.insert(0, AttributesItem(staves=part.staves))

        if opening and _attributes_have_content(opening):
            _append_attributes(measure_elem, opening)
            has_emitted_clef = has_emitted_clef or any(a.clef_sign for a in opening)

        for direction in opening_directions:
            _append_measure_item(measure_elem, direction, current_divisions)

        while index < len(measure.items):
            item = measure.items[index]
            if isinstance(item, AttributesItem):
                merged: list[AttributesItem] = []
                while index < len(measure.items) and isinstance(measure.items[index], AttributesItem):
                    current = measure.items[index]
                    if current.divisions is not None:
                        current_divisions = current.divisions
                    merged.append(current)
                    index += 1
                if _attributes_have_content(merged):
                    _append_attributes(measure_elem, merged)
                    has_emitted_clef = has_emitted_clef or any(a.clef_sign for a in merged)
                continue

            _append_measure_item(measure_elem, item, current_divisions)
            index += 1
        right = measure.right
        if measure.right_barline:
            right = right or BarlineItem()
            if right.style is None:
                right.style = measure.right_barline
        if right is not None:
            right.location = "right"
            _append_barline(measure_elem, right)


def _append_measure_item(measure_elem: etree.Element, item: MeasureItem, divisions: int) -> None:
    if isinstance(item, AttributesItem):
        _append_attributes(measure_elem, [item])
        return
    if isinstance(item, DirectionItem):
        _append_direction(measure_elem, item, divisions)
        return
    if isinstance(item, BackupItem):
        backup = etree.SubElement(measure_elem, "backup")
        duration = etree.SubElement(backup, "duration")
        duration.text = str(int(item.duration * 4 * divisions))
        return
    if isinstance(item, NoteGroupItem):
        _append_note_group(measure_elem, item, divisions)
        return
    if isinstance(item, ForwardItem):
        forward = etree.SubElement(measure_elem, "forward")
        duration = etree.SubElement(forward, "duration")
        duration.text = str(int(item.duration * 4 * divisions))
        if item.voice is not None:
            voice = etree.SubElement(forward, "voice")
            voice.text = str(item.voice)
        return
    if isinstance(item, FiguredBassItem):
        figured = etree.SubElement(measure_elem, "figured-bass")
        if item.parentheses:
            figured.set("parentheses", "yes")
        for figure in item.figures:
            element = etree.SubElement(figured, "figure")
            if figure.prefix:
                etree.SubElement(element, "prefix").text = figure.prefix
            if figure.number is not None:
                etree.SubElement(element, "figure-number").text = str(figure.number)
            if figure.suffix:
                etree.SubElement(element, "suffix").text = figure.suffix
            if figure.extend:
                etree.SubElement(element, "extend", type=figure.extend)
        if item.duration > 0:
            etree.SubElement(figured, "duration").text = str(int(item.duration * 4 * divisions))
        return
    if isinstance(item, BarlineItem):
        _append_barline(measure_elem, item)
        return
    raise TypeError(f"Unsupported measure item: {type(item)!r}")


def _append_attributes(measure_elem: etree.Element, items: list[AttributesItem]) -> None:
    """One ``attributes`` element from several items. A later key, time or clef
    replaces an earlier one for the same staff (None meaning every staff)."""

    divisions = None
    staves = None
    keys: dict[int | None, AttributesItem] = {}
    times: dict[int | None, AttributesItem] = {}
    clefs: dict[int | None, AttributesItem] = {}
    for item in items:
        if item.divisions is not None:
            divisions = item.divisions
        if item.staves is not None:
            staves = item.staves
        if item.key_fifths is not None:
            if item.staff is None:
                keys.clear()
            keys[item.staff] = item
        if item.beats is not None and item.beat_type is not None:
            if item.staff is None:
                times.clear()
            times[item.staff] = item
        if item.clef_sign is not None:
            clefs[item.staff] = item

    attributes = etree.SubElement(measure_elem, "attributes")
    if divisions is not None:
        etree.SubElement(attributes, "divisions").text = str(divisions)
    for staff, item in sorted(keys.items(), key=lambda kv: kv[0] or 0):
        key = etree.SubElement(attributes, "key")
        if staff is not None:
            key.set("number", str(staff))
        etree.SubElement(key, "fifths").text = str(item.key_fifths)
        if item.key_mode:
            etree.SubElement(key, "mode").text = item.key_mode
    for staff, item in sorted(times.items(), key=lambda kv: kv[0] or 0):
        time = etree.SubElement(attributes, "time")
        if staff is not None:
            time.set("number", str(staff))
        etree.SubElement(time, "beats").text = str(item.beats)
        etree.SubElement(time, "beat-type").text = str(item.beat_type)
    if staves is not None:
        etree.SubElement(attributes, "staves").text = str(staves)
    for staff, item in sorted(clefs.items(), key=lambda kv: kv[0] or 0):
        clef = etree.SubElement(attributes, "clef")
        if staff is not None:
            clef.set("number", str(staff))
        etree.SubElement(clef, "sign").text = item.clef_sign
        if item.clef_line is not None:
            etree.SubElement(clef, "line").text = str(item.clef_line)
        if item.clef_octave_change is not None:
            etree.SubElement(clef, "clef-octave-change").text = str(item.clef_octave_change)


def _attributes_have_content(items: list[AttributesItem]) -> bool:
    return any(
        value is not None
        for item in items
        for value in (item.divisions, item.key_fifths, item.beats, item.clef_sign, item.staves)
    )


def _append_direction(measure_elem: etree.Element, item: DirectionItem, divisions: int = 1) -> None:
    if not any([item.words, item.dynamics, item.wedge, item.metronome, item.octave_shift]):
        return
    direction = etree.SubElement(measure_elem, "direction")
    if item.placement:
        direction.set("placement", item.placement)

    if item.words:
        direction_type = etree.SubElement(direction, "direction-type")
        words = etree.SubElement(direction_type, "words")
        words.text = item.words

    if item.dynamics:
        direction_type = etree.SubElement(direction, "direction-type")
        dynamics = etree.SubElement(direction_type, "dynamics")
        for dynamic in item.dynamics:
            etree.SubElement(dynamics, dynamic)

    if item.metronome is not None:
        direction_type = etree.SubElement(direction, "direction-type")
        _append_metronome(direction_type, item.metronome)

    if item.wedge:
        direction_type = etree.SubElement(direction, "direction-type")
        etree.SubElement(direction_type, "wedge", type=item.wedge)

    if item.octave_shift is not None:
        direction_type = etree.SubElement(direction, "direction-type")
        _append_octave_shift(direction_type, item.octave_shift)

    # MusicXML order after the direction types: offset, voice, staff, sound.
    if item.offset:
        offset = etree.SubElement(direction, "offset")
        offset.text = str(int(item.offset * 4 * divisions))
    if item.voice is not None:
        voice = etree.SubElement(direction, "voice")
        voice.text = str(item.voice)
    if item.staff is not None:
        etree.SubElement(direction, "staff").text = str(item.staff)
    if item.metronome is not None and item.metronome.sound_tempo is not None:
        sound = etree.SubElement(direction, "sound")
        sound.set("tempo", f"{item.metronome.sound_tempo:g}")


def _append_metronome(direction_type: etree.Element, metronome_mark: MetronomeMark) -> None:
    metronome = etree.SubElement(direction_type, "metronome")
    beat_unit = etree.SubElement(metronome, "beat-unit")
    beat_unit.text = metronome_mark.beat_unit
    for _ in range(metronome_mark.beat_unit_dots):
        etree.SubElement(metronome, "beat-unit-dot")
    per_minute = etree.SubElement(metronome, "per-minute")
    per_minute.text = metronome_mark.per_minute


def _append_octave_shift(direction_type: etree.Element, octave_shift: OctaveShift) -> None:
    etree.SubElement(
        direction_type,
        "octave-shift",
        type=octave_shift.shift_type,
        size=str(octave_shift.size),
    )


def _append_note_group(measure_elem: etree.Element, item: NoteGroupItem, divisions: int) -> None:
    for index, note in enumerate(item.notes):
        _append_note(measure_elem, note, divisions, is_chord=index > 0)


def _append_note(measure_elem: etree.Element, note: Note, divisions: int, is_chord: bool) -> None:
    note_elem = etree.SubElement(measure_elem, "note")
    if note.grace:
        grace = etree.SubElement(note_elem, "grace")
        if note.grace_slash:
            grace.set("slash", "yes")
    if is_chord:
        etree.SubElement(note_elem, "chord")

    if note.is_rest:
        rest = etree.SubElement(note_elem, "rest")
        if note.measure_rest:
            rest.set("measure", "yes")
    else:
        _append_pitch(note_elem, note.pitch)

    if not note.grace:
        duration = etree.SubElement(note_elem, "duration")
        duration.text = str(int(note.duration * 4 * divisions))

    if note.tie_stop:
        etree.SubElement(note_elem, "tie", type="stop")
    if note.tie_start:
        etree.SubElement(note_elem, "tie", type="start")

    voice = etree.SubElement(note_elem, "voice")
    voice.text = str(note.voice)

    if note.type_name:
        type_elem = etree.SubElement(note_elem, "type")
        type_elem.text = note.type_name

    for _ in range(note.dots):
        etree.SubElement(note_elem, "dot")


    if note.tuplet_actual is not None and note.tuplet_normal is not None:
        time_mod = etree.SubElement(note_elem, "time-modification")
        actual_notes = etree.SubElement(time_mod, "actual-notes")
        actual_notes.text = str(note.tuplet_actual)
        normal_notes = etree.SubElement(time_mod, "normal-notes")
        normal_notes.text = str(note.tuplet_normal)

    if note.stem and not note.is_rest:
        stem = etree.SubElement(note_elem, "stem")
        stem.text = note.stem

    if note.staff is not None:
        etree.SubElement(note_elem, "staff").text = str(note.staff)

    _append_note_notations(note_elem, note)
    for lyric in note.lyrics:
        _append_lyric(note_elem, lyric)


def _append_pitch(note_elem: etree.Element, pitch: Pitch | None) -> None:
    if pitch is None:
        return
    pitch_elem = etree.SubElement(note_elem, "pitch")
    step = etree.SubElement(pitch_elem, "step")
    step.text = pitch.step
    if pitch.alter:
        alter = etree.SubElement(pitch_elem, "alter")
        alter.text = _fraction_to_decimal_string(pitch.alter)
    octave = etree.SubElement(pitch_elem, "octave")
    octave.text = str(pitch.octave)


def _append_note_notations(note_elem: etree.Element, note: Note) -> None:
    needs_notations = any(
        [
            note.tie_start,
            note.tie_stop,
            note.slur_starts,
            note.slur_stops,
            note.articulations,
            note.technicals,
            note.fermata,
            note.breath_mark,
            note.tuplet_starts,
            note.tuplet_stops,
            note.ornaments,
            note.accidental_marks,
        ]
    )
    if not needs_notations:
        return

    notations = etree.SubElement(note_elem, "notations")
    if note.tie_stop:
        etree.SubElement(notations, "tied", type="stop")
    if note.tie_start:
        etree.SubElement(notations, "tied", type="start")
    for number in note.slur_stops:
        etree.SubElement(notations, "slur", type="stop", number=str(number))
    for number in note.slur_starts:
        etree.SubElement(notations, "slur", type="start", number=str(number))
    for number in note.tuplet_stops:
        etree.SubElement(notations, "tuplet", type="stop", number=str(number))
    for number, actual, normal in note.tuplet_starts:
        tuplet = etree.SubElement(notations, "tuplet", type="start", number=str(number))
        # A nested tuplet's own ratio differs from the note's time-modification
        # (the product of every level), so it is written out.
        if (actual, normal) != (note.tuplet_actual, note.tuplet_normal):
            etree.SubElement(etree.SubElement(tuplet, "tuplet-actual"), "tuplet-number").text = str(actual)
            etree.SubElement(etree.SubElement(tuplet, "tuplet-normal"), "tuplet-number").text = str(normal)

    if note.ornaments or note.accidental_marks:
        ornaments = etree.SubElement(notations, "ornaments")
        for name, attributes in note.ornaments:
            etree.SubElement(ornaments, name, **attributes)
        for accidental in note.accidental_marks:
            etree.SubElement(ornaments, "accidental-mark", placement="above").text = accidental

    if note.technicals:
        technical = etree.SubElement(notations, "technical")
        for technical_name in note.technicals:
            etree.SubElement(technical, technical_name)

    if note.articulations or note.breath_mark:
        articulations = etree.SubElement(notations, "articulations")
        for articulation in note.articulations:
            etree.SubElement(articulations, articulation)
        if note.breath_mark:
            etree.SubElement(articulations, "breath-mark")

    if note.fermata:
        fermata = etree.SubElement(notations, "fermata")
        fermata.text = note.fermata_shape


def _append_barline(measure_elem: etree.Element, item: BarlineItem) -> None:
    style = item.style
    if style is None and item.repeat is not None:
        style = "light-heavy" if item.repeat == "backward" else "heavy-light"
    barline = etree.SubElement(measure_elem, "barline", location=item.location)
    if style:
        etree.SubElement(barline, "bar-style").text = style
    if item.ending_type is not None:
        ending = etree.SubElement(barline, "ending", number=item.ending_number or " ", type=item.ending_type)
        if item.ending_text and item.ending_type == "start":
            ending.text = item.ending_text
    if item.repeat is not None:
        repeat = etree.SubElement(barline, "repeat", direction=item.repeat)
        if item.times is not None:
            repeat.set("times", str(item.times))


def _append_lyric(note_elem: etree.Element, lyric) -> None:
    element = etree.SubElement(note_elem, "lyric", number=str(lyric.number))
    if lyric.name:
        element.set("name", lyric.name)
    if lyric.extend_only:
        etree.SubElement(element, "extend", type="stop")
        return
    for index, (text, syllabic) in enumerate(lyric.parts):
        if index > 0:
            etree.SubElement(element, "elision").text = " "
        if syllabic:
            etree.SubElement(element, "syllabic").text = syllabic
        text_elem = etree.SubElement(element, "text")
        text_elem.text = text
        if lyric.language:
            text_elem.set("{http://www.w3.org/XML/1998/namespace}lang", lyric.language)
    if lyric.extend:
        etree.SubElement(element, "extend", type=lyric.extend)


def _fraction_to_decimal_string(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{float(value):g}"