"""Fixed Vite development origin is opt-in and never a production default."""
import unittest

from backend.app.session import Fault, Session


def scope(port, origin, *, host=None, site=b"same-origin", token=None, path="/api/v1/session"):
    headers = [(b"host", host or f"127.0.0.1:{port}".encode()),
               (b"origin", origin), (b"sec-fetch-site", site)]
    if path.endswith("/session"):
        headers.append((b"x-learnora-bootstrap", b"1"))
    if token is not None:
        headers.append((b"authorization", b"Bearer " + token.encode()))
    return dict(client=("127.0.0.1", 43000), server=("127.0.0.1", port), scheme="http",
                method="POST" if path.endswith("/session") else "GET", path=path,
                query_string=b"", headers=headers)


class DevelopmentOriginTests(unittest.TestCase):
    def test_production_default_rejects_vite_origin(self):
        session = Session(8000)
        with self.assertRaisesRegex(Fault, "forbidden"):
            session.authorize(scope(8000, b"http://127.0.0.1:5173"))
        self.assertEqual(session.authorize(scope(8000, b"http://127.0.0.1:8000")), "")

    def test_opt_in_is_exact_and_keeps_other_checks(self):
        session = Session(8000, dev_origin=True)
        token = session.bootstrap()["token"]
        self.assertEqual(session.authorize(scope(8000, b"http://127.0.0.1:5173")), "")
        for bad in (b"http://localhost:5173", b"http://127.0.0.1:5174", b"null"):
            with self.assertRaisesRegex(Fault, "forbidden"):
                session.authorize(scope(8000, bad))
        with self.assertRaisesRegex(Fault, "forbidden"):
            session.authorize(scope(8000, b"http://127.0.0.1:5173", host=b"localhost:8000"))
        with self.assertRaisesRegex(Fault, "forbidden"):
            session.authorize(scope(8000, b"http://127.0.0.1:5173", site=b"cross-site"))
        with self.assertRaisesRegex(Fault, "unauthorized"):
            session.authorize(scope(8000, b"http://127.0.0.1:5173", path="/api/v1/readiness"))
        self.assertEqual(session.authorize(scope(8000, b"http://127.0.0.1:5173", token=token,
                                                 path="/api/v1/readiness")), "")


if __name__ == "__main__":
    unittest.main()
