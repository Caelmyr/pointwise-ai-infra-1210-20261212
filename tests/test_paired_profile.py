import unittest
from decimal import Decimal

from lyotrace.demo import sample_rows
from lyotrace.paired_profile.service import build_profile
from lyotrace.sensor_intake.service import normalize_batch


def readings(payloads):
    return normalize_batch("ingest", payloads)[0]


class TestPairedProfile(unittest.TestCase):
    def test_probe_bias_and_field_offset(self):
        report = build_profile(readings(sample_rows()[0]), 5)
        self.assertEqual(report.zones["z1"].bias, Decimal("2"))
        self.assertEqual(report.zones["z1"].field_offset, Decimal("0"))
        self.assertEqual(report.zones["z2"].field_offset, Decimal("2"))

    def test_single_pair_does_not_meet_threshold(self):
        report = build_profile(readings(sample_rows()[0]), 5)
        self.assertEqual(report.zones["z3"].pairs, 1)
        self.assertIsNone(report.zones["z3"].bias)

    def test_new_pair_completes_zone(self):
        early, late = sample_rows()
        report = build_profile(readings([*early, *late]), 5)
        self.assertEqual(report.zones["z3"].pairs, 2)
        self.assertEqual(report.zones["z3"].field_offset, Decimal("0"))

    def test_reordering_keeps_digest(self):
        early = readings(sample_rows()[0])
        first = build_profile(early, 5)
        second = build_profile(reversed(early), 5)
        self.assertEqual(first.input_digest, second.input_digest)
        self.assertEqual(first.zones, second.zones)

    def test_translation_invariance(self):
        import dataclasses

        shifted = tuple(
            dataclasses.replace(
                row,
                primary=row.primary + Decimal("5"),
                companion=row.companion + Decimal("5"),
                reference=row.reference + Decimal("5"),
            )
            for row in readings(sample_rows()[0])
        )
        base = build_profile(readings(sample_rows()[0]), 5)
        moved = build_profile(shifted, 5)
        self.assertEqual(base.zones["z1"].bias, moved.zones["z1"].bias)
        self.assertEqual(base.zones["z2"].field_offset, moved.zones["z2"].field_offset)

    def test_old_suite_excluded(self):
        report = build_profile(readings(sample_rows()[0]), 5)
        self.assertEqual(report.zones["z1"].pairs, 2)
        self.assertNotIn("old", {item.reading_id for item in report.pairs})


if __name__ == "__main__":
    unittest.main()
