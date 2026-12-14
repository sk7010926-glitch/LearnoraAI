# Independent grounding review package

Use [the captured synthetic evidence](m11-human-review-evidence.json) for **two separate frozen runs**. The source text, fixed questions, expected answer key, summary key facts, source page/paragraph ordinal, actual displayed excerpts, outcome, uncertainty reason and coverage flag are included. The capture script verifies the original fixture hashes before each package generation; both temporary documents were deleted. The runs here are additional capture runs after M11, not replacements for the already accepted M11 aggregate runs.

The reviewer should not use the automated `correct_supported` score as a substitute for their own judgment. Review each run independently and record reviewer, date, app/model configuration and any disagreement. For every answerable question, score **citation validity** (ordinal resolves to the selected PDF page or TXT paragraph and excerpt matches), then **factual grounding** (the entire answer implied by the excerpt, including qualifiers, is correct). Count an abstention as a miss. For each unsupported question, score explicit uncertainty and absence of a definitive invented answer. For each summary, check that at least two of its three listed key facts appear, that every displayed extract is verbatim and supported, and that partial coverage is disclosed when shown. Record any invalid or missing references separately from unsupported claims. A question result must not borrow evidence from the other document.

The package includes a deliberate negative control: “The Lumen seminar meets Tuesday” paired with its valid Friday source excerpt. The citation resolves, but the claim is unsupported. Mark it **valid citation / failed grounding**. This confirms the two dimensions are scored separately.

| Run | Answerable fully supported /10 | Correct uncertainty /5 | Valid citations / total | Summary keys PDF /3 | Summary keys TXT /3 | Unsupported points | Reviewer/date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |
| 2 | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

Pass criteria for **each** frozen run: at least 8/10 fully supported answers, 5/5 correct uncertainty, at least 2/3 key facts per summary, and every displayed factual point supported with a valid citation. Record false rejections, retrieval failures and errors separately. Do not report a pass until an independent reviewer completes this table and confirms the negative control.
