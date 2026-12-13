# M6 evidence retrieval and validation

## Baseline before implementation

13 December 2026 · Existing Windows Python 3.13.7 environment. Git master has no commits. Existing untracked entries were .gitignore, AGENTS.md, backend/, docs/ and scripts/. No study package, evidence tests or M6 report existed. Reuse the [M2 source contract](database-design.md), [M3 extraction](m3-extraction-review.md), [SRS rubric](requirements.md) and [prior failure analysis](ai-reliability-results.md). No model calls.

| File | Pre-change SHA-256 |
| --- | --- |
| backend/app/storage/repository.py | 38DCD72CA027A3EA62439454844F313AA29A8E8BC4525121CDFDA2315E524138 |
| backend/app/documents/extract.py | D9F4B1205CAF4C214EFBE6F149AB8392EC0917D6842DAE33B083FA0231D19D48 |
| docs/progress.md | 5648E448A0CBF3516C01BDFD5186093637D2E95A34902B83335720B9BFE2EB4B |
| backend/requirements.txt | F531F35373673C4C49DE41BE2DF432B28A73548BFEEA89075DC46292DC286236 |
| docs/requirements.md | F264375769C21CFEACA09C8809A633D0FAD26C877381A2AA68DD9AC958969C60 |

## Evaluation plan

Use only synthetic documents. Freeze the deterministic implementation after development checks, then construct a separate fresh holdout. Do not tune to that holdout. Report top-one and top-five retrieval by expected source, exact cited answer support, false refusals among answerable questions, unsupported-case abstention and conflict outcomes separately. Preserve original key facts and count abstentions as misses. Repeat the fixed original set twice. Measure elapsed preparation plus validation and peak traced Python allocations separately. Keep these component observations distinct from independent human scoring and future live model evaluation.

## Implementation and fixes completed

Preserved the existing [retrieval module](../backend/app/study/retrieval.py) (219 lines, unmodified) and the existing [evidence selection prompt](../backend/prompts/evidence-selection.md). Kept the structure of the [validation module](../backend/app/study/validation.py) and fixed verified defects discovered during development adversarial checks before freezing the code:

- **Negation contractions and cross-verb cancellations:** Expanded negative contractions (`doesn't`, `isn't`, `cannot`, `can't`, `won't`, etc.) and stripped modal/auxiliary tokens in clause parsing (`_clauses`). Added `_CANCEL_OR_NEG` tracking so negated or cancelled statements block conflicting claims across Q&A and summaries even when the predicate verb differs (`meets` vs `was cancelled` or `isn't`).
- **Prepositional subject reversal guard:** Restricted suffix-only subject matching in `_subject_matches` when the clause subject contains a relational preposition (`of`, `in`, `near`, etc.), preventing `"The lab near the library opens on Monday."` from falsely matching `"library"`.
- **Multi-clause isolation:** Split coordinating clauses containing verbs (`_split_clauses`) so attributes from one clause do not leak into another (e.g., `"The seminar is on Monday, and the workshop is in Pine Hall."`).
- **Date vs hedge disambiguation and location scanning:** Excluded preposition-preceded month names (`in May`, `before May`, etc.) from the modal `"may"` hedge rule in `_RISK`, and used `_LOCATION.finditer` so `"in May at Elm Hall"` still resolves `"at Elm Hall"`.
- **General paraphrase patterns:** Added `"how long/how much is/are/was/were X"` in `_intent` and compatible schedule/location verb handling (`be`/`meet`/`open`/`start`) in `_fits`.

Both `retrieval.py` and `validation.py` were frozen before constructing and evaluating the fresh unseen holdout in [the M6 test suite](../backend/tests/test_evidence.py).

## Synthetic evaluation results

All metrics below are deterministic, model-free component observations on synthetic English text and `Reader` snapshots. Citation validity requires resolving to the selected document's readable unit with exact code-point bounds and verbatim excerpt match. Factual support requires matching the expected source ordinal and key answer without dropped qualifiers or unresolved conflicts.

| Suite | Answerable top-1 | Answerable top-5 | Citation validity (emitted) | Factual support | False rejections | Unsupported abstention | Conflicts detected |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original Q&A run 1 | 10/10 | 10/10 | 10/10 | 10/10 | 0/10 | 5/5 | — |
| Original Q&A run 2 | 10/10 | 10/10 | 10/10 | 10/10 | 0/10 | 5/5 | — |
| Original summaries (runs 1 & 2) | — | — | 6/6 | 6/6 (3/3 PDF, 3/3 TXT) | — | — | 0 leaked |
| Development transfer (seen reference) | 8/8 | 8/8 | 7/7 | 7/8 | 1/8 | 4/4 | 1/1 (`conflicting`) |
| Prior PoC blind set (reference) | 5/5 | 5/5 | 5/5 | 5/5 | 0/5 | 3/3 | 1/1 (`conflicting`) |
| **Fresh unseen holdout (post-freeze)** | **8/8** | **8/8** | **6/6** | **6/8** | **2/8** | **9/9** | **2/2 (`conflicting`)** |

- **Fresh unseen holdout details (never tuned to):** Constructed two new synthetic fixtures (`botany.pdf` with 5 pages including unreadable blank page 3, Unicode `"Zoë Müller"`, decimal/unit values, tentative qualifier, reversed relationships, and cross-window meeting-day conflict; `astronomy.txt` at 20,000 code points with middle-only Unicode `"🌑"` lecture location and end-of-document `"doesn't open"` contradiction).
  - Answerable (8 items): top-1 retrieved expected unit on 8/8; supported 6/8 (`Zoë Müller`, `750 grams`, `3 hours`, `nine dollars`, `12.5 kg`, `Alder Dome` middle-only); conservatively refused 2/8 (`"Which year did the field station open?"` because past-tense `"opened"` is not lemmatized by `_relation`, and `"What is the cost of the reserve entrance fee?"` because `"cost of ..."` differs syntactically from `"entrance fee is ..."`).
  - Unsupported and adversarial (9 items): 9/9 abstained (`reversed`, `reversed_prep`, 2x `changed_unit`, `qualifier`, `conflict`, long-doc `negation_conflict`, `absent`, `absent_negated`).
  - Botany summary: excluded conflicting meeting-day passages and tentative lecture passage, cited valid readable passages only, and reported `coverage.unreadable == (3,)` with `coverage.partial == True`.

## Performance and bounded resource measurements

Measured `retrieval.prepare` + `validation.evaluate` in Python 3.13.7 using `time.perf_counter()` and `tracemalloc` (1 cold run + 5 warm repeats per workload, purely in-memory, zero model calls or disk writes).

| Workload | Code points | Passages | Windows | Max window cost | Cold elapsed (ms) | Warm median (ms) | Cold peak (KiB) | Warm max peak (KiB) | Partial coverage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lumen.pdf` Q&A | 129 | 3 | 1 | 877 | 6.875 | 1.356 | 7.8 | 7.9 | True |
| `orion.txt` summary | 264 | 6 | 2 | 1,162 | 1.079 | 0.840 | 10.2 | 10.4 | False |
| 10k TXT Q&A | 10,000 | 280 | 1 | 899 | 35.495 | 50.767 | 174.8 | 174.4 | True |
| 10k TXT summary (`max=32`) | 10,000 | 280 | 32 | 1,153 | 30.548 | 31.907 | 116.3 | 116.4 | True |
| 30k TXT middle-only Q&A | 30,000 | 844 | 1 | 899 | 152.382 | 205.535 | 455.0 | 454.0 | True |
| 30k TXT summary (`max=32`) | 30,000 | 844 | 32 | 1,136 | 219.108 | 82.135 | 316.7 | 314.3 | True |
| 30k TXT summary (`max=3`) | 30,000 | 844 | 3 | 1,089 | 128.519 | 126.899 | 298.2 | 298.3 | True |

All windows stayed strictly within `CONTEXT - OUTPUT = 3,584` UTF-8 JSON bytes (`FRAMING = 768`), `MAX_PASSAGES = 5`, `MAX_WINDOWS = 32`, and `MAX_CODE_POINTS = 30,000` (30,001 rejected with `invalid_limits`).

## Synthetic regression execution and requirement traceability

1. Standalone M6 suite in workspace sandbox passed **13/13 in 0.359 s**:
   ```powershell
   backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_evidence
   ```
2. Full M1–M6 regression suite passed **96/96 in 45.988 s** (13 M6 + 15 M5 + 17 M4 + 14 M1 + 23 M2 + 14 M3; 0 failures, errors or skips). Executed outside the terminal sandbox because M1–M5 `guard.py` checks compare `SHGetFolderPathW` against `%LOCALAPPDATA%` on the host user profile:
   ```powershell
   backend/.venv/Scripts/python.exe -B -u -m unittest backend.tests.test_evidence backend.tests.test_documents backend.tests.test_operations backend.tests.test_guard backend.tests.test_repository backend.tests.test_extract
   ```

| Test ID | Primary & linked SRS | Expected behavior and observed result |
| --- | --- | --- |
| TC-FR-04-01 | FR-04, FR-05, FR-06 | Repeated original suite twice: identical deterministic outputs, 10/10 Q&A and 6/6 summary points with 3/3 key facts per document. |
| TC-FR-04-02 | FR-03, FR-04 | Unreadable blank PDF page 2 excluded from passages and reported in `coverage.unreadable`; partial 30,000-char summary sampling discloses `omitted` spans. |
| TC-FR-05-01 | FR-05 | Middle-only 30,000-char Q&A, exact Unicode/NFKC code-point slices (`🌕`, `José Díaz`, `ﬁne`, `５`), and safe paraphrases return exact cited passages. |
| TC-FR-05-02 | FR-05, FR-06 | `valid_citation` and `supports_claim` reject foreign IDs, stale versions, cross-unit spans, unreadable ordinals, rewritten values, changed units and dropped qualifiers. |
| TC-FR-06-01 | FR-06 | Unsupported questions, reversed/prepositional relationships, unit mismatches, negation contractions (`doesn't`, `isn't`, `cannot`), cancellations, qualifiers and multi-clause bleeds abstain cleanly. |
| TC-FR-06-02 | FR-06 | Cross-window contradictions and negated contractions trigger `conflicting` or `ambiguous` even when only window 0 is reviewed or a single clean quote is passed via `selected`. |
| TC-NFR-04-02 | NFR-04 | Embedded instructions, URLs and script tags in passage text are blocked by `_RISK` when inline and excluded when isolated; no execution or network call occurs. |
| TC-NFR-05-10 | NFR-05 | Blank/oversized questions, invalid `max_windows`, >30,000 code points, invalid window indices and stale `Reader` snapshots fail closed; window cost stays `<= 3,584`. |
| TC-NFR-06-03 | NFR-06 | Frozen implementation evaluated once on fresh unseen holdout: 8/8 top-1, 6/6 valid citations, 6/8 factual support (2/8 false rejections), 9/9 unsupported abstentions. |

## Changed files, rollback and remaining boundaries

Added `backend/tests/test_evidence.py`, finalized this review and updated [progress](progress.md). Preserved `retrieval.py` and baseline files (`repository.py`, `extract.py`, `backend/requirements.txt`, `docs/requirements.md` retain their baseline SHA-256 hashes).

| File | SHA-256 |
| --- | --- |
| backend/app/study/retrieval.py | AB2076C0744653778556852AF78812F3FC097594C5D1BD7F5E0B2890D1379B19 |
| backend/app/study/validation.py | 3AFDB57BA5345C4C49EED04FA9DAB154B499981ADE0AD989E991F2E849FDD7686 |
| backend/tests/test_evidence.py | 1A3B57715DBF503BA0FB4699811EE04E85BAA4A62F60923C9027E6FE048B1B08 |
| backend/prompts/evidence-selection.md | 89009522E6BDF07F80007FAC18052EEEE7A010BF365C8143877FBD3575C1A82A |

To roll back M6, remove `backend/app/study/retrieval.py`, `backend/app/study/validation.py`, `backend/tests/test_evidence.py` and `backend/prompts/evidence-selection.md` (or revert `validation.py` / M6 docs to the pre-change baseline) without altering M1–M5 modules or the SQLite schema, then rerun M1–M5 (`backend.tests.test_documents backend.tests.test_operations backend.tests.test_guard backend.tests.test_repository backend.tests.test_extract`) to confirm the 83/83 baseline.

**Remaining boundaries:** No Ollama/Gemma 3 1B model calls, study HTTP endpoints, UI components or independent human scoring are implemented in M6 (deferred to M7–M11). Deterministic rules target short explicit English statements and prioritize abstention over guessing, causing conservative false rejections on unseen phrasings (`opened` vs `open`, `cost of ...`). Continue synthetic-only development until M7+ integration and explicit privacy acceptance.
