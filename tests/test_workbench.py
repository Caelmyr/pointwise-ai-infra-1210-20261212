import json
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from lyotrace.application import LyophilizationApplication
from lyotrace.demo import run_demo, sample_rows
from lyotrace.http_api import build_server


class TestWorkbench(unittest.TestCase):
    def test_demo_holds_then_issues_full_disposition(self):
        result = run_demo()
        self.assertEqual(result["early_status"], "waiting")
        self.assertEqual(result["full_status"], "published")
        self.assertEqual(result["full_release"], ["z1", "z3"])
        self.assertEqual(result["full_reject"], ["z2"])

    def test_early_cannot_issue_certificate(self):
        app = LyophilizationApplication()
        early, _ = sample_rows()
        app.ingest("early", early)
        self.assertEqual(app.settle()["status"], "waiting")
        with self.assertRaises(ValueError):
            app.issue_certificate("cert")

    def test_reopen_preserves_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/state.db"
            app = LyophilizationApplication(path)
            early, late = sample_rows()
            app.ingest("early", early)
            app.ingest("late", late)
            app.settle()
            cert = app.issue_certificate("cert")
            app.claim("claim", "cert", cert["release_zones"])
            reopened = LyophilizationApplication(path)
            self.assertEqual(reopened.ledger.get_claim("claim").zones, ("z1", "z3"))

    def test_http_read_ingest_diagnose_certificate_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            app = LyophilizationApplication(f"{directory}/http.db")
            server = build_server(app, "127.0.0.1", 0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                host, port = server.server_address

                def post(path, payload):
                    request = Request(
                        f"http://{host}:{port}{path}",
                        data=json.dumps(payload).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(request, timeout=2) as response:
                        return response.status, json.loads(response.read())

                early, late = sample_rows()
                self.assertEqual(post("/v1/readings", {"batch_id": "early", "readings": early})[0], 201)
                self.assertEqual(post("/v1/diagnoses", {})[1]["status"], "waiting")
                post("/v1/readings", {"batch_id": "late", "readings": late})
                self.assertEqual(post("/v1/diagnoses", {})[1]["status"], "published")
                self.assertEqual(post("/v1/certificates", {"certificate_id": "cert"})[0], 201)
                status, claim = post("/v1/claims", {"claim_id": "claim", "certificate_id": "cert", "zones": ["z1", "z3"]})
                with urlopen(f"http://{host}:{port}/healthz", timeout=2) as response:
                    health = json.loads(response.read())
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
            self.assertEqual(status, 201)
            self.assertEqual(claim["zones"], ["z1", "z3"])
            self.assertEqual(health["status"], "ok")

    def test_routes_include_business_actions(self):
        paths = {row["path"] for row in LyophilizationApplication().routes()}
        self.assertIn("/healthz", paths)
        self.assertIn("/v1/readings", paths)
        self.assertIn("/v1/claims", paths)


if __name__ == "__main__":
    unittest.main()
