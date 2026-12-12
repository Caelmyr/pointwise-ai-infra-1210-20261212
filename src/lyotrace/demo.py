from __future__ import annotations

import tempfile
from typing import Any

from lyotrace.application import LyophilizationApplication
from lyotrace.diagnostic_replay.service import measure_diagnosis, partition_case, replay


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
        _reading("pad", "z3", "b", 99, 98, -42, valid=False),
        _reading("old", "z1", "c", -20, -19, -19, suite=4),
    ]
    late = [_reading("z3b", "z3", "b", -42)]
    return early, late


def run_demo() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lyotrace-demo-") as directory:
        app = LyophilizationApplication(f"{directory}/state.db")
        early, late = sample_rows()
        app.ingest("early", early)
        waiting = app.settle()
        app.ingest("late", late)
        settled = app.settle()
        certificate = app.issue_certificate("cert-B100")
        claim = app.claim("claim-B100", "cert-B100", certificate["release_zones"])
        case = partition_case(seed=7, count=240, batches=6)
        result = {
            "early_status": waiting["status"],
            "early_evidence": waiting["evidence"],
            "full_status": settled["status"],
            "full_release": settled["decision"]["release_zones"],
            "full_reject": settled["decision"]["reject_zones"],
            "certificate": certificate,
            "claim": claim,
            "replay_equal": replay(case)["equal"],
            "bench": measure_diagnosis(240).as_dict(),
            "audit": app.audit(),
        }
        assert result["early_status"] == "waiting"
        assert result["early_evidence"]["hold_zones"] == ["z3"]
        assert result["full_status"] == "published"
        assert result["full_release"] == ["z1", "z3"]
        assert result["full_reject"] == ["z2"]
        assert result["claim"]["zones"] == ["z1", "z3"]
        assert result["replay_equal"] is True
        return result
