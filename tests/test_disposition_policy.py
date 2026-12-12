import unittest
from decimal import Decimal

from lyotrace.disposition_policy.service import decide_disposition
from lyotrace.invariant_diagnosis.contracts import DiagnosisReport, ZoneDiagnosis


def diagnosis(z3_status="qualified"):
    return DiagnosisReport(
        "B1",
        5,
        {
            "z1": ZoneDiagnosis("z1", "qualified", 2, Decimal("2"), Decimal("0"), "ok"),
            "z2": ZoneDiagnosis("z2", "thermal-excursion", 2, Decimal("2"), Decimal("2"), "hot"),
            "z3": ZoneDiagnosis("z3", z3_status, 2, Decimal("0"), Decimal("0"), "ok" if z3_status == "qualified" else "need"),
        },
        "digest",
        z3_status != "waiting",
    )


class TestDispositionPolicy(unittest.TestCase):
    def test_whole_chamber_release_and_reject(self):
        result = decide_disposition(diagnosis())
        self.assertEqual(result.mode, "full")
        self.assertEqual(result.release_zones, ("z1", "z3"))
        self.assertEqual(result.reject_zones, ("z2",))

    def test_waiting_holds_every_zone(self):
        result = decide_disposition(diagnosis("waiting"))
        self.assertEqual(result.mode, "waiting")
        self.assertEqual(result.hold_zones, ("z1", "z2", "z3"))

    def test_waiting_has_no_actionable_scope(self):
        self.assertFalse(decide_disposition(diagnosis("waiting")).actionable)

    def test_unstable_blocks_whole_batch(self):
        report = diagnosis()
        report.zones["z1"] = ZoneDiagnosis("z1", "sensor-unstable", 2, None, None, "spread")
        result = decide_disposition(report)
        self.assertEqual(result.mode, "waiting")
        self.assertEqual(result.release_zones, ())

    def test_decision_pins_suite(self):
        self.assertEqual(decide_disposition(diagnosis()).suite_version, 5)

    def test_decision_pins_evidence(self):
        self.assertEqual(decide_disposition(diagnosis()).evidence_digest, "digest")


if __name__ == "__main__":
    unittest.main()
