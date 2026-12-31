"""Typed access to the records written by ``lily/record-events.ily``.

The recorder writes one JSON object per line. This module groups them by book and
score and converts moments, pitches and durations to exact Python values. It does
not interpret the music; ``timeline.py`` does.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable


def fraction(value: Any) -> Fraction:
    """A recorder number: an integer, or an exact fraction written as ``"n/d"``."""

    if value is None or value is False:
        return Fraction(0)
    return Fraction(str(value))


@dataclass(frozen=True, slots=True)
class Moment:
    main: Fraction
    grace: Fraction

    @classmethod
    def of(cls, value: Any) -> "Moment":
        if not isinstance(value, dict):
            return cls(Fraction(0), Fraction(0))
        return cls(fraction(value.get("main")), fraction(value.get("grace")))

    @property
    def is_grace(self) -> bool:
        return self.grace != 0

    def key(self) -> tuple[Fraction, Fraction]:
        return (self.main, self.grace)


@dataclass(frozen=True, slots=True)
class Context:
    number: int
    type: str
    id: str
    parent: int | None
    staff: int | None
    start: Fraction

    @property
    def label(self) -> str:
        name = self.id if self.id and self.id != "\\new" else ""
        return f"{self.type} {name!r}" if name else self.type


@dataclass(slots=True)
class Record:
    """An ``event`` or ``property`` record."""

    rec: str
    kind: str
    moment: Moment
    bar: int | None
    pos: Moment
    ctx: int
    staff: int | None
    props: dict[str, Any]
    origin: dict[str, Any] | None
    flag_stroke: str | None
    index: int
    stem: int | None = None

    @property
    def duration(self) -> Fraction:
        duration = self.props.get("duration")
        return fraction(duration.get("length")) if isinstance(duration, dict) else Fraction(0)


@dataclass(slots=True)
class InventoryItem:
    kind: str
    origin: dict[str, Any] | None

    def origin_key(self) -> tuple | None:
        o = self.origin
        return (o.get("file"), o.get("line"), o.get("column")) if o else None


@dataclass(slots=True)
class ScoreRecords:
    number: int
    book: int
    score_in_book: int
    header: dict[str, Any]
    outputs: list[str] = field(default_factory=list)  # output definitions: "layout", "midi"
    inventory: list[InventoryItem] = field(default_factory=list)
    contexts: dict[int, Context] = field(default_factory=dict)
    context_end: dict[int, Fraction] = field(default_factory=dict)
    events: list[Record] = field(default_factory=list)
    properties: list[Record] = field(default_factory=list)

    @property
    def end(self) -> Fraction:
        return max(self.context_end.values(), default=Fraction(0))


@dataclass(slots=True)
class BookRecords:
    number: int
    header: dict[str, Any]
    scores: list[ScoreRecords] = field(default_factory=list)


def _header(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def parse_records(lines: Iterable[str]) -> list[BookRecords]:
    books: list[BookRecords] = []
    current: ScoreRecords | None = None
    for index, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        raw = json.loads(line)
        rec = raw.get("rec")
        if rec == "book-start":
            books.append(BookRecords(number=int(raw["book"]), header=_header(raw.get("header"))))
            continue
        if rec == "score-start":
            if not books or books[-1].number != int(raw["book"]):
                books.append(BookRecords(number=int(raw["book"]), header={}))
            current = ScoreRecords(
                number=int(raw["score"]),
                book=int(raw["book"]),
                score_in_book=int(raw.get("score-in-book") or len(books[-1].scores) + 1),
                header=_header(raw.get("header")),
                outputs=[str(o) for o in raw.get("outputs") or [] if isinstance(o, str)],
            )
            books[-1].scores.append(current)
            continue
        if current is None:
            continue
        if rec == "score-end":
            current = None
        elif rec == "tree":
            current.inventory = [InventoryItem(kind=i["kind"], origin=i.get("origin") or None) for i in raw.get("items", [])]
        elif rec == "context-start":
            ctx = raw["context"]
            parent = raw.get("parent") or {}
            current.contexts[int(ctx["n"])] = Context(
                number=int(ctx["n"]),
                type=str(ctx["type"]),
                id=str(ctx.get("id") or ""),
                parent=int(parent["n"]) if parent.get("n") is not None else None,
                staff=int(raw["staff"]) if isinstance(raw.get("staff"), int) else None,
                start=Moment.of(raw.get("moment")).main,
            )
        elif rec == "context-end":
            current.context_end[int(raw["context"]["n"])] = Moment.of(raw.get("moment")).main
        elif rec in ("event", "property"):
            props = raw.get("props") if rec == "event" else {"value": raw.get("value")}
            record = Record(
                rec=rec,
                kind=str(raw.get("kind") if rec == "event" else raw.get("name")),
                moment=Moment.of(raw.get("moment")),
                bar=raw.get("bar") if isinstance(raw.get("bar"), int) else None,
                pos=Moment.of(raw.get("pos")),
                ctx=int(raw["ctx"]),
                staff=int(raw["staff"]) if isinstance(raw.get("staff"), int) else None,
                props=props if isinstance(props, dict) else {},
                origin=raw.get("origin") or None,
                flag_stroke=raw.get("flag-stroke") or None,
                index=index,
                stem=raw.get("stem") if isinstance(raw.get("stem"), int) and not isinstance(raw.get("stem"), bool) else None,
            )
            (current.events if rec == "event" else current.properties).append(record)
    return books


def read_records(path: str | Path) -> list[BookRecords]:
    with Path(path).open(encoding="utf-8") as handle:
        return parse_records(handle)
