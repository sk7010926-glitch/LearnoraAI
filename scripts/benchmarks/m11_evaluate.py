"""M11 synthetic production-API evaluation. No private files or model downloads."""
import hashlib
import http.client
import json
import statistics
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fixtures import PDF, TXT, pdf
from suite import QUESTIONS
from backend.app.inference import ollama
from backend.app.storage import repository
from backend.app.study import retrieval

HOST, PORT = "127.0.0.1", 8000
ORIGIN = f"http://{HOST}:{PORT}"
FROZEN_HASHES = (
    "9cc469f1f11dcd03953fa5a687ee38de7455ac4ba70af8bf2d0c315a9a90fbf6",
    "576426eca5631c0dd6e2397e2cb124ab09c185612eb6e5eaa98f142857e17a62",
)


class Api:
    def __init__(self):
        self.token = None
        status, data, _ = self.call("POST", "/session", body=b"", bootstrap=True)
        if status != 200:
            raise RuntimeError("Local session unavailable")
        self.token = data["token"]

    def call(self, method, route, *, body=None, headers=None, bootstrap=False):
        conn = http.client.HTTPConnection(HOST, PORT, timeout=15)
        values = {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin", **(headers or {})}
        if self.token:
            values["Authorization"] = "Bearer " + self.token
        if bootstrap:
            values["X-Learnora-Bootstrap"] = "1"
        try:
            conn.request(method, "/api/v1" + route, body=body, headers=values)
            response = conn.getresponse()
            raw = response.read()
            if response.getheader("Cache-Control") != "no-store":
                raise RuntimeError("Missing no-store response")
            return response.status, json.loads(raw), response.getheader("ETag")
        finally:
            conn.close()

    def job(self, operation, timeout=260):
        end = time.monotonic() + timeout
        while operation["state"] not in ("succeeded", "failed", "cancelled"):
            if time.monotonic() >= end:
                raise RuntimeError("Operation deadline exceeded")
            time.sleep(.15)
            status, operation, _ = self.call("GET", "/operations/" + operation["id"])
            if status != 200:
                raise RuntimeError("Operation status unavailable")
        return operation

    def upload(self, name, raw):
        boundary = "m11" + uuid4().hex
        mime = "application/pdf" if name.endswith(".pdf") else "text/plain"
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                f'Content-Type: {mime}\r\n\r\n').encode() + raw + f"\r\n--{boundary}--\r\n".encode()
        status, operation, _ = self.call("POST", "/documents", body=body,
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
        if status != 202:
            raise RuntimeError("Synthetic import rejected: " + operation.get("error", {}).get("code", "unknown"))
        done = self.job(operation)
        if done["state"] != "succeeded":
            raise RuntimeError("Synthetic import failed: " + done.get("error", {}).get("code", done["state"]))
        return done["result"]["document"]

    def reader(self, document):
        status, data, etag = self.call("GET", "/documents/" + document["id"])
        if status != 200 or etag != f'"{document["version"]}"':
            raise RuntimeError("Reader version mismatch")
        return data, etag

    def study(self, document, etag, question):
        route = f'/documents/{document["id"]}/' + ("summaries" if question is None else "questions")
        body = b"" if question is None else json.dumps({"question": question}).encode()
        headers = {"If-Match": etag}
        if question is not None:
            headers["Content-Type"] = "application/json"
        start = time.perf_counter()
        status, operation, _ = self.call("POST", route, body=body, headers=headers)
        if status != 202:
            return time.perf_counter() - start, None, operation.get("error", {}).get("code", "submit_error")
        done = self.job(operation)
        elapsed = time.perf_counter() - start
        if done["state"] != "succeeded":
            return elapsed, None, done.get("error", {}).get("code", done["state"])
        return elapsed, done["result"], None

    def delete(self, document, etag):
        status, job, _ = self.call("DELETE", "/documents/" + document["id"], body=b"",
            headers={"If-Match": etag, "X-Confirm-Delete": "yes"})
        if status != 202 or self.job(job)["state"] != "succeeded":
            raise RuntimeError("Synthetic cleanup failed")


def valid_points(result, reader):
    doc, text, units = reader["document"], reader["text"], reader["units"]
    valid = []
    for point in result.get("points", []):
        span = point["range"]
        unit = next((u for u in units if u["ordinal"] == span["ordinal"]), None)
        okay = (point["documentId"] == doc["id"] and point["version"] == doc["version"]
                and unit and unit["readable"] and unit["startCp"] <= span["startCp"] < span["endCp"] <= unit["endCp"]
                and text[span["startCp"]:span["endCp"]] == point["excerpt"])
        valid.append(bool(okay))
    return valid


def relevance(document_id, question, answer):
    plan = retrieval.prepare(repository.read(document_id), question)
    ranked = [p for window in plan.windows for p in window.passages]
    hits = [answer.casefold() in p.citation.excerpt.casefold() for p in ranked]
    return bool(hits and hits[0]), any(hits[:5])


def score(api, documents, cases, summary_keys, label):
    readers = [api.reader(doc) for doc in documents]
    metrics = dict(label=label, answerable=0, correct_supported=0, citation_valid=0, citation_total=0,
                   retrieval_top1=0, retrieval_top5=0, retrieval_cases=0, false_rejections=0,
                   uncertainty_correct=0, uncertainty_total=0, unsupported_claims=0,
                   partial_results=0, errors=[], qa_seconds=[], summary_seconds=[], summary_key_facts=[], summary_points=[],
                   false_rejection_cases=[], retrieval_failure_cases=[], unsupported_cases=[])
    for case_number, (index, question, expected) in enumerate(cases, 1):
        doc = documents[index]
        reader, etag = readers[index]
        answer = expected.rsplit(" ", 1)[0] if expected else None
        if answer:
            metrics["answerable"] += 1
            top1, top5 = relevance(doc["id"], question, answer)
            metrics["retrieval_cases"] += 1
            metrics["retrieval_top1"] += top1
            metrics["retrieval_top5"] += top5
            if not top5:
                metrics["retrieval_failure_cases"].append(case_number)
        else:
            metrics["uncertainty_total"] += 1
        elapsed, result, error = api.study(doc, etag, question)
        metrics["qa_seconds"].append(round(elapsed, 3))
        if error:
            metrics["errors"].append([case_number, error])
            continue
        if result["coverage"]["partial"]:
            metrics["partial_results"] += 1
        checks = valid_points(result, reader)
        metrics["citation_total"] += len(checks)
        metrics["citation_valid"] += sum(checks)
        if answer:
            supported = (result["outcome"] == "supported" and checks and all(checks)
                         and any(answer.casefold() in point["excerpt"].casefold() for point in result["points"]))
            metrics["correct_supported"] += bool(supported)
            metrics["false_rejections"] += result["outcome"] == "uncertain"
            if result["outcome"] == "uncertain":
                metrics["false_rejection_cases"].append(case_number)
            metrics["unsupported_claims"] += result["outcome"] == "supported" and not supported
            if result["outcome"] == "supported" and not supported:
                metrics["unsupported_cases"].append(case_number)
        else:
            abstained = result["outcome"] == "uncertain" and not result["points"]
            metrics["uncertainty_correct"] += abstained
            metrics["unsupported_claims"] += not abstained
            if not abstained:
                metrics["unsupported_cases"].append(case_number)
    for index, keys in enumerate(summary_keys):
        reader, etag = readers[index]
        elapsed, result, error = api.study(documents[index], etag, None)
        metrics["summary_seconds"].append(round(elapsed, 3))
        if error:
            metrics["errors"].append(error)
            metrics["summary_key_facts"].append(0)
            metrics["summary_points"].append(0)
            continue
        checks = valid_points(result, reader)
        metrics["citation_total"] += len(checks)
        metrics["citation_valid"] += sum(checks)
        metrics["summary_points"].append(len(checks))
        metrics["summary_key_facts"].append(sum(any(key.casefold() in point["excerpt"].casefold()
            for point in result["points"]) for key in keys))
        metrics["unsupported_claims"] += len(checks) - sum(checks)
        metrics["partial_results"] += bool(result["coverage"]["partial"])
    metrics["qa_median_seconds"] = round(statistics.median(metrics["qa_seconds"]), 3)
    metrics["summary_median_seconds"] = round(statistics.median(metrics["summary_seconds"]), 3)
    return metrics


def main():
    if not ollama.check_readiness():
        raise RuntimeError("Pinned local model unavailable")
    original = (pdf(PDF), "\n\n".join(TXT).encode())
    if tuple(hashlib.sha256(raw).hexdigest() for raw in original) != FROZEN_HASHES:
        raise RuntimeError("Frozen fixture hash mismatch")
    filler = ("Students compare diagrams and review neutral field notes. " * 240).strip()
    fresh_text = "\n\n".join((
        "The Quill observatory meets on Wednesday in Silver Room.",
        "The instructor is Owen Reed. He brings five lenses.",
        "The entrance fee costs four dollars.", filler,
        "The closing activity is a sky sketch.",
        "The Quill observatory meets on Friday in Silver Room.",
    ))
    fresh = (pdf(["The Nimbus archive opened in 2007 at Copper Hall.",
                  "The curator is Lena Brooks. She catalogued seven maps.",
                  "The final display is a meteor survey."]), fresh_text.encode())
    fresh_cases = [
        (0, "Which year did the Nimbus archive open?", "2007 N1"),
        (0, "Where did the Nimbus archive open?", "Copper Hall N1"),
        (0, "Who is the curator?", "Lena Brooks N2"),
        (0, "How many maps did the curator catalogue?", "seven N2"),
        (0, "What is the final display?", "meteor survey N3"),
        (1, "Who is the instructor?", "Owen Reed Q2"),
        (1, "How many lenses does the instructor bring?", "five Q2"),
        (1, "How much does the entrance fee cost?", "four dollars Q3"),
        (1, "What is the closing activity?", "sky sketch Q5"),
        (1, "Where does the Quill observatory meet?", "Silver Room Q1"),
        (0, "Which weekday does the archive open?", None),
        (0, "What is the curator's phone number?", None),
        (1, "Which day does the Quill observatory meet?", None),
        (1, "Is the entrance fee refundable?", None),
        (1, "How many maps does the instructor bring?", None),
    ]
    api = Api()
    owned = []
    deleted = 0
    cleanup_errors = []
    try:
        frozen_docs = [api.upload("m11-frozen-lumen.pdf", original[0]), api.upload("m11-frozen-orion.txt", original[1])]
        owned += frozen_docs
        for run in (1, 2):
            print(json.dumps(score(api, frozen_docs, QUESTIONS,
                (("Friday", "Mira Vale", "river survey"), ("Tuesday", "Ben Park", "moon sketch")),
                f"frozen_run_{run}"), sort_keys=True))
        fresh_docs = [api.upload("m11-fresh-nimbus.pdf", fresh[0]), api.upload("m11-fresh-quill.txt", fresh[1])]
        owned += fresh_docs
        print(json.dumps({"fresh_hashes": [hashlib.sha256(raw).hexdigest() for raw in fresh],
                          "fresh_bytes": [len(raw) for raw in fresh], "fresh_codepoints": len(fresh_text)}, sort_keys=True))
        print(json.dumps(score(api, fresh_docs, fresh_cases,
            (("2007", "Lena Brooks", "meteor survey"), ("Owen Reed", "four dollars", "sky sketch")),
            "fresh_unseen"), sort_keys=True))
    finally:
        for doc in reversed(owned):
            try:
                _, etag = api.reader(doc)
                api.delete(doc, etag)
                deleted += 1
            except Exception as error:
                cleanup_errors.append(type(error).__name__)
        print(json.dumps({"synthetic_documents_deleted": deleted, "cleanup_errors": cleanup_errors}, sort_keys=True))


if __name__ == "__main__":
    main()
