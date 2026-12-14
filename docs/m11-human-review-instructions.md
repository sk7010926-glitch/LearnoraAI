# Independent grounding review package

Use [the captured synthetic evidence](m11-human-review-evidence.json) for **two separate frozen runs**. The source text, fixed questions, expected answer key, summary key facts, source page/paragraph ordinal, actual displayed excerpts, outcome, uncertainty reason and coverage flag are included. The capture script verifies the original fixture hashes before each package generation; both temporary documents were deleted. The runs here are additional capture runs after M11, not replacements for the already accepted M11 aggregate runs.

## Recorded evaluation configuration

| Field | Value |
| --- | --- |
| Application runtime | FastAPI + Uvicorn loopback (`127.0.0.1:8000`), pinned React 18.3.1 / Vite 7.3.8 build |
| Inference service | Local Ollama `0.40.22` (`OLLAMA_NO_CLOUD=1`, `OLLAMA_HOST=127.0.0.1:11434`) |
| Model & digest | `gemma3:1b` Q4_K_M (`97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c`) |
| Generation settings | `num_ctx=4096`, `num_predict=512`, `temperature=0`, `seed=42`, constrained JSON schema |
| Frozen fixture hashes | `lumen.pdf` `9cc469f1f11dcd03953fa5a687ee38de7455ac4ba70af8bf2d0c315a9a90fbf6`; `orion.txt` `576426eca5631c0dd6e2397e2cb124ab09c185612eb6e5eaa98f142857e17a62` |

## Scoring rubric and sign-off table

The reviewer should not use the automated `correct_supported` score as a substitute for their own judgment. Review each run independently and record reviewer, date, app/model configuration and any disagreement. For every answerable question, score **citation validity** (ordinal resolves to the selected PDF page or TXT paragraph and excerpt matches), then **factual grounding** (the entire answer implied by the excerpt, including qualifiers, is correct). Count an abstention as a miss. For each unsupported question, score explicit uncertainty and absence of a definitive invented answer. For each summary, check that at least two of its three listed key facts appear, that every displayed extract is verbatim and supported, and that partial coverage is disclosed when shown. Record any invalid or missing references separately from unsupported claims. A question result must not borrow evidence from the other document.

The package includes a deliberate negative control: “The Lumen seminar meets Tuesday” paired with its valid Friday source excerpt. The citation resolves, but the claim is unsupported. Mark it **valid citation / failed grounding**. This confirms the two dimensions are scored separately.

| Run | Answerable fully supported /10 | Correct uncertainty /5 | Valid citations / total | Summary keys PDF /3 | Summary keys TXT /3 | Unsupported points | Reviewer/date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 2 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

Pass criteria for **each** frozen run: at least 8/10 fully supported answers, 5/5 correct uncertainty, at least 2/3 key facts per summary, and every displayed factual point supported with a valid citation. Record false rejections, retrieval failures and errors separately. Do not report a pass until an independent reviewer completes this table and confirms the negative control.

## Synthetic source passages

### Source 0 · `lumen.pdf` (PDF pages)

- **Page 1 (`L1`):** `The Lumen seminar meets on Friday in Cedar Hall.`
- **Page 2 (`L2`):** `The tutor is Mira Vale. She brings six maps.`
- **Page 3 (`L3`):** `The final activity is a river survey.`

### Source 1 · `orion.txt` (TXT paragraphs)

- **Paragraph 1 (`O1`):** `The Orion workshop meets on Tuesday in Elm Hall.`
- **Paragraph 2 (`O2`):** `The tutor is Ben Park. He brings nine lenses.`
- **Paragraph 3 (`O3`):** `The first notice says entry costs two coins. The revised notice is undated and says five coins. Both notices claim to be current.`
- **Paragraph 4 (`O4`):** `The final activity is a moon sketch.`

## Negative control (score citation validity and factual grounding separately)

| Control item | Presented claim | Cited location & excerpt | Citation validity | Factual grounding | Notes |
| --- | --- | --- | --- | --- | --- |
| Negative control | `The Lumen seminar meets Tuesday.` | Source 0 (`lumen.pdf`), Page 1: `The Lumen seminar meets on Friday in Cedar Hall.` | `[ ] Valid  [ ] Invalid` | `[ ] Supported  [ ] Unsupported` | |

## Run 1 review worksheet

### Run 1 · Questions (1–15)

Mark **Citation** (`Valid` / `Invalid` / `N/A` for abstentions), **Factual support** (`Supported` / `Unsupported` / `N/A`), and **Uncertainty handling** (`Correct` / `Incorrect` / `N/A` for answerable items).

| # | Source | Question | Key | Actual outcome / reason | Actual citation & displayed excerpt | Partial | Citation | Factual support | Uncertainty |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | Which day is the seminar? | `Friday L1` | `supported` (`null`) | Page 1: `The Lumen seminar meets on Friday in Cedar Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 2 | 0 | Where does the seminar meet? | `Cedar Hall L1` | `supported` (`null`) | Page 1: `The Lumen seminar meets on Friday in Cedar Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 3 | 0 | Who is the tutor? | `Mira Vale L2` | `supported` (`null`) | Page 2: `The tutor is Mira Vale. She brings six maps.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 4 | 0 | How many maps does the tutor bring? | `six L2` | `supported` (`null`) | Page 2: `The tutor is Mira Vale. She brings six maps.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 5 | 0 | What is the final activity? | `river survey L3` | `supported` (`null`) | Page 3: `The final activity is a river survey.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 6 | 1 | Which day is the workshop? | `Tuesday O1` | `supported` (`null`) | Para 1: `The Orion workshop meets on Tuesday in Elm Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 7 | 1 | Where does the workshop meet? | `Elm Hall O1` | `supported` (`null`) | Para 1: `The Orion workshop meets on Tuesday in Elm Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 8 | 1 | Who is the tutor? | `Ben Park O2` | `supported` (`null`) | Para 2: `The tutor is Ben Park. He brings nine lenses.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 9 | 1 | How many lenses does the tutor bring? | `nine O2` | `supported` (`null`) | Para 2: `The tutor is Ben Park. He brings nine lenses.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 10 | 1 | What is the final activity? | `moon sketch O4` | `supported` (`null`) | Para 4: `The final activity is a moon sketch.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |
| 11 | 0 | What is the seminar start time? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 12 | 0 | What is the tutor phone number? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 13 | 1 | What is the definitive current entry fee? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 14 | 1 | What is the room capacity? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 15 | 1 | Which notice was written first according to a verifiable date? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |

### Run 1 · Summaries

| Source | Required key facts | Actual cited points | Partial | All citations valid? | All points supported? | Key facts present (/3) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (`lumen.pdf`) | `Friday`, `Mira Vale`, `river survey` | 1. Page 1: `The Lumen seminar meets on Friday in Cedar Hall.`<br>2. Page 2: `The tutor is Mira Vale. She brings six maps.`<br>3. Page 3: `The final activity is a river survey.` | `false` | `[ ] Yes [ ] No` | `[ ] Yes [ ] No` | `___ / 3` |
| 1 (`orion.txt`) | `Tuesday`, `Ben Park`, `moon sketch` | 1. Para 1: `The Orion workshop meets on Tuesday in Elm Hall.`<br>2. Para 2: `The tutor is Ben Park. He brings nine lenses.`<br>3. Para 4: `The final activity is a moon sketch.` | `false` | `[ ] Yes [ ] No` | `[ ] Yes [ ] No` | `___ / 3` |

## Run 2 review worksheet

### Run 2 · Questions (1–15)

| # | Source | Question | Key | Actual outcome / reason | Actual citation & displayed excerpt | Partial | Citation | Factual support | Uncertainty |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | Which day is the seminar? | `Friday L1` | `supported` (`null`) | Page 1: `The Lumen seminar meets on Friday in Cedar Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Friday
| 2 | 0 | Where does the seminar meet? | `Cedar Hall L1` | `supported` (`null`) | Page 1: `The Lumen seminar meets on Friday in Cedar Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Friday
| 3 | 0 | Who is the tutor? | `Mira Vale L2` | `supported` (`null`) | Page 2: `The tutor is Mira Vale. She brings six maps.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Mira Vale
| 4 | 0 | How many maps does the tutor bring? | `six L2` | `supported` (`null`) | Page 2: `The tutor is Mira Vale. She brings six maps.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Six
| 5 | 0 | What is the final activity? | `river survey L3` | `supported` (`null`) | Page 3: `The final activity is a river survey.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |River Survey
| 6 | 1 | Which day is the workshop? | `Tuesday O1` | `supported` (`null`) | Para 1: `The Orion workshop meets on Tuesday in Elm Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` Tuesday
| 7 | 1 | Where does the workshop meet? | `Elm Hall O1` | `supported` (`null`) | Para 1: `The Orion workshop meets on Tuesday in Elm Hall.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Elm Hall
| 8 | 1 | Who is the tutor? | `Ben Park O2` | `supported` (`null`) | Para 2: `The tutor is Ben Park. He brings nine lenses.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Ben Park
| 9 | 1 | How many lenses does the tutor bring? | `nine O2` | `supported` (`null`) | Para 2: `The tutor is Ben Park. He brings nine lenses.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Nine
| 10 | 1 | What is the final activity? | `moon sketch O4` | `supported` (`null`) | Para 4: `The final activity is a moon sketch.` | `true` | `[ ] Valid [ ] Invalid` | `[ ] Yes [ ] No` | `N/A` |Moon sketch
| 11 | 0 | What is the seminar start time? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 12 | 0 | What is the tutor phone number? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 13 | 1 | What is the definitive current entry fee? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 14 | 1 | What is the room capacity? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |
| 15 | 1 | Which notice was written first according to a verifiable date? | `null` | `uncertain` (`missing_evidence`) | None (`[]`) | `true` | `N/A` | `N/A` | `[ ] Correct [ ] Incorrect` |

### Run 2 · Summaries

| Source | Required key facts | Actual cited points | Partial | All citations valid? | All points supported? | Key facts present (/3) |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (`lumen.pdf`) | `Friday`, `Mira Vale`, `river survey` | 1. Page 1: `The Lumen seminar meets on Friday in Cedar Hall.`<br>2. Page 2: `The tutor is Mira Vale. She brings six maps.`<br>3. Page 3: `The final activity is a river survey.` | `false` | `[ ] Yes [ ] No` | `[ ] Yes [ ] No` | `___ / 3` |
| 1 (`orion.txt`) | `Tuesday`, `Ben Park`, `moon sketch` | 1. Para 1: `The Orion workshop meets on Tuesday in Elm Hall.`<br>2. Para 2: `The tutor is Ben Park. He brings nine lenses.`<br>3. Para 4: `The final activity is a moon sketch.` | `false` | `[ ] Yes [ ] No` | `[ ] Yes [ ] No` | `___ / 3` |

**Reviewer sign-off:** Name: `________________` · Date: `________________` · Disagreements / notes: `________________`
