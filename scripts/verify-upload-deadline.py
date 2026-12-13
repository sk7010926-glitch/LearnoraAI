"""Synthetic, loopback-only verification of the real 60-second upload intake deadline.

Start the backend separately with the verified user storage root, then run this script.
It sends only a multipart prefix and never writes a document.
"""
import http.client
import json
import sys
import time
from contextlib import closing

HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
ORIGIN = f"http://{HOST}:{PORT}"

with closing(http.client.HTTPConnection(HOST, PORT, timeout=75)) as conn:
    conn.request("POST", "/api/v1/session", headers={
        "Origin": ORIGIN, "Sec-Fetch-Site": "same-origin", "X-Learnora-Bootstrap": "1"})
    response = conn.getresponse()
    assert response.status == 200, response.status
    token = json.load(response)["token"]

boundary = "m8syntheticboundary"
prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
          "filename=\"deadline.txt\"\r\nContent-Type: text/plain\r\n\r\nsynthetic").encode()
with closing(http.client.HTTPConnection(HOST, PORT, timeout=75)) as conn:
    conn.putrequest("POST", "/api/v1/documents")
    conn.putheader("Origin", ORIGIN)
    conn.putheader("Sec-Fetch-Site", "same-origin")
    conn.putheader("Authorization", f"Bearer {token}")
    conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
    conn.putheader("Content-Length", str(len(prefix) + 1000))
    conn.endheaders()
    started = time.monotonic()
    conn.send(prefix)
    response = conn.getresponse()
    body = json.load(response)
    elapsed = time.monotonic() - started
    assert response.status == 408 and body.get("error", {}).get("code") == "timeout", (response.status, body)
    assert 58 <= elapsed <= 70, elapsed
    print(f"upload intake: 408 timeout after {elapsed:.1f}s")
