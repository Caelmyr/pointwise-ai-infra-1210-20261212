from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReleaseCertificate:
    certificate_id: str
    diagnosis_version: int
    batch_id: str
    suite_version: int
    release_zones: tuple[str, ...]
    reject_zones: tuple[str, ...]
    evidence_digest: str
    created_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "diagnosis_version": self.diagnosis_version,
            "batch_id": self.batch_id,
            "suite_version": self.suite_version,
            "release_zones": list(self.release_zones),
            "reject_zones": list(self.reject_zones),
            "evidence_digest": self.evidence_digest,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class ClaimRecord:
    claim_id: str
    certificate_id: str
    zones: tuple[str, ...]
    claimed_at: str
    replayed: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "certificate_id": self.certificate_id,
            "zones": list(self.zones),
            "claimed_at": self.claimed_at,
            "replayed": self.replayed,
        }
