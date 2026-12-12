import dataclasses
import random
import tempfile
import unittest
from decimal import Decimal

from lyotrace.application import LyophilizationApplication
from lyotrace.demo import sample_rows
from lyotrace.disposition_ledger.service import DispositionLedger
from lyotrace.disposition_policy.contracts import DispositionDecision
from lyotrace.disposition_policy.service import (
    STRATEGY_WHOLE_CHAMBER,
    STRATEGY_ZONE_EARLY,
    decide_disposition,
    validate_decision,
)
from lyotrace.invariant_diagnosis.contracts import DiagnosisReport, ZoneDiagnosis
from lyotrace.paired_profile.service import build_profile
from lyotrace.sensor_intake.service import normalize_batch
from lyotrace.zone_evidence.service import summarize_evidence
from lyotrace.invariant_diagnosis.service import diagnose_profile


def diagnosis(z3_status="waiting"):
    return DiagnosisReport(
        "B1",
        5,
        {
            "z1": ZoneDiagnosis("z1", "qualified", 2, Decimal("2"), Decimal("0"), "ok"),
            "z2": ZoneDiagnosis("z2", "thermal-excursion", 2, Decimal("2"), Decimal("2"), "hot"),
            "z3": ZoneDiagnosis("z3", z3_status, 1, None, None, "need"),
        },
        "digest",
        z3_status != "waiting",
    )


class TestZoneEarlyPolicy(unittest.TestCase):
    def test_decided_zones_form_partial_scope(self):
        result = decide_disposition(diagnosis(), STRATEGY_ZONE_EARLY)
        self.assertEqual(result.mode, "partial")
        self.assertEqual(result.release_zones, ("z1",))
        self.assertEqual(result.reject_zones, ("z2",))
        self.assertEqual(result.hold_zones, ("z3",))
        self.assertEqual(validate_decision(result), ())

    def test_all_decided_is_full(self):
        result = decide_disposition(diagnosis("qualified"), STRATEGY_ZONE_EARLY)
        self.assertEqual(result.mode, "full")
        self.assertEqual(result.release_zones, ("z1", "z3"))
        self.assertEqual(result.reject_zones, ("z2",))

    def test_nothing_decided_waits(self):
        report = diagnosis()
        report.zones["z1"] = ZoneDiagnosis("z1", "waiting", 0, None, None, "need")
        report.zones["z2"] = ZoneDiagnosis("z2", "sensor-unstable", 2, None, None, "spread")
        result = decide_disposition(report, STRATEGY_ZONE_EARLY)
        self.assertEqual(result.mode, "waiting")
        self.assertFalse(result.actionable)
        self.assertEqual(result.hold_zones, ("z1", "z2", "z3"))

    def test_unstable_zone_is_held_not_decided(self):
        report = diagnosis()
        report.zones["z2"] = ZoneDiagnosis("z2", "sensor-unstable", 2, None, None, "spread")
        result = decide_disposition(report, STRATEGY_ZONE_EARLY)
        self.assertEqual(result.mode, "partial")
        self.assertEqual(result.release_zones, ("z1",))
        self.assertEqual(result.hold_zones, ("z2", "z3"))

    def test_unknown_strategy_rejected(self):
        with self.assertRaises(ValueError):
            decide_disposition(diagnosis(), "half-way")

    def test_whole_chamber_baseline_unchanged(self):
        result = decide_disposition(diagnosis(), STRATEGY_WHOLE_CHAMBER)
        self.assertEqual(result.mode, "waiting")
        self.assertEqual(result.hold_zones, ("z1", "z2", "z3"))


class TestZoneEarlyChain(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = f"{self.directory.name}/state.db"
        self.app = LyophilizationApplication(self.path, strategy=STRATEGY_ZONE_EARLY)
        early, late = sample_rows()
        self.early, self.late = early, late

    def tearDown(self):
        self.directory.cleanup()

    def _settle_early(self):
        self.app.ingest("early", self.early)
        return self.app.settle()

    def test_early_partial_version_and_evidence(self):
        first = self._settle_early()
        self.assertEqual(first["status"], "published")
        published = first["published"]
        self.assertEqual(published["mode"], "partial")
        self.assertEqual(published["release_zones"], ["z1"])
        self.assertEqual(published["reject_zones"], ["z2"])
        self.assertEqual(published["hold_zones"], ["z3"])
        self.assertEqual(published["batch_id"], "B100")
        self.assertEqual(published["suite_version"], 5)
        self.assertEqual(len(published["evidence_digest"]), 64)
        evidence = first["evidence"]
        self.assertEqual(evidence["release_zones"], ["z1"])
        self.assertEqual(evidence["reject_zones"], ["z2"])
        self.assertEqual(evidence["hold_zones"], ["z3"])

    def test_early_zone_biases_and_fields(self):
        self._settle_early()
        assess = self.app.assess()
        zones = assess["profile"]["zones"]
        self.assertEqual(zones["z1"]["bias"], "2")
        self.assertEqual(zones["z1"]["field_offset"], "0")
        self.assertEqual(zones["z2"]["bias"], "2")
        self.assertEqual(zones["z2"]["field_offset"], "2")
        self.assertEqual(zones["z3"]["pairs"], 1)
        self.assertIsNone(zones["z3"]["bias"])

    def test_settle_is_idempotent(self):
        first = self._settle_early()
        second = self.app.settle()
        self.assertEqual(second["status"], "existing")
        self.assertEqual(second["published"]["version"], first["published"]["version"])
        self.assertEqual(len(self.app.diagnosis_history("B100")), 1)

    def test_complete_resend_counted_once(self):
        self.app.ingest("early", self.early)
        resend = self.app.ingest("early", self.early)
        self.assertTrue(resend["duplicate_batch"])
        first = self.app.settle()
        self.assertEqual(first["decision"]["release_zones"], ["z1"])

    def test_partial_certificate_scope_and_claim_rules(self):
        self._settle_early()
        cert = self.app.issue_certificate("cert-1")
        self.assertEqual(cert["release_zones"], ["z1"])
        self.assertEqual(cert["reject_zones"], ["z2"])
        claim = self.app.claim("claim-1", "cert-1", ["z1"])
        self.assertFalse(claim["replayed"])
        replay = self.app.claim("claim-1", "cert-1", ["z1"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["zones"], claim["zones"])
        self.assertEqual(replay["claimed_at"], claim["claimed_at"])
        with self.assertRaises(ValueError):
            self.app.claim("claim-2", "cert-1", ["z1"])
        with self.assertRaises(ValueError):
            self.app.claim("claim-3", "cert-1", ["z2"])
        with self.assertRaises(ValueError):
            self.app.claim("claim-4", "cert-1", ["z3"])

    def test_incremental_certificate_after_retest(self):
        first = self._settle_early()
        cert1 = self.app.issue_certificate("cert-1")
        self.app.claim("claim-1", "cert-1", ["z1"])
        self.app.ingest("late", self.late)
        second = self.app.settle()
        self.assertEqual(second["status"], "published")
        self.assertEqual(second["published"]["mode"], "full")
        self.assertEqual(second["published"]["release_zones"], ["z1", "z3"])
        self.assertEqual(second["published"]["reject_zones"], ["z2"])
        cert2 = self.app.issue_certificate("cert-2")
        self.assertEqual(cert2["release_zones"], ["z3"])
        self.assertEqual(cert2["diagnosis_version"], second["published"]["version"])
        self.assertGreater(cert2["diagnosis_version"], cert1["diagnosis_version"])
        claim2 = self.app.claim("claim-2", "cert-2", ["z3"])
        self.assertEqual(claim2["zones"], ["z3"])
        with self.assertRaises(ValueError):
            self.app.claim("claim-5", "cert-2", ["z1"])
        with self.assertRaises(ValueError):
            self.app.claim("claim-6", "cert-2", ["z2"])
        pinned = self.app.ledger.get_certificate("cert-1")
        self.assertEqual(pinned.diagnosis_version, first["published"]["version"])
        self.assertEqual(pinned.release_zones, ("z1",))

    def test_reopen_keeps_certificate_version_and_scope(self):
        first = self._settle_early()
        self.app.issue_certificate("cert-1")
        self.app.claim("claim-1", "cert-1", ["z1"])
        self.app.ingest("late", self.late)
        self.app.settle()
        self.app.issue_certificate("cert-2")
        self.app.claim("claim-2", "cert-2", ["z3"])
        reopened = LyophilizationApplication(self.path, strategy=STRATEGY_ZONE_EARLY)
        cert1 = reopened.ledger.get_certificate("cert-1")
        self.assertEqual(cert1.diagnosis_version, first["published"]["version"])
        self.assertEqual(cert1.release_zones, ("z1",))
        self.assertEqual(reopened.ledger.get_claim("claim-1").zones, ("z1",))
        self.assertEqual(reopened.ledger.get_claim("claim-2").zones, ("z3",))
        history = reopened.diagnosis_history("B100")
        self.assertEqual([row["mode"] for row in history], ["partial", "full"])

    def test_old_scope_certificate_never_covers_z2(self):
        self._settle_early()
        self.app.issue_certificate("cert-1")
        self.app.ingest("late", self.late)
        self.app.settle()
        ledger = self.app.ledger
        ledger.publish_diagnosis(
            DispositionDecision("B100", 5, "full", ("z1", "z2", "z3"), (), (), "other-digest", ())
        )
        with self.assertRaises(ValueError):
            self.app.claim("claim-z2", "cert-1", ["z2"])
        cert1 = ledger.get_certificate("cert-1")
        self.assertEqual(cert1.release_zones, ("z1",))

    def test_certificate_cannot_exceed_diagnosis_scope(self):
        self._settle_early()
        cert = self.app.issue_certificate("cert-1")
        chain = self.app.certificate_chain("cert-1")
        self.assertEqual(chain["validation"], [])
        self.assertEqual(chain["certificate"]["release_zones"], ["z1"])
        self.assertEqual(chain["diagnosis"]["release_zones"], ["z1"])
        self.assertEqual(cert["reject_zones"], ["z2"])


class TestWholeChamberChain(unittest.TestCase):
    def test_no_intermediate_version_and_atomic_certificate(self):
        with tempfile.TemporaryDirectory() as directory:
            app = LyophilizationApplication(f"{directory}/state.db", strategy=STRATEGY_WHOLE_CHAMBER)
            early, late = sample_rows()
            app.ingest("early", early)
            first = app.settle()
            self.assertEqual(first["status"], "waiting")
            self.assertEqual(first["decision"]["hold_zones"], ["z1", "z2", "z3"])
            with self.assertRaises(ValueError):
                app.issue_certificate("cert")
            self.assertEqual(app.diagnosis_history("B100"), [])
            app.ingest("late", late)
            second = app.settle()
            self.assertEqual(second["published"]["mode"], "full")
            cert = app.issue_certificate("cert")
            self.assertEqual(cert["release_zones"], ["z1", "z3"])
            claim = app.claim("claim", "cert", ["z1", "z3"])
            self.assertEqual(claim["zones"], ["z1", "z3"])
            history = app.diagnosis_history("B100")
            self.assertEqual([row["mode"] for row in history], ["full"])


def _ingest_in_batches(app, rows, size):
    for index in range(0, len(rows), size):
        chunk = rows[index:index + size]
        app.ingest(f"part-{index}", chunk)


class TestEvidenceInvariance(unittest.TestCase):
    def _summary(self, rows, size=None):
        app = LyophilizationApplication()
        if size is None:
            app.ingest("single", rows)
        else:
            _ingest_in_batches(app, rows, size)
        assess = app.assess()
        return assess

    def test_partition_shuffle_replay_translation(self):
        early, _ = sample_rows()
        base = self._summary(early)
        base_zones = base["profile"]["zones"]
        base_summary = base["evidence"]

        shuffled = list(early)
        random.Random(11).shuffle(shuffled)
        variant = self._summary(shuffled)
        self.assertEqual(variant["profile"]["zones"], base_zones)
        self.assertEqual(variant["evidence"], base_summary)
        self.assertEqual(variant["profile"]["input_digest"], base["profile"]["input_digest"])

        replayed = list(early) + list(early)
        variant = self._summary(replayed, size=3)
        self.assertEqual(variant["profile"]["zones"], base_zones)
        self.assertEqual(variant["evidence"], base_summary)

        variant = self._summary(early, size=1)
        self.assertEqual(variant["profile"]["zones"], base_zones)
        self.assertEqual(variant["evidence"], base_summary)

        shifted = []
        for row in early:
            moved = dict(row)
            for key in ("primary", "companion", "reference"):
                moved[key] = str(Decimal(row[key]) + Decimal("5"))
            shifted.append(moved)
        variant = self._summary(shifted)
        self.assertEqual(variant["profile"]["zones"], base_zones)
        self.assertEqual(variant["evidence"], base_summary)

    def test_conflicting_revision_rejected_regardless_of_order(self):
        row = {
            "reading_id": "z1a",
            "batch_id": "B100",
            "zone": "z1",
            "point": "a",
            "step": 1,
            "primary": "-40",
            "companion": "-42",
            "reference": "-42",
            "suite_version": 5,
            "revision": 2,
            "valid": True,
        }
        conflict = dict(row, primary="-39")
        first = normalize_batch("i1", [row])[0] + normalize_batch("i2", [conflict])[0]
        second = normalize_batch("i2", [conflict])[0] + normalize_batch("i1", [row])[0]
        from lyotrace.sensor_intake.service import canonicalize_readings
        left = canonicalize_readings(first)
        right = canonicalize_readings(second)
        self.assertEqual(left.readings, ())
        self.assertEqual(right.readings, ())
        self.assertEqual(left.issues, right.issues)

    def test_new_revision_supersedes_and_old_suite_excluded(self):
        early, _ = sample_rows()
        revised = dict(early[0], revision=2, primary="-40.5")
        app = LyophilizationApplication()
        app.ingest("early", early)
        app.ingest("revise", [revised])
        zones = app.assess()["profile"]["zones"]
        self.assertEqual(zones["z1"]["pairs"], 2)
        self.assertEqual(zones["z1"]["bias"], "1.75")
        self.assertNotIn("old", {pair["reading_id"] for pair in app.assess()["profile"]["pairs"]})


if __name__ == "__main__":
    unittest.main()
