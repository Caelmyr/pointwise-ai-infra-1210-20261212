import unittest

from lyotrace.sensor_intake.service import canonicalize_readings, normalize_batch, parse_reading


def row(reading_id="a", revision=1, primary="-40", companion="-42", reference="-42", suite=5, valid=True):
    return {
        "reading_id": reading_id,
        "batch_id": "B1",
        "zone": "z1",
        "point": "a",
        "step": 1,
        "primary": primary,
        "companion": companion,
        "reference": reference,
        "suite_version": suite,
        "revision": revision,
        "valid": valid,
    }


class TestSensorIntake(unittest.TestCase):
    def test_parse_reading(self):
        item = parse_reading(row(), "ingest")
        self.assertEqual(str(item.primary), "-40")
        self.assertEqual(item.cell_key(), ("B1", "z1", "a", 1))

    def test_invalid_step_rejected(self):
        payload = row()
        payload["step"] = -1
        with self.assertRaises(ValueError):
            parse_reading(payload, "ingest")

    def test_masked_row_isolated(self):
        accepted, issues = normalize_batch("ingest", [row(valid=False)])
        self.assertEqual(accepted, ())
        self.assertEqual(issues[0].reason, "masked")

    def test_exact_duplicate_isolated(self):
        accepted, issues = normalize_batch("ingest", [row(), row()])
        self.assertEqual(len(accepted), 1)
        self.assertEqual(issues[0].reason, "duplicate-row")

    def test_new_revision_wins(self):
        first = normalize_batch("i1", [row(primary="-40")])[0][0]
        second = normalize_batch("i2", [row(revision=2, primary="-39")])[0][0]
        canonical = canonicalize_readings([first, second])
        self.assertEqual(str(canonical.readings[0].primary), "-39")
        self.assertEqual(canonical.superseded, 1)

    def test_conflicting_revision_rejected(self):
        first = normalize_batch("i1", [row(revision=2, primary="-40")])[0][0]
        second = normalize_batch("i2", [row(revision=2, primary="-39")])[0][0]
        canonical = canonicalize_readings([first, second])
        self.assertEqual(canonical.readings, ())
        self.assertEqual(canonical.issues[0].reason, "revision-conflict")


if __name__ == "__main__":
    unittest.main()
