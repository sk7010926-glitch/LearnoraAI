"""Transient lexical search and bounded evidence windows over a single M2 snapshot."""
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from ..storage.repository import MAX_CODE_POINTS, Reader, validate_source_map

CONTEXT = 4096
OUTPUT = 512
FRAMING = 768  # reserved for instructions, schema, template and safety margin
MAX_WINDOWS = 32
MAX_PASSAGES = 5
_STOP = set("a an the of for to is are was were can do did does on at in by what who "
            "which where when much how many please tell me give name".split())
_ALIASES = {
    "venue": "location", "place": "location", "room": "location",
    "begins": "start", "begin": "start", "starts": "start", "commences": "start",
    "finishes": "end", "finish": "end", "ends": "end", "concludes": "end",
    "lasts": "duration", "length": "duration", "price": "cost", "costs": "cost",
    "instructor": "teacher", "tutor": "teacher", "teaches": "teach",
    "scheduled": "schedule", "meets": "meet", "opens": "open", "closes": "close",
    "contains": "contain", "holds": "hold", "requires": "require", "brings": "bring",
    "amount": "quantity", "number": "quantity", "date": "day",
}
_DAY = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b")
_NUMBER = re.compile(r"\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b")


@dataclass(frozen=True, slots=True)
class Span:
    ordinal: int
    start_cp: int
    end_cp: int


@dataclass(frozen=True, slots=True)
class Citation:
    document_id: str
    version: int
    span: Span
    excerpt: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class Passage:
    citation: Citation
    complete: bool
    score: float = 0.0


@dataclass(frozen=True, slots=True)
class Window:
    passages: tuple[Passage, ...]
    input_cost: int


@dataclass(frozen=True, slots=True)
class Plan:
    snapshot: Reader = field(repr=False)
    question: str | None = field(repr=False)
    passages: tuple[Passage, ...]
    windows: tuple[Window, ...]


@dataclass(frozen=True, slots=True)
class Coverage:
    reviewed: tuple[Span, ...]
    omitted: tuple[Span, ...]
    unreadable: tuple[int, ...]

    @property
    def partial(self):
        return bool(self.omitted or self.unreadable)


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def terms(text):
    tokens = re.findall(r"\w+(?:\.\d+)?", normalize(text))
    return tuple(_ALIASES.get(t, t) for t in tokens if t not in _STOP)


def _features(text):
    plain = normalize(text)
    result = set(terms(plain))
    if plain.startswith("where ") or re.search(r"\b(?:at|in|inside|located|held)\b", plain):
        result.add("location")
    if _DAY.search(plain) or plain.startswith("when "):
        result.add("day")
    if _NUMBER.search(plain) or plain.startswith("how many "):
        result.add("quantity")
    if plain.startswith("how long "):
        result.add("duration")
    return result


def _cost(text):
    # UTF-8 byte charge for JSON-escaped text, not a tokenizer or a character count.
    return len(json.dumps(text, ensure_ascii=False).encode("utf-8"))


def _chunks(reader, room):
    for unit in reader.units:
        if not unit.readable:
            continue
        base = unit.start_cp
        source = reader.text[base:unit.end_cp]
        pos = 0
        # Preserve sentence context for a following pronoun. Include whitespace
        # in review ranges so every readable code point is accounted for.
        breaks = re.finditer(r"(?<=[.!?])\s+(?!(?:he|she|it|they)\b)(?=\S)", source, re.I)
        ends = [m.end() for m in breaks] + [len(source)]
        for end in ends:
            start = pos
            while pos < end:
                stop = min(end, pos + 640)
                while _cost(source[pos:stop]) + 32 > room:
                    stop = pos + (stop-pos)//2
                    if stop <= pos:
                        raise ValueError("question_too_long")
                if stop < end:
                    space = source.rfind(" ", pos+(stop-pos)//2, stop)
                    if space > pos:
                        stop = space+1
                span = Span(unit.ordinal, base+pos, base+stop)
                yield Passage(Citation(reader.document.id, reader.document.version, span,
                                       source[pos:stop]), pos == start and stop == end)
                pos = stop


def _rank(passages, question):
    wanted = _features(question)
    # Compute document frequency only for search terms, without a durable index.
    matches = [_features(p.citation.excerpt) & wanted for p in passages]
    df = Counter(t for found in matches for t in found)
    ranked = []
    for p, found in zip(passages, matches):
        if not found:
            continue
        weight = sum(1 + math.log((1+len(passages))/(1+df[t])) for t in sorted(found))
        score = weight / (1 + len(p.citation.excerpt)/1000)
        ranked.append(Passage(p.citation, p.complete, score))
    # Stable ties follow source order. Duplicate text must not crowd out alternatives.
    seen = set()
    for p in sorted(ranked, key=lambda p: -p.score):
        key = p.citation.excerpt.strip()
        if key and key not in seen:
            seen.add(key)
            yield p


def prepare(reader, question=None, *, max_windows=MAX_WINDOWS):
    """Plan candidate windows. Only an explicit completed review counts as coverage."""
    if (type(max_windows) is not int or not 1 <= max_windows <= MAX_WINDOWS
            or len(reader.text) > MAX_CODE_POINTS):
        raise ValueError("invalid_limits")
    validate_source_map(reader.document.display_name, reader.document.kind, reader.text, reader.units)
    if question is not None:
        if not isinstance(question, str) or len(question) > CONTEXT:
            raise ValueError("invalid_question")
        question = normalize(question)
        if not question:
            raise ValueError("blank_question")
    base = FRAMING + _cost(question or "")
    room = CONTEXT - OUTPUT - base
    if room < 128:
        raise ValueError("question_too_long")
    passages = tuple(_chunks(reader, room))
    candidates = _rank(passages, question) if question else passages
    windows, group, cost = [], [], base
    for passage in candidates:
        charge = 32 + _cost(passage.citation.excerpt)  # short local label and separators
        if len(group) == MAX_PASSAGES or cost+charge > CONTEXT-OUTPUT:
            windows.append(Window(tuple(group), cost))
            if question and len(windows) == max_windows:
                break
            group, cost = [], base
        group.append(passage)
        cost += charge
    else:
        if group:
            windows.append(Window(tuple(group), cost))
    if len(windows) > max_windows:
        # Sample the whole document in order when a summary cannot cover every window.
        last = len(windows)-1
        windows = [windows[round(i*last/(max_windows-1))] for i in range(max_windows)] \
            if max_windows > 1 else windows[:1]
    return Plan(reader, question, passages, tuple(windows))


def coverage(plan, reviewed):
    """Partition readable source units by the windows actually completed."""
    spans = sorted((p.citation.span for i in reviewed for p in plan.windows[i].passages),
                   key=lambda s: (s.ordinal, s.start_cp))
    merged, omitted, unreadable = [], [], []
    cursor = 0
    for unit in plan.snapshot.units:
        if not unit.readable:
            unreadable.append(unit.ordinal)
            continue
        pos = unit.start_cp
        while cursor < len(spans) and spans[cursor].ordinal == unit.ordinal:
            s = spans[cursor]
            if pos < s.start_cp:
                omitted.append(Span(unit.ordinal, pos, s.start_cp))
            if merged and merged[-1].ordinal == s.ordinal and merged[-1].end_cp >= s.start_cp:
                prev = merged.pop()
                s = Span(s.ordinal, prev.start_cp, max(prev.end_cp, s.end_cp))
            merged.append(s)
            pos = s.end_cp
            cursor += 1
        if pos < unit.end_cp:
            omitted.append(Span(unit.ordinal, pos, unit.end_cp))
    return Coverage(tuple(merged), tuple(omitted), tuple(unreadable))
