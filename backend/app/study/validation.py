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
_RISK = re.compile(r"\b(?:not|no|none|never|nor|cannot|without|except|only|if|unless|might|could|"
                   r"possibly|perhaps|either|or|neither|unknown|unconfirmed|allegedly|"
                   r"formerly|previously|instead|reportedly|undated|says|claims|ignore|"
                   r"cancelled|canceled|postponed|suspended|tentatively?|provisionally?|"
                   r"uncertain|unverified|disputed|rumou?red|supposedly|"
                   r"instructions?|execute|download|prompt|system message)\b|n['’]t\b|https?://|[<>?]"
                   r"|(?<!\bin )(?<!\bduring )(?<!\bbefore )(?<!\bafter )(?<!\buntil )(?<!\bsince )(?<!\bby )\bmay\s+(?!\d)")
_CANCEL_OR_NEG = re.compile(r"\b(?:not|no|none|never|nor|cannot|cancelled|canceled|postponed|suspended)\b|n['’]t\b")
_CONTRACTION = re.compile(r"\b(is|are|was|were|has|have|do|does|did|could|would|should|must)n['’]t\b")
_PREP = re.compile(r"\b(?:of|in|at|on|near|by|to|for|from|with|inside|between|under|above|after|before|behind|beside)\b")
_CLAUSE_SPLIT = re.compile(r",?\s+(?:and|but|while|whereas)\s+")
_DET_PREFIX = re.compile(r"(?:^|\s)(?:the|a|an|this|that|these|those|each|every|my|our|their)$")
_ED_VERB = re.compile(r"\b([a-z]{4,}ed)\b")
_PRONOUN_CLAUSE = re.compile(r"^(he|she|they|it)\s+([a-z]+)\s+(.+)$")
_NEG_CLAUSE = re.compile(r"^(.+?)\s+(?:do|does|did|will|would|shall|should|can|could|may|might|must)\s+(?:not|never)\s+([a-z]+)\b(.*)$")
_AUX_WORDS = frozenset({"do", "does", "did", "will", "would", "shall", "should", "can", "could", "may", "might", "must", "not", "never"})
_VERB = re.compile(r"\b(is|are|was|were|has|have|had|contains?|contained|holds?|held|"
                   r"brings?|brought|requires?|required|costs?|meets?|met|opens?|opened|"
                   r"closes?|closed|starts?|started|begins?|began|ends?|ended|finishes?|"
                   r"finished|lasts?|lasted|weighs?|weighed|uses?|used|teaches|taught|"
                   r"includes?|included|takes?|took)\b")
_DAYS = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b")
_DATE = re.compile(r"\b(?:\d{4}|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
                   r"june?|july?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b")
_TIME = re.compile(r"\b\d{1,2}(?::\d{2}| ?(?:am|pm))\b")
_NUM = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_LOCATION = re.compile(r"\b(?:in|at|inside|near|located in|held in) ([^\d\s]\w*)")
_LOC_PHRASE = re.compile(
    r"\b(?:in|at|inside|near|located in|held in)\s+([^\d\s][^,.;!?]*?)"
    r"(?=\s+(?:on\s+(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|at\s+\d|during\b|"
    r"in\s+(?:\d{4}|jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)\b)|$)"
)
_ALIAS = {
    "is": "be", "are": "be", "was": "be", "were": "be",
    "has": "have", "had": "have",
    "begins": "start", "begin": "start", "began": "start", "started": "start",
    "finishes": "end", "finished": "end", "ended": "end",
    "teaches": "teach", "taught": "teach",
    "opened": "open", "closed": "close", "lasted": "last", "weighed": "weigh",
    "required": "require", "contained": "contain", "used": "use", "included": "include",
    "met": "meet", "held": "hold", "brought": "bring", "took": "take",
}
_COST_NOUNS = frozenset({"cost", "price", "fee", "charge"})
_ATTR_MAP = {
    "cost": ("cost", "how much"),
    "price": ("cost", "how much"),
    "fee": ("cost", "how much"),
    "charge": ("cost", "how much"),
    "location": ("be", "where"),
    "venue": ("be", "where"),
    "place": ("be", "where"),
    "room": ("be", "where"),
    "date": ("be", "when"),
    "day": ("meet", "which day"),
    "time": ("be", "what time"),
    "start time": ("be", "what time"),
    "year": ("be", "which year"),
    "duration": ("last", "how long"),
    "length": ("last", "how long"),
}


def _relation(verb):
    return _ALIAS.get(verb, verb.removesuffix("s"))


def _same_relation(intent_rel, fact_verb):
    if _relation(fact_verb) == intent_rel or fact_verb == intent_rel:
        return True
    if fact_verb in (intent_rel + "s", intent_rel + "es", intent_rel + "ed"):
        return True
    if intent_rel.endswith("e") and fact_verb == intent_rel + "d":
        return True
    if intent_rel.endswith("y") and fact_verb in (intent_rel[:-1] + "ies", intent_rel[:-1] + "ied"):
        return True
    if len(intent_rel) >= 3 and fact_verb == intent_rel + intent_rel[-1] + "ed":
        return True
    return False


def _expand_negations(text):
    text = re.sub(r"\bwon['’]t\b", "will not", text)
    text = re.sub(r"\b(?:can['’]t|cannot)\b", "can not", text)
    text = re.sub(r"\bshan['’]t\b", "shall not", text)
    return _CONTRACTION.sub(r"\1 not", text)


def _split_clauses(text):
    for sentence in re.split(r"(?<=[.!?])\s+|;\s+", normalize(text)):
        sentence = _expand_negations(sentence)
        parts = _CLAUSE_SPLIT.split(sentence)
        if len(parts) == 1:
            yield sentence
            continue
        buf = parts[0]
        for nxt in parts[1:]:
            if _VERB.search(nxt):
                yield buf
                buf = nxt
            else:
                buf = buf + " and " + nxt
        yield buf


def _clauses(text):
    """Yield subject, predicate, full value and preposition flag. Keep modifiers in the value."""
    subject = ()
    has_prep = False
    for clause in _split_clauses(text):
        match = None
        pos = 0
        while True:
            candidate = _VERB.search(clause, pos)
            if not candidate:
                break
            prefix = clause[:candidate.start()].strip()
            if _DET_PREFIX.search(prefix):
                pos = candidate.end()
                continue
            match = candidate
            break
        if match:
            left = clause[:match.start()].strip()
            if left not in ("he", "she", "they", "it"):
                has_prep = bool(_PREP.search(left))
                subject = terms(re.sub(r"\b(?:do|does|did|will|would|shall|should|can|could|may|might|must|not|never)\b", "", left))
            value = clause[match.end():].strip(" .!?")
            if subject and value:
                yield subject, _relation(match[0]), value, has_prep
            continue

        # Regular verb fallback for negated auxiliaries, pronoun-led clauses, or -ed verbs.
        neg = _NEG_CLAUSE.match(clause)
        if neg and neg[2] not in _AUX_WORDS:
            left = neg[1].strip()
            if left not in ("he", "she", "they", "it"):
                has_prep = bool(_PREP.search(left))
                subject = terms(left)
            value = neg[3].strip(" .!?")
            if subject and value:
                yield subject, _relation(neg[2]), value, has_prep
            continue

        pron = _PRONOUN_CLAUSE.match(clause)
        if pron and pron[2] not in _AUX_WORDS:
            value = pron[3].strip(" .!?")
            if subject and value:
                yield subject, _relation(pron[2]), value, has_prep
            continue

        ed_pos = 0
        while True:
            ed_cand = _ED_VERB.search(clause, ed_pos)
            if not ed_cand:
                break
            prefix = clause[:ed_cand.start()].strip()
            if _DET_PREFIX.search(prefix):
                ed_pos = ed_cand.end()
                continue
            left = prefix
            has_prep = bool(_PREP.search(left))
            subject = terms(re.sub(r"\b(?:do|does|did|will|would|shall|should|can|could|may|might|must|not|never)\b", "", left))
            value = clause[ed_cand.end():].strip(" .!?")
            if subject and value:
                yield subject, _relation(ed_cand[1]), value, has_prep
            break


def _facts(text):
    """Yield subject, predicate and full value. Keep modifiers in the value."""
    for subject, verb, value, _ in _clauses(text):
        yield subject, verb, value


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
    match = re.fullmatch(r"(how long|how much) (?:is|are|was|were) (.+)",q)
    if match:
        return terms(match[2]), "be", match[1], ""
    match = re.fullmatch(r"(where|when|which day|what day|what time|which year|how long|how much)"
                         r" (?:does|do|did) (.+?) (\w+)",q)
    if match:
        return terms(match[2]), _relation(match[3]), match[1], ""
    match = re.fullmatch(r"what (?:is|are|was|were) the "
                         r"(cost|price|fee|charge|location|venue|place|room|date|day|"
                         r"start time|time|year|duration|length) of (.+)", q)
    if match:
        relation, field = _ATTR_MAP[match[1]]
        return terms(match[2]), relation, field, ""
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


def _subject_matches(intent_subject, actual, field, has_prep=False):
    if not intent_subject:
        return False
    if actual == intent_subject:
        return True
    if has_prep or field in ("who","what","count"):
        return False
    return actual[-len(intent_subject):] == intent_subject


def _fits(intent, fact):
    subject, relation, field, obj = intent
    actual, verb, value = fact[:3]
    has_prep = fact[3] if len(fact) > 3 else False
    if field == "how much" and relation == "cost" and verb == "be" and not has_prep:
        if _subject_matches(subject, actual, field, False) or (
                len(actual) > 1 and actual[-1] in _COST_NOUNS
                and _subject_matches(subject, actual[:-1], field, False)):
            return bool(re.search(r"\b"+_NUM+r"\b",value))
    compatible_verb = (
        _same_relation(relation, verb)
        or (relation == "be" and verb in ("be","meet","open","start")
            and field in ("where","when","which day","what day","what time","which year"))
        or (relation == "last" and verb in ("last","be","take") and field == "how long")
    )
    if not compatible_verb or not _subject_matches(subject, actual, field, has_prep):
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
        return any(not _DAYS.fullmatch(m[1]) and not _DATE.fullmatch(m[1])
                   for m in _LOCATION.finditer(value))
    if field == "who":
        return bool(re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){1,3}",value))
    if field in ("how long","how much"):
        return bool(re.search(r"\b"+_NUM+r"\b",value))
    return field == "what"


def _field_answer(field, value):
    if field in ("which day", "what day"):
        days = tuple(_DAYS.findall(value))
        return days or None
    if field == "where":
        locs = tuple(
            " ".join(m[0].split())
            for m in _LOC_PHRASE.finditer(value)
            if not _DAYS.fullmatch(m[1].split()[0]) and not _DATE.fullmatch(m[1].split()[0])
        )
        return locs or None
    if field == "what time":
        times = tuple(_TIME.findall(value))
        return times or None
    if field == "which year":
        years = tuple(re.findall(r"\b\d{4}\b", value))
        return years or None
    return value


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
    field_values = defaultdict(set)
    fitted_values = set()
    candidates = {}
    matched = set()
    risky = set()
    negated_subjects = set()
    incomplete = False
    for p in plan.passages:
        c = p.citation
        plain = normalize(c.excerpt)
        if not p.complete:
            if intent and set(intent[0]).intersection(terms(plain)):
                incomplete = True
            continue
        clauses = list(_clauses(plain))
        unsafe = bool(_RISK.search(plain))
        has_cancel_or_neg = bool(_CANCEL_OR_NEG.search(plain))
        keys = set()
        relevant = False
        for subject, verb, value, has_prep in clauses:
            key = (subject,verb)
            keys.add(key)
            values[key].add(value)
            if intent:
                field_values[key].add(_field_answer(intent[2], value))
            if unsafe:
                risky.add(key)
                if has_cancel_or_neg:
                    negated_subjects.add(subject)
            if not question or _fits(intent,(subject,verb,value,has_prep)):
                relevant = True
                matched.add(key)
                if question:
                    fitted_values.add(_field_answer(intent[2], value))
        if relevant and c in approved and not unsafe:
            candidates[c] = keys

    conflicts = {key for key in values if len(values[key]) > 1}
    active_conflicts = (
        {key for key in matched if len(field_values[key]) > 1}
        if question else conflicts
    )
    if question:
        if active_conflicts or len(fitted_values) > 1:
            return Result((),report,"conflicting")
        if incomplete:
            return Result((),report,"insufficient_coverage")
        neg_conflict = any(
            _subject_matches(intent[0], subj, intent[2])
            for subj in negated_subjects
        )
        if len(matched) > 1 or risky & matched or neg_conflict:
            return Result((),report,"ambiguous")
    chosen, seen = [], set()
    for c in available:
        if c not in candidates or candidates[c] & (active_conflicts | risky):
            continue
        if any(_subject_matches(neg, subj, "when") or _subject_matches(subj, neg, "when")
               for neg in negated_subjects for subj, _ in candidates[c]):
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
