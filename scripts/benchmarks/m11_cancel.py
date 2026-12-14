"""Live synthetic cancellation and restart-safe document read probe."""
import json
import time
from m11_evaluate import Api


def main():
    api = Api()
    raw = ("M11 cancellation synthetic note. " * 450).encode()
    doc = api.upload("m11-cancel.txt", raw)
    try:
        _, etag = api.reader(doc)
        status, job, _ = api.call("POST", f'/documents/{doc["id"]}/summaries', body=b"", headers={"If-Match": etag})
        if status != 202:
            raise RuntimeError("Summary request rejected")
        status, cancelled, _ = api.call("POST", f'/operations/{job["id"]}/cancel', body=b"")
        final = api.job(cancelled)
        print(json.dumps({"cancel_http": status, "final_state": final["state"],
                          "result_published": "result" in final, "document_still_readable": bool(api.reader(doc)[0]["text"])}))
    finally:
        _, etag = api.reader(doc)
        api.delete(doc, etag)


if __name__ == "__main__":
    main()
