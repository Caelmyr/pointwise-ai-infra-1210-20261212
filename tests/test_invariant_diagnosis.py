import unittest
from decimal import Decimal

from lyotrace.invariant_diagnosis.service import diagnose_profile
from lyotrace.paired_profile.contracts import ProfileReport, ZoneProfile


def report(z1=None, z2=None, z3=None):
    zones = {
        "z1": ZoneProfile("z1", 2, Decimal("2"), Decimal("0"), Decimal("0"), Decimal("0"), True),
        "z2": ZoneProfile("z2", 2, Decimal("2"), Decimal("2"), Decimal("0"), Decimal("0"), True),
    }
    if z3 is not False:
        zones["z3"] = ZoneProfile("z3", 2, Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), True)
    return ProfileReport("B1", 5, 2, zones, (), "digest", 6, 0)


class TestInvariantDiagnosis(unittest.TestCase):
    def test_safe_and_excursion_zones(self):
        result = diagnose_profile(report())
        self.assertEqual(result.zones["z1"].status, "qualified")
        self.assertEqual(result.zones["z2"].status, "thermal-excursion")

    def test_missing_zone_waits(self):
        result = diagnose_profile(report(z3=False))
        self.assertEqual(result.zones["z3"].status, "waiting")
        self.assertFalse(result.complete)

    def test_unstable_pair_is_not_released(self):
        item = ZoneProfile("z1", 2, Decimal("2"), Decimal("0"), Decimal("1"), Decimal("0"), False)
        custom = ProfileReport("B1", 5, 2, {"z1": item}, (), "d", 2, 0)
        self.assertEqual(diagnose_profile(custom, expected_zones=("z1",)).zones["z1"].status, "sensor-unstable")

    def test_field_limit_boundary(self):
        result = diagnose_profile(report(), field_limit=Decimal("2"))
        self.assertEqual(result.zones["z2"].status, "qualified")

    def test_negative_limit_rejected(self):
        with self.assertRaises(ValueError):
            diagnose_profile(report(), field_limit=Decimal("-1"))

    def test_complete_requires_no_waiting(self):
        self.assertTrue(diagnose_profile(report()).complete)


if __name__ == "__main__":
    unittest.main()
