import unittest

from lyotrace.disposition_ledger.service import DispositionLedger
from lyotrace.disposition_policy.contracts import DispositionDecision
from lyotrace.release_gateway.service import claim_release, gateway_audit, issue_release


def decision(mode="full"):
    return DispositionDecision(
        "B1", 5, mode, ("z1", "z3"), ("z2",), (), "digest", ()
    )


def setup():
    ledger = DispositionLedger()
    version = ledger.publish_diagnosis(decision())
    return ledger, version


class TestReleaseGateway(unittest.TestCase):
    def test_issue_release(self):
        ledger, _ = setup()
        cert = issue_release(ledger, "cert")
        self.assertEqual(cert.release_zones, ("z1", "z3"))

    def test_waiting_diagnosis_cannot_issue(self):
        ledger = DispositionLedger()
        ledger.publish_diagnosis(decision("waiting"))
        with self.assertRaises(ValueError):
            issue_release(ledger, "cert")

    def test_gateway_audit_matches_scope(self):
        ledger, _ = setup()
        issue_release(ledger, "cert")
        self.assertTrue(gateway_audit(ledger, "cert")["scope_matches"])

    def test_claim_replay(self):
        ledger, _ = setup()
        issue_release(ledger, "cert")
        first = claim_release(ledger, "claim", "cert", ["z1", "z3"])
        second = claim_release(ledger, "claim", "cert", ["z1", "z3"])
        self.assertTrue(second.replayed)
        self.assertEqual(first.zones, second.zones)

    def test_wrong_zone_rejected(self):
        ledger, _ = setup()
        issue_release(ledger, "cert")
        with self.assertRaises(ValueError):
            claim_release(ledger, "claim", "cert", ["z2"])

    def test_second_claim_id_rejected(self):
        ledger, _ = setup()
        issue_release(ledger, "cert")
        claim_release(ledger, "first", "cert", ["z1"])
        with self.assertRaises(ValueError):
            claim_release(ledger, "second", "cert", ["z3"])


if __name__ == "__main__":
    unittest.main()
