"""Conservative checks for short, explicit English statements. No generated prose."""
import re
from collections import defaultdict
from dataclasses import dataclass

from .retrieval import Citation, Coverage, Span, coverage, normalize, terms


@dataclass(frozen=True, slots=True)
class Result:
    points: tuple[Citation, ...]
    coverage: Coverage
    reason: str | None = None

    @property
    def outcome(self):
        return "supported" if self.points else "uncertain"


def valid_citation(reader, citation):
    """Check provenance against the supplied current M2 snapshot, not topic similarity."""
    if not isinstance(citation, Citation) or not isinstance(citation.span, Span):
        return False
    s = citation.span
    if (citation.document_id != reader.document.id or citation.version != reader.document.version
            or any(type(i) is not int for i in (citation.version, s.ordinal, s.start_cp, s.end_cp))
            or not 1 <= s.ordinal <= len(reader.units) or not isinstance(citation.excerpt, str)):
        return False
    unit = reader.units[s.ordinal-1]
    return (unit.readable and unit.ordinal == s.ordinal
            and unit.start_cp <= s.start_cp < s.end_cp <= unit.end_cp
            and reader.text[s.start_cp:s.end_cp] == citation.excerpt
            and bool(citation.excerpt.strip()))


def supports_claim(plan, current, reviewed, citation, claim):
    """Verify an extractive point, never accept rewritten values or missing qualifiers."""
    if not (valid_citation(current, citation) and isinstance(claim, str)
            and citation.excerpt.strip() == claim.strip()):
        return False
    return bool(evaluate(plan, current, reviewed, selected=[citation]).points)


# Do not infer a positive or unconditional fact from context that needs interpretation.
_RISK = re.compile(r"\b(?:not|no|none|never|without|except|only|if|unless|might|could|"
                   r"possibly|perhaps|either|or|neither|unknown|unconfirmed|allegedly|"
                   r"formerly|previously|instead|reportedly|undated|says|claims|ignore|"
                   r"instructions?|execute|download|prompt|system message)\b|n['’]t\b|https?://|[<>?]"
                   r"|\bmay\s+(?!\d)")
_VERB = re.compile(r"\b(is|are|was|were|has|have|contains?|holds?|brings?|requires?|"
                   r"costs?|meets?|opens?|closes?|starts?|begins?|ends?|finishes?|"
                   r"lasts?|weighs?|uses?|teaches|includes?|takes?)\b")
_DAYS = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b")
_DATE = re.compile(r"\b(?:\d{4}|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
                   r"june?|july?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b")
_TIME = re.compile(r"\b\d{1,2}(?::\d{2}| ?(?:am|pm))\b")
_NUM = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_LOCATION = re.compile(r"\b(?:in|at|inside|near|located in|held in) ([^\d\s]\w*)")
_ALIAS = {"is":"be", "are":"be", "was":"be", "were":"be", "has":"have",
          "begins":"start", "begin":"start", "finishes":"end", "teaches":"teach"}


def _relation(verb):
    return _ALIAS.get(verb,verb.removesuffix("s"))


def _facts(text):
    """Yield subject, predicate and full value. Keep modifiers in the value."""
    subject = ()
    for clause in re.split(r"(?<=[.!?])\s+", normalize(text)):
        match = _VERB.search(clause)
        if not match:
            continue
        left = clause[:match.start()].strip()
        if left not in ("he","she","they","it"):
            subject = terms(re.sub(r"\b(?:does|did|not|never|may|might|could)\b","",left))
        value = clause[match.end():].strip(" .!?")
        if subject and value:
            yield subject, _relation(match[0]), value


def _intent(question):
    q = question.rstrip("?").strip()
    if _RISK.search(q):
        return None
    if q.startswith("how many "):
        match = re.fullmatch(r"how many (\w+) (?:does|do|did) (.+?) (\w+)",q)
        if match:
            return terms(match[2]), _relation(match[3]), "count", match[1]
        match = re.fullmatch(r"how many (\w+) (?:are|were) in (.+)",q)
        if match:
            return terms(match[2]), "contain", "count", match[1]
        return None
    match = re.fullmatch(r"(where|when|which day|what day|what time|which year|how long|how much)"
                         r" (?:does|do|did) (.+?) (\w+)",q)
    if match:
        return terms(match[2]), _relation(match[3]), match[1], ""
    match = re.fullmatch(r"(who|what|where|when|which day|what day|what time|which year)"
                         r" (?:is|are|was|were) (.+)",q)
    if match:
        rest = match[2].removesuffix(" held").removesuffix(" located")
        relation = "meet" if match[1] in ("which day","what day") else "be"
        return terms(rest), relation, match[1], ""
    match = re.fullmatch(r"(?:name|identify|give me) (.+)",q)
    if match:
        return terms(match[1]), "be", "what", ""
    match = re.fullmatch(r"what (?:does|do|did) (.+?) (\w+)",q)
    if match:
        return terms(match[1]), _relation(match[2]), "what", ""
    return None


def _fits(intent, fact):
    subject, relation, field, obj = intent
    actual, verb, value = fact
    if not subject or verb != relation:
        return False
    # Allow a short subject to match a named event, but never reverse roles.
    if actual != subject and (field in ("who","what","count")
                              or actual[-len(subject):] != subject):
        return False
    if field == "count":
        return bool(re.fullmatch(_NUM+r"\s+"+re.escape(obj), value))
    if field in ("which day","what day"):
        return len(_DAYS.findall(value)) == 1
    if field == "when":
        return bool(_DAYS.search(value) or _TIME.search(value) or _DATE.search(value))
    if field == "what time":
        return bool(_TIME.search(value))
    if field == "which year":
        return bool(re.search(r"\b\d{4}\b",value))
    if field == "where":
        place = _LOCATION.search(value)
        return bool(place and not _DAYS.fullmatch(place[1]) and not _DATE.fullmatch(place[1]))
    if field == "who":
        return bool(re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){1,3}",value))
    if field in ("how long","how much"):
        return bool(re.search(r"\b"+_NUM+r"\b",value))
    return field == "what"


def evaluate(plan, current, reviewed, *, selected=None):
    """Validate completed windows against a fresh snapshot. Never accept arbitrary output text.

    With no controlled selection, consider all reviewed passages. An explicit
    empty selection means abstention. Search-only hits never become citations.
    """
    done = set(reviewed)
    if any(type(i) is not int or not 0 <= i < len(plan.windows) for i in done):
        raise ValueError("invalid_window")
    report = coverage(plan, done)
    if current != plan.snapshot:
        return Result((),report,"stale_document")
    available = [p.citation for i in sorted(done) for p in plan.windows[i].passages]
    approved = set(available)
    if selected is not None:
        approved = {c for c in selected if valid_citation(current,c) and c in approved}
    question = plan.question
    intent = _intent(question) if question else None
    if question and not intent:
        return Result((),report,"missing_evidence")

    # Inspect every source window for competing values even when the caller
    # selected a single quote. This scan does not count as completed coverage.
    values = defaultdict(set)
    candidates = {}
    matched = set()
    risky = set()
    incomplete = False
    for p in plan.passages:
        c = p.citation
        plain = normalize(c.excerpt)
        if not p.complete:
            if intent and set(intent[0]).intersection(terms(plain)):
                incomplete = True
            continue
        facts = list(_facts(plain))
        unsafe = bool(_RISK.search(plain))
        keys = set()
        relevant = False
        for subject, verb, value in facts:
            key = (subject,verb)
            keys.add(key)
            values[key].add(value)
            if unsafe:
                risky.add(key)
            if not question or _fits(intent,(subject,verb,value)):
                relevant = True
                matched.add(key)
        if relevant and c in approved and not unsafe:
            candidates[c] = keys

    conflicts = {key for key in values if len(values[key]) > 1}
    if question:
        if conflicts & matched:
            return Result((),report,"conflicting")
        if incomplete:
            return Result((),report,"insufficient_coverage")
        if len(matched) > 1 or risky & matched:
            return Result((),report,"ambiguous")
    chosen, seen = [], set()
    for c in available:
        if c not in candidates or candidates[c] & (conflicts | risky):
            continue
        if not valid_citation(current,c) or c.excerpt.strip() in seen:
            continue
        seen.add(c.excerpt.strip())
        chosen.append(c)
        if question:
            break
    if chosen:
        if not question and len(chosen) > 5:
            # Spread summary extracts across distinct source positions.
            chosen = [chosen[round(i*(len(chosen)-1)/4)] for i in range(5)]
        return Result(tuple(chosen),report)
    reason = "insufficient_coverage" if report.omitted and matched else "missing_evidence"
    return Result((),report,reason)
