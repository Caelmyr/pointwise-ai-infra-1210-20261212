import unittest

from lyotrace.diagnostic_replay.service import (
    build_synthetic_readings,
    measure_diagnosis,
    partition_case,
    replay,
    run_fuzz,
)


class TestDiagnosticReplay(unittest.TestCase):
    def test_synthetic_size(self):
        self.assertEqual(len(build_synthetic_readings(30)), 30)

    def test_small_synthetic_rejected(self):
        with self.assertRaises(ValueError):
            build_synthetic_readings(5)

    def test_partition_preserves_readings(self):
        case = partition_case(seed=2, count=60, batches=4)
        self.assertEqual(sum(len(batch) for batch in case.batches), 60)

    def test_replay_equality(self):
        self.assertTrue(replay(partition_case(seed=3, count=60, batches=3))["equal"])

    def test_fuzz_summary(self):
        result = run_fuzz(3, count=60, batches=3)
        self.assertEqual(result["trials"], 3)
        self.assertTrue(result["passed"])

    def test_benchmark_reports_p95(self):
        result = measure_diagnosis(180)
        self.assertGreaterEqual(result.p95_ms, 0)
        self.assertEqual(len(result.digest), 64)


if __name__ == "__main__":
    unittest.main()
