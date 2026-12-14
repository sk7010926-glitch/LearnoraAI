"""Representative live synthetic study workload with existing Windows counters."""
import json
import statistics
from m11_evaluate import Api
from trial import Monitor


def main():
    api = Api()
    text = ("The Cedar lab meets on Monday in Green Hall. The tutor is Eva Stone.\n\n"
            + "Students compare neutral diagrams and review sample notes. " * 240)
    monitor = Monitor()
    doc = None
    try:
        doc = api.upload("m11-resource.txt", text.encode())
        _, etag = api.reader(doc)
        summary_seconds, result, error = api.study(doc, etag, None)
        question_seconds, answer, question_error = api.study(doc, etag, "Who is the tutor?")
        if error or question_error:
            raise RuntimeError(f"study failures: {error}, {question_error}")
        print(json.dumps({"summary_seconds": round(summary_seconds, 3),
                          "question_seconds": round(question_seconds, 3),
                          "summary_points": len(result["points"]), "answer_points": len(answer["points"]) }))
    finally:
        if doc:
            _, etag = api.reader(doc)
            api.delete(doc, etag)
        monitor.finish()
        rows = monitor.rows
        print(json.dumps({"samples": len(rows), "interval_seconds": 1,
                          "process_names": sorted(monitor.names),
                          "peak_system_cpu_percent": max((r[0] for r in rows), default=None),
                          "peak_app_model_cpu_percent": max((r[1] for r in rows), default=None),
                          "peak_app_model_rss_mib": max((r[3] for r in rows), default=None),
                          "peak_gpu_percent": max((r[4] for r in rows), default=None),
                          "peak_vram_mib": max((r[5] for r in rows), default=None)}))


if __name__ == "__main__":
    main()
