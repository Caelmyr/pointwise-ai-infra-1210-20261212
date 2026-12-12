import unittest
from decimal import Decimal

from lyotrace.invariant_diagnosis.contracts import DiagnosisReport, ZoneDiagnosis
from lyotrace.zone_evidence.service import all_zones, summarize_evidence, zone_count


REPORT = DiagnosisReport(
    "B1",
    5,
    {
        "z1": ZoneDiagnosis("z1", "qualified", 2, Decimal("2"), Decimal("0"), "ok"),
        "z2": ZoneDiagnosis("z2", "thermal-excursion", 2, Decimal("2"), Decimal("2"), "hot"),
        "z3": ZoneDiagnosis("z3", "waiting", 1, None, None, "need"),
    },
    "digest",
    False,
)


class TestZoneEvidence(unittest.TestCase):
    def test_summary_splits_release_reject_hold(self):
        result = summarize_evidence(REPORT)
        self.assertEqual(result.release_zones, ("z1",))
        self.assertEqual(result.reject_zones, ("z2",))
        self.assertEqual(result.hold_zones, ("z3",))

    def test_zone_counts(self):
        self.assertEqual(zone_count(summarize_evidence(REPORT)), {"release": 1, "reject": 1, "hold": 1, "unstable": 0})

    def test_all_zones_are_reported(self):
        self.assertEqual(all_zones(summarize_evidence(REPORT)), ("z1", "z2", "z3"))

    def test_unstable_zone_separate(self):
        unstable = DiagnosisReport(
            "B1", 5, {"z1": ZoneDiagnosis("z1", "sensor-unstable", 3, None, None, "spread")}, "d", False
        )
        self.assertEqual(summarize_evidence(unstable).unstable_zones, ("z1",))

    def test_empty_evidence(self):
        empty = DiagnosisReport("B1", 5, {}, "d", False)
        self.assertEqual(summarize_evidence(empty).release_zones, ())


if __name__ == "__main__":
    unittest.main()
