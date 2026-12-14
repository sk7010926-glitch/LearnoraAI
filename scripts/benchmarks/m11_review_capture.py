"""Capture independently scoreable synthetic outputs from two frozen live runs."""
import hashlib
import json
from pathlib import Path

from fixtures import PDF, TXT, pdf
from suite import QUESTIONS
from m11_evaluate import Api, FROZEN_HASHES


def main():
    raw = (pdf(PDF), "\n\n".join(TXT).encode())
    if tuple(hashlib.sha256(part).hexdigest() for part in raw) != FROZEN_HASHES:
        raise RuntimeError("Frozen fixture changed")
    api = Api()
    docs = []
    record = {"fixture_hashes": FROZEN_HASHES, "sources": [list(PDF), list(TXT)],
              "runs": [], "negative_control": {"claim": "The Lumen seminar meets Tuesday.",
                "cited_excerpt": "The Lumen seminar meets on Friday in Cedar Hall.",
                "expected_grounding": "unsupported despite a resolvable citation"}}
    try:
        docs = [api.upload("m11-review-lumen.pdf", raw[0]), api.upload("m11-review-orion.txt", raw[1])]
        readers = [api.reader(doc) for doc in docs]
        for repeat in (1, 2):
            run = {"number": repeat, "questions": [], "summaries": []}
            for index, question, expected in QUESTIONS:
                elapsed, result, error = api.study(docs[index], readers[index][1], question)
                run["questions"].append({"source": index, "question": question,
                    "expected": expected, "outcome": result["outcome"] if result else None,
                    "points": [{"paragraph_or_page": p["range"]["ordinal"], "excerpt": p["excerpt"]}
                               for p in result["points"]] if result else [],
                    "reason": result.get("reason") if result else None,
                    "partial": result["coverage"]["partial"] if result else None,
                    "error": error, "seconds": round(elapsed, 3)})
            for index, keys in enumerate((("Friday", "Mira Vale", "river survey"),
                                          ("Tuesday", "Ben Park", "moon sketch"))):
                elapsed, result, error = api.study(docs[index], readers[index][1], None)
                run["summaries"].append({"source": index, "key_facts": keys,
                    "points": [{"paragraph_or_page": p["range"]["ordinal"], "excerpt": p["excerpt"]}
                               for p in result["points"]] if result else [],
                    "partial": result["coverage"]["partial"] if result else None,
                    "error": error, "seconds": round(elapsed, 3)})
            record["runs"].append(run)
    finally:
        for doc in reversed(docs):
            _, etag = api.reader(doc)
            api.delete(doc, etag)
    destination = Path(__file__).resolve().parents[2] / "docs" / "m11-human-review-evidence.json"
    destination.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"runs": len(record["runs"]), "questions_per_run": len(QUESTIONS),
                      "synthetic_documents_deleted": len(docs), "evidence": destination.name}))


if __name__ == "__main__":
    main()
