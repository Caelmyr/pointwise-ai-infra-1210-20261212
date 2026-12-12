from __future__ import annotations

from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from lyotrace.diagnostic_replay.service import measure_diagnosis
from lyotrace.disposition_ledger.service import DispositionLedger
from lyotrace.disposition_policy.service import STRATEGIES, STRATEGY_ZONE_EARLY, decide_disposition
from lyotrace.invariant_diagnosis.service import diagnose_profile
from lyotrace.paired_profile.service import build_profile
from lyotrace.release_gateway.service import certificate_chain as gateway_certificate_chain
from lyotrace.release_gateway.service import claim_release, issue_release
from lyotrace.sensor_intake.service import normalize_batch
from lyotrace.zone_evidence.service import summarize_evidence


class LyophilizationApplication:
    def __init__(
        self,
        ledger_path: str | Path = ":memory:",
        suite_version: int = 5,
        min_pairs: int = 2,
        field_limit: Decimal = Decimal("1"),
        strategy: str = STRATEGY_ZONE_EARLY,
    ) -> None:
        if strategy not in STRATEGIES:
            raise ValueError("unknown disposition strategy: " + str(strategy))
        self.suite_version = suite_version
        self.min_pairs = min_pairs
        self.field_limit = field_limit
        self.strategy = strategy
        self.ledger = DispositionLedger(ledger_path)

    def ingest(self, batch_id: str, payloads: list[dict[str, Any]]) -> dict[str, Any]:
        readings, issues = normalize_batch(batch_id, payloads)
        encoded = json.dumps(payloads, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        payload_hash = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        inserted = self.ledger.record_batch(batch_id, readings, issues, payload_hash)
        return {
            "batch_id": batch_id,
            "accepted": len(readings),
            "issues": [item.as_dict() for item in issues],
            "payload_hash": payload_hash,
            "duplicate_batch": not inserted,
        }

    def _assessment(self, batch_id: str | None = None) -> tuple:
        readings = self.ledger.load_readings()
        if batch_id is None and readings:
            batch_id = sorted({row.batch_id for row in readings})[0]
        profile = build_profile(readings, self.suite_version, self.min_pairs)
        diagnosis = diagnose_profile(profile, self.field_limit)
        evidence = summarize_evidence(diagnosis)
        decision = decide_disposition(diagnosis, self.strategy)
        return profile, diagnosis, evidence, decision

    def assess(self, batch_id: str | None = None) -> dict[str, Any]:
        profile, diagnosis, evidence, decision = self._assessment(batch_id)
        current = self.ledger.current_diagnosis(batch_id)
        return {
            "strategy": self.strategy,
            "profile": profile.as_dict(),
            "diagnosis": diagnosis.as_dict(),
            "evidence": evidence.as_dict(),
            "decision": decision.as_dict(),
            "current": None if current is None else current.as_dict(),
        }

    def settle(self, batch_id: str | None = None) -> dict[str, Any]:
        _, diagnosis, evidence, decision = self._assessment(batch_id)
        if not decision.actionable:
            return {
                "status": "waiting",
                "strategy": self.strategy,
                "decision": decision.as_dict(),
                "evidence": evidence.as_dict(),
                "published": None,
            }
        current = self.ledger.current_diagnosis(decision.batch_id)
        if (
            current is not None
            and current.evidence_digest == decision.evidence_digest
            and current.mode == decision.mode
            and current.release_zones == decision.release_zones
            and current.reject_zones == decision.reject_zones
            and current.hold_zones == decision.hold_zones
        ):
            return {
                "status": "existing",
                "strategy": self.strategy,
                "decision": decision.as_dict(),
                "evidence": evidence.as_dict(),
                "published": current.as_dict(),
            }
        published = self.ledger.publish_diagnosis(decision)
        return {
            "status": "published",
            "strategy": self.strategy,
            "decision": decision.as_dict(),
            "evidence": evidence.as_dict(),
            "published": published.as_dict(),
        }

    def issue_certificate(self, certificate_id: str) -> dict[str, Any]:
        return issue_release(self.ledger, certificate_id).as_dict()

    def claim(self, claim_id: str, certificate_id: str, zones: Iterable[str]) -> dict[str, Any]:
        return claim_release(self.ledger, claim_id, certificate_id, zones).as_dict()

    def current(self, batch_id: str | None = None) -> dict[str, Any] | None:
        current = self.ledger.current_diagnosis(batch_id)
        return None if current is None else current.as_dict()

    def diagnosis_history(self, batch_id: str | None = None) -> list[dict[str, Any]]:
        return [item.as_dict() for item in self.ledger.diagnosis_history(batch_id)]

    def certificate_chain(self, certificate_id: str) -> dict[str, Any]:
        return gateway_certificate_chain(self.ledger, certificate_id)

    def audit(self) -> dict[str, Any]:
        current = self.ledger.current_diagnosis()
        return {
            "strategy": self.strategy,
            "has_diagnosis": current is not None,
            "diagnosis": None if current is None else current.as_dict(),
            "bench": measure_diagnosis(240).as_dict(),
        }

    def routes(self) -> list[dict[str, str]]:
        return [
            {"method": "GET", "path": "/healthz"},
            {"method": "GET", "path": "/routes"},
            {"method": "POST", "path": "/v1/readings"},
            {"method": "POST", "path": "/v1/diagnoses"},
            {"method": "GET", "path": "/v1/diagnoses/current"},
            {"method": "GET", "path": "/v1/diagnoses/history"},
            {"method": "GET", "path": "/v1/evidence"},
            {"method": "POST", "path": "/v1/certificates"},
            {"method": "POST", "path": "/v1/claims"},
            {"method": "GET", "path": "/v1/audit"},
        ]
