# Learnora AI — SQLite design

Phase 4B · Proposed logical schema, no database created

One SQLite file under `%LOCALAPPDATA%\LearnoraAI` serves the single-user [architecture](system-architecture.md). Only the FastAPI storage layer opens it. SQLite ships with the selected Python runtime. No remote database, separate vector store or paid service. The [REST design](api-design.md) defines transport and the shared requirement map.

## V1 records

Use strict SQLite types. All fields are required unless marked optional. Check enums, positive bounds and key uniqueness in SQLite. Validate cross-row and Unicode invariants in the storage layer before commit. Enable and verify foreign keys on every connection. Use bound parameters and a single serialized writer.

```mermaid
erDiagram
    DOCUMENT ||--|{ SOURCE_UNIT : contains
    DOCUMENT ||--o{ ATTEMPT : "V2 practice"
    ATTEMPT ||--|{ GRADED_ITEM : "V2 responses"
    SOURCE_UNIT ||--o{ GRADED_ITEM : "V2 evidence"
    DOCUMENT {
        TEXT id PK
        INTEGER version
        TEXT state
        TEXT canonical_text
    }
    SOURCE_UNIT {
        TEXT document_id PK, FK
        INTEGER ordinal PK
        INTEGER start_cp
        INTEGER end_cp
    }
    ATTEMPT {
        TEXT document_id PK, FK
        TEXT attempt_id PK
        TEXT topic
    }
    GRADED_ITEM {
        TEXT document_id PK, FK
        TEXT attempt_id PK, FK
        INTEGER item_no PK
        INTEGER source_ordinal FK
    }
    ASSIGNMENT {
        TEXT id PK
        TEXT title
        TEXT due_date
        INTEGER completed
    }
```

The diagram shows keys and selected attributes. Only DOCUMENT and SOURCE_UNIT belong to V1. ASSIGNMENT is independent and reserved for V3.

| Record | Fields and constraints |
| --- | --- |
| DOCUMENT identity | `id TEXT PRIMARY KEY` is a backend-generated random UUIDv4, never a filename, path or content hash. `version INTEGER > 0` starts at 1. Source content is immutable in V1. A deliberate reimport gets a fresh ID, even with the same name. |
| DOCUMENT metadata | `display_name TEXT` is a nonblank, validated basename for reopening by name. `kind TEXT` is pdf or txt. `created_utc INTEGER` is a nonnegative Unix timestamp in seconds. `state TEXT` is ready or deleting. |
| DOCUMENT content | `canonical_text TEXT` holds one normalized copy, nonblank and without NUL. Apply the [SRS](requirements.md) character limit before indexing. Avoid embedding provisional limits in permanent schema checks. |
| SOURCE_UNIT | Primary key `(document_id, ordinal)`. `document_id TEXT` references DOCUMENT.id with ON DELETE CASCADE. `ordinal INTEGER` starts at 1. `start_cp INTEGER` and `end_cp INTEGER` satisfy 0 ≤ start ≤ end. `readable INTEGER` is 0 or 1. Readable units require nonempty text. |

Use a listing index on DOCUMENT(state, created_utc DESC, id) for stable newest-first ordering. The SOURCE_UNIT primary key supports ordered reads and cascade lookups. No duplicate text index. Rebuild search terms, chunks and rankings in memory from the selected document. Do not persist uploaded bytes, full paths, questions, summaries, prompts, responses, session credentials or operation histories.

### Source and citation integrity

- Convert CRLF and CR to LF. For TXT retain all normalized characters including paragraph separators. Record the exact nonempty paragraph ranges, leaving blank-line separators outside the ranges. For PDF concatenate normalized page strings in physical order without synthetic labels or separators. Map every page, including empty pages, and never join separate units when quoting.
- Require contiguous ordinals, ordered nonoverlapping ranges within the canonical text and at least one readable unit. Preserve unreadable PDF ordinals and exclude them from inference. Bounds are zero-based Unicode code points, end exclusive. React must account for UTF-16 indexing. Test supplementary characters and repeated phrases.
- A transient span is `(documentId, version, ordinal, startCp, endCp)` using absolute offsets. A citation adds the exact canonical substring. Resolve by document and version, require ready state, check containment in the named readable unit and compare verbatim text. Reject empty, mismatched, deleted or foreign spans. Never locate citations by searching for the first occurrence of an excerpt.
- Source identity establishes provenance. The evidence validator separately evaluates the question, qualifications, competing evidence and claim support. A V1 summary point is the cited extract itself. No V1 citation table is needed.

## Transactions and recovery

Before opening or writing, verify the private root and descendants against the [storage policy](technical-decisions.md). Keep upload staging and SQLite temporary work in bounded memory where possible. Any unavoidable private disk writes must stay under the verified root. Use SQLite memory temporary storage and a rollback journal beside the database with full synchronization. Preserve recovery journals. Confirm actual file placement by tracing writes. Block operations when safety cannot be established.

| Operation | Atomic boundary and interruption behavior |
| --- | --- |
| Import | Validate, extract and build the source map outside a write transaction. Clean staging before publication. Under the coordinator lock check cancellation and insert the document and all units in one short transaction. Roll back on any failure. A crash leaves either no import or a complete ready document. After a lost reply refresh the list before resubmission. |
| Read and study | Read a consistent ready document and its units in one short snapshot. Release SQLite before inference. Under the coordinator lock recheck version, visibility and operation generation before publishing or returning results. No inference writes. |
| Delete | UI cancellation before confirmation makes no change. On confirmation lock the document, verify version, mark deleting and increment version in one transaction. Invalidate active jobs and cached results before releasing the lock. Block reads, quiesce workers and remove any owned staging artifacts. Delete the parent in a second transaction, cascading to units and future linked records. Return completion only after cleanup. Never delete the original file. |
| Restart | Verify storage, let SQLite recover, check schema and foreign keys, resume deleting records and clean known abandoned staging items before accepting work. Repeated cleanup tolerates missing owned artifacts. A failed cleanup leaves the document hidden and reports recovery required. Never remove unknown files. Jobs and sessions expire on restart. |

If deletion fails before its first commit, the ready record remains intact. After that commit, deletion cannot be cancelled. A lost final reply is reconciled by refreshing the library. Logical removal cannot guarantee forensic erasure. Storage exhaustion, lock contention and integrity failures must return safe errors without silently resetting the database.

### Schema evolution

Use SQLite `user_version` with ordered, reviewed migrations owned by the backend. Initialize only an empty verified store. Accept known versions, reject unknown nonempty or newer schemas and never downgrade automatically. At startup with workers stopped, migrate one version per transaction. Validate invariants, foreign keys and integrity before updating the version and committing. Roll back failures, block further use and preserve the last committed version for retry. Test upgrades and interruptions with disposable synthetic stores. No automatic backup copies or destructive rebuilds. A future destructive migration requires an approved recovery plan.

## Later extensions only

- **V2.** ATTEMPT stores a document key, opaque attempt ID and nonblank topic. Commit a completed attempt and its one to five GRADED_ITEM records together. Enforce uniqueness by document and attempt ID, and item number within attempt. A replay must not increment counts. Each item stores a correctness flag, source ordinal and validated excerpt offsets. Composite foreign keys to the attempt and source unit enforce same-document evidence. Cascade on parent deletion. Index attempts by document and topic and items by document and source ordinal. Retain no raw quiz transcript unless a later requirement calls for it.
- **V2 calculations.** Derive dashboard totals, weak-topic ratios and missed-passage revision links from committed items. No cached scores. Group by document and topic, count each attempt once and use the exact [FR-09 rule](requirements.md#v2--guided-practice). Deletion therefore removes the affected totals.
- **V3.** ASSIGNMENT uses an independent opaque ID, nonblank title, valid local calendar date in YYYY-MM-DD and a 0/1 completion flag. Derive overdue status from today's local date. Index completion and due date for open work. No implicit link to document deletion.
