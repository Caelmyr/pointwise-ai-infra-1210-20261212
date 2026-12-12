from __future__ import annotations

import tempfile
from typing import Any

from lyotrace.application import LyophilizationApplication
from lyotrace.diagnostic_replay.service import measure_diagnosis, partition_case, replay
from lyotrace.disposition_policy.service import STRATEGY_WHOLE_CHAMBER, STRATEGY_ZONE_EARLY


def _reading(reading_id, zone, point, primary, companion=-42, reference=-42, suite=5, valid=True):
    return {
        "reading_id": reading_id,
        "batch_id": "B100",
        "zone": zone,
        "point": point,
        "step": 1,
        "primary": str(primary),
        "companion": str(companion),
        "reference": str(reference),
        "suite_version": suite,
        "revision": 1,
        "valid": valid,
    }


def sample_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    early = [
        _reading("z1a", "z1", "a", -40),
        _reading("z1b", "z1", "b", -40),
        _reading("z2a", "z2", "a", -38, -40),
        _reading("z2b", "z2", "b", -38, -40),
        _reading("z3a", "z3", "a", -42),
        _reading("z1a", "z1", "a", -40),  # complete retransmission, counted once
        _reading("pad", "z3", "b", 99, 98, -42, valid=False),
        _reading("old", "z1", "c", -20, -19, -19, suite=4),
    ]
    late = [_reading("z3b", "z3", "b", -42)]
    return early, late


def run_zone_early(directory: str) -> dict[str, Any]:
    path = f"{directory}/zone-early.db"
    app = LyophilizationApplication(path, strategy=STRATEGY_ZONE_EARLY)
    early, late = sample_rows()
    app.ingest("early", early)
    resend = app.ingest("early", early)
    first = app.settle()
    cert_early = app.issue_certificate("cert-B100-z1")
    claim_early = app.claim("claim-B100-z1", "cert-B100-z1", ["z1"])
    try:
        app.claim("claim-blocked", "cert-B100-z1", ["z2"])
        blocked = "allowed"
    except ValueError as error:
        blocked = str(error)
    claim_replay = app.claim("claim-B100-z1", "cert-B100-z1", ["z1"])
    app.ingest("late", late)
    second = app.settle()
    cert_late = app.issue_certificate("cert-B100-z3")
    claim_late = app.claim("claim-B100-z3", "cert-B100-z3", ["z3"])
    reopened = LyophilizationApplication(path, strategy=STRATEGY_ZONE_EARLY)
    result = {
        "resend_duplicate": resend["duplicate_batch"],
        "first_settle": first,
        "cert_early": cert_early,
        "claim_early": claim_early,
        "blocked_claim": blocked,
        "claim_replay": claim_replay,
        "second_settle": second,
        "cert_late": cert_late,
        "claim_late": claim_late,
        "reopened_cert_early": reopened.ledger.get_certificate("cert-B100-z1").as_dict(),
        "reopened_claim_early": reopened.ledger.get_claim("claim-B100-z1").as_dict(),
        "history": reopened.diagnosis_history("B100"),
    }
    assert result["resend_duplicate"] is True
    assert first["status"] == "published" and first["decision"]["mode"] == "partial"
    assert first["decision"]["release_zones"] == ["z1"]
    assert first["decision"]["reject_zones"] == ["z2"]
    assert first["decision"]["hold_zones"] == ["z3"]
    assert cert_early["release_zones"] == ["z1"]
    assert cert_early["diagnosis_version"] == first["published"]["version"]
    assert claim_early["zones"] == ["z1"] and claim_early["replayed"] is False
    assert blocked != "allowed"
    assert claim_replay["replayed"] is True and claim_replay["zones"] == ["z1"]
    assert second["status"] == "published" and second["decision"]["mode"] == "full"
    assert second["decision"]["release_zones"] == ["z1", "z3"]
    assert second["decision"]["reject_zones"] == ["z2"]
    assert cert_late["release_zones"] == ["z3"]
    assert cert_late["diagnosis_version"] == second["published"]["version"]
    assert claim_late["zones"] == ["z3"]
    assert result["reopened_cert_early"]["release_zones"] == ["z1"]
    assert result["reopened_cert_early"]["diagnosis_version"] == cert_early["diagnosis_version"]
    assert result["reopened_claim_early"]["zones"] == ["z1"]
    assert [row["mode"] for row in result["history"]] == ["partial", "full"]
    return result


def run_whole_chamber(directory: str) -> dict[str, Any]:
    path = f"{directory}/whole-chamber.db"
    app = LyophilizationApplication(path, strategy=STRATEGY_WHOLE_CHAMBER)
    early, late = sample_rows()
    app.ingest("early", early)
    first = app.settle()
    try:
        app.issue_certificate("cert-atomic")
        early_issue = "issued"
    except ValueError as error:
        early_issue = str(error)
    app.ingest("late", late)
    second = app.settle()
    certificate = app.issue_certificate("cert-atomic")
    claim = app.claim("claim-atomic", "cert-atomic", ["z1", "z3"])
    reopened = LyophilizationApplication(path, strategy=STRATEGY_WHOLE_CHAMBER)
    result = {
        "first_settle": first,
        "early_issue": early_issue,
        "second_settle": second,
        "certificate": certificate,
        "claim": claim,
        "reopened_claim": reopened.ledger.get_claim("claim-atomic").as_dict(),
        "history": reopened.diagnosis_history("B100"),
    }
    assert first["status"] == "waiting"
    assert first["decision"]["hold_zones"] == ["z1", "z2", "z3"]
    assert early_issue != "issued"
    assert second["status"] == "published" and second["decision"]["mode"] == "full"
    assert second["decision"]["release_zones"] == ["z1", "z3"]
    assert second["decision"]["reject_zones"] == ["z2"]
    assert certificate["release_zones"] == ["z1", "z3"]
    assert claim["zones"] == ["z1", "z3"]
    assert result["reopened_claim"]["zones"] == ["z1", "z3"]
    assert [row["mode"] for row in result["history"]] == ["full"]
    return result


def run_demo() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lyotrace-demo-") as directory:
        case = partition_case(seed=7, count=240, batches=6)
        result = {
            "adopted_strategy": STRATEGY_ZONE_EARLY,
            "zone_early": run_zone_early(directory),
            "whole_chamber": run_whole_chamber(directory),
            "replay_equal": replay(case)["equal"],
            "bench": measure_diagnosis(240).as_dict(),
        }
        assert result["replay_equal"] is True
        return result
