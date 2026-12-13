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
