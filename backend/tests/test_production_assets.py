"""Synthetic production-origin boundary checks for the bundled frontend."""
import re
import socket
import threading
import unittest
from http.client import HTTPConnection

from backend.app import main
from backend.app.session import HOST
from backend.tests.test_operations import wait_until


class ProductionAssetsTests(unittest.TestCase):
    def test_same_origin_assets_and_api_boundary(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind((HOST, 0))
            port = listener.getsockname()[1]
            server = main.server(port, serve_frontend=True)
            worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            worker.start()
            try:
                wait_until(lambda: server.started)

                def get(path, headers=None):
                    conn = HTTPConnection(HOST, port, timeout=5)
                    try:
                        conn.request("GET", path, headers={"Host": f"{HOST}:{port}", **(headers or {})})
                        response = conn.getresponse()
                        return response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()
                    finally:
                        conn.close()

                status, headers, html = get("/", {"Sec-Fetch-Site": "none"})
                self.assertEqual(status, 200)
                self.assertEqual(headers["x-learnora-app"], "1")
                self.assertEqual(headers["cache-control"], "no-store")
                self.assertIn("connect-src 'self'", headers["content-security-policy"])
                self.assertNotIn(b"http://", html)
                asset = re.search(rb'src="(/assets/[^\"]+\.js)"', html).group(1).decode()
                status, headers, script = get(asset, {"Sec-Fetch-Site": "same-origin"})
                self.assertEqual(status, 200)
                self.assertTrue(script)
                self.assertEqual(headers["cache-control"], "no-store")
                self.assertEqual(get("/", {"Host": "localhost:8000"})[0], 403)
                self.assertEqual(get(asset, {"Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertNotEqual(get("/assets/%2e%2e/%2e%2e/backend/requirements.txt")[0], 200)
                self.assertEqual(get("/api/v1/readiness")[0], 403)
                self.assertEqual(get("/documents/private.txt")[0], 403)
            finally:
                server.should_exit = True
                worker.join(5)
                self.assertFalse(worker.is_alive())
