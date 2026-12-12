import json
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lyotrace.application import LyophilizationApplication
from lyotrace.demo import run_demo, sample_rows
from lyotrace.disposition_policy.service import STRATEGY_WHOLE_CHAMBER, STRATEGY_ZONE_EARLY
from lyotrace.http_api import build_server


class TestWorkbench(unittest.TestCase):
    def test_demo_zone_early_chain(self):
        result = run_demo()
        early = result["zone_early"]
        self.assertEqual(result["adopted_strategy"], STRATEGY_ZONE_EARLY)
        self.assertEqual(early["first_settle"]["decision"]["mode"], "partial")
        self.assertEqual(early["first_settle"]["decision"]["release_zones"], ["z1"])
        self.assertEqual(early["first_settle"]["decision"]["reject_zones"], ["z2"])
        self.assertEqual(early["first_settle"]["decision"]["hold_zones"], ["z3"])
        self.assertEqual(early["cert_early"]["release_zones"], ["z1"])
        self.assertEqual(early["claim_early"]["zones"], ["z1"])
        self.assertEqual(early["cert_late"]["release_zones"], ["z3"])
        self.assertEqual(early["second_settle"]["decision"]["mode"], "full")
        self.assertEqual(early["reopened_cert_early"]["release_zones"], ["z1"])

    def test_demo_whole_chamber_chain(self):
        result = run_demo()
        atomic = result["whole_chamber"]
        self.assertEqual(atomic["first_settle"]["status"], "waiting")
        self.assertNotEqual(atomic["early_issue"], "issued")
        self.assertEqual(atomic["certificate"]["release_zones"], ["z1", "z3"])
        self.assertEqual(atomic["claim"]["zones"], ["z1", "z3"])
        self.assertEqual([row["mode"] for row in atomic["history"]], ["full"])

    def test_whole_chamber_early_cannot_issue_certificate(self):
        app = LyophilizationApplication(strategy=STRATEGY_WHOLE_CHAMBER)
        early, _ = sample_rows()
        app.ingest("early", early)
        self.assertEqual(app.settle()["status"], "waiting")
        with self.assertRaises(ValueError):
            app.issue_certificate("cert")

    def test_zone_early_early_issues_partial_certificate(self):
        app = LyophilizationApplication(strategy=STRATEGY_ZONE_EARLY)
        early, _ = sample_rows()
        app.ingest("early", early)
        self.assertEqual(app.settle()["status"], "published")
        cert = app.issue_certificate("cert")
        self.assertEqual(cert["release_zones"], ["z1"])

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
                    try:
                        with urlopen(request, timeout=2) as response:
                            return response.status, json.loads(response.read())
                    except HTTPError as error:
                        return error.code, json.loads(error.read())

                early, late = sample_rows()
                self.assertEqual(post("/v1/readings", {"batch_id": "early", "readings": early})[0], 201)
                status, first = post("/v1/diagnoses", {})
                self.assertEqual(first["status"], "published")
                self.assertEqual(first["decision"]["mode"], "partial")
                self.assertEqual(first["decision"]["release_zones"], ["z1"])
                self.assertEqual(post("/v1/certificates", {"certificate_id": "cert-z1"})[0], 201)
                status, claim = post("/v1/claims", {"claim_id": "claim-z1", "certificate_id": "cert-z1", "zones": ["z1"]})
                self.assertEqual(status, 201)
                self.assertEqual(claim["zones"], ["z1"])
                status, _ = post("/v1/claims", {"claim_id": "claim-bad", "certificate_id": "cert-z1", "zones": ["z2"]})
                self.assertEqual(status, 400)
                self.assertEqual(post("/v1/readings", {"batch_id": "late", "readings": late})[0], 201)
                status, second = post("/v1/diagnoses", {})
                self.assertEqual(second["status"], "published")
                self.assertEqual(second["decision"]["mode"], "full")
                status, cert = post("/v1/certificates", {"certificate_id": "cert-z3"})
                self.assertEqual(status, 201)
                self.assertEqual(cert["release_zones"], ["z3"])
                status, claim = post("/v1/claims", {"claim_id": "claim-z3", "certificate_id": "cert-z3", "zones": ["z3"]})
                self.assertEqual(claim["zones"], ["z3"])
                with urlopen(f"http://{host}:{port}/v1/diagnoses/history", timeout=2) as response:
                    history = json.loads(response.read())["history"]
                with urlopen(f"http://{host}:{port}/healthz", timeout=2) as response:
                    health = json.loads(response.read())
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
            self.assertEqual([row["mode"] for row in history], ["partial", "full"])
            self.assertEqual(health["status"], "ok")

    def test_routes_include_business_actions(self):
        paths = {row["path"] for row in LyophilizationApplication().routes()}
        self.assertIn("/healthz", paths)
        self.assertIn("/v1/readings", paths)
        self.assertIn("/v1/claims", paths)


if __name__ == "__main__":
    unittest.main()
