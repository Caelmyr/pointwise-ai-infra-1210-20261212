from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class ZoneDiagnosis:
    zone: str
    status: str
    pairs: int
    bias: Decimal | None
    field_offset: Decimal | None
    reason: str

    @property
    def release_capable(self) -> bool:
        return self.status == "qualified"

    @property
    def reject_capable(self) -> bool:
        return self.status == "thermal-excursion"

    def as_dict(self) -> dict[str, Any]:
        return {
            "zone": self.zone,
            "status": self.status,
            "pairs": self.pairs,
            "bias": None if self.bias is None else str(self.bias),
            "field_offset": None if self.field_offset is None else str(self.field_offset),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class DiagnosisReport:
    batch_id: str
    suite_version: int
    zones: dict[str, ZoneDiagnosis]
    evidence_digest: str
    complete: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "suite_version": self.suite_version,
            "zones": {zone: item.as_dict() for zone, item in sorted(self.zones.items())},
            "evidence_digest": self.evidence_digest,
            "complete": self.complete,
        }
