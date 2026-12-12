from decimal import Decimal
import tempfile
import unittest

from lyotrace.disposition_ledger.service import DispositionLedger
from lyotrace.disposition_policy.contracts import DispositionDecision
from lyotrace.sensor_intake.service import normalize_batch


def decision():
    return DispositionDecision(
        "B1", 5, "full", ("z1", "z3"), ("z2",), (), "digest", ("whole-chamber-decided",)
    )


def row():
    return {
        "reading_id": "a",
        "batch_id": "B1",
        "zone": "z1",
        "point": "a",
        "step": 1,
        "primary": "-40",
        "companion": "-42",
        "reference": "-42",
        "suite_version": 5,
        "revision": 1,
        "valid": True,
    }


class TestDispositionLedger(unittest.TestCase):
    def test_ingest_idempotent(self):
        ledger = DispositionLedger()
        rows, issues = normalize_batch("ingest", [row()])
        self.assertTrue(ledger.record_batch("ingest", rows, issues, "hash"))
        self.assertFalse(ledger.record_batch("ingest", rows, issues, "hash"))

    def test_ingest_identity_reuse_rejected(self):
        ledger = DispositionLedger()
        rows, issues = normalize_batch("ingest", [row()])
        ledger.record_batch("ingest", rows, issues, "hash-a")
        with self.assertRaises(ValueError):
            ledger.record_batch("ingest", rows, issues, "hash-b")

    def test_publish_diagnosis(self):
        ledger = DispositionLedger()
        version = ledger.publish_diagnosis(decision())
        self.assertEqual(ledger.current_diagnosis().release_zones, ("z1", "z3"))
        self.assertEqual(version.suite_version, 5)

    def test_certificate_requires_release_scope(self):
        ledger = DispositionLedger()
        empty = DispositionDecision("B1", 5, "full", (), ("z2",), (), "d", ())
        version = ledger.publish_diagnosis(empty)
        with self.assertRaises(ValueError):
            ledger.issue_certificate("cert", version)

    def test_certificate_id_is_idempotent(self):
        ledger = DispositionLedger()
        version = ledger.publish_diagnosis(decision())
        first = ledger.issue_certificate("cert", version)
        second = ledger.issue_certificate("cert", version)
        self.assertEqual(first.release_zones, second.release_zones)

    def test_claim_rejects_outside_scope(self):
        ledger = DispositionLedger()
        version = ledger.publish_diagnosis(decision())
        ledger.issue_certificate("cert", version)
        with self.assertRaises(ValueError):
            ledger.claim("claim", "cert", ["z2"])

    def test_file_state_reopens(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/ledger.db"
            first = DispositionLedger(path)
            version = first.publish_diagnosis(decision())
            first.issue_certificate("cert", version)
            first.claim("claim", "cert", ["z1", "z3"])
            second = DispositionLedger(path)
            self.assertEqual(second.get_claim("claim").zones, ("z1", "z3"))
            self.assertEqual(second.get_certificate("cert").diagnosis_version, version.version)


if __name__ == "__main__":
    unittest.main()
