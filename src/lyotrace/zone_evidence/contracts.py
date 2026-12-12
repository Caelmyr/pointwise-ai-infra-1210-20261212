from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class EvidenceSummary:
    batch_id: str
    release_zones: tuple[str, ...]
    reject_zones: tuple[str, ...]
    hold_zones: tuple[str, ...]
    unstable_zones: tuple[str, ...]
    complete: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "release_zones": list(self.release_zones),
            "reject_zones": list(self.reject_zones),
            "hold_zones": list(self.hold_zones),
            "unstable_zones": list(self.unstable_zones),
            "complete": self.complete,
        }


@dataclass(frozen=True)
class ZoneEvidenceItem:
    zone: str
    status: str
    pairs: int
    bias: Decimal | None
    field_offset: Decimal | None
    reason: str

    @property
    def actionable(self) -> bool:
        return self.status in {"qualified", "thermal-excursion"}

    def as_dict(self) -> dict[str, Any]:
        return {
            "zone": self.zone,
            "status": self.status,
            "pairs": self.pairs,
            "bias": None if self.bias is None else str(self.bias),
            "field_offset": None if self.field_offset is None else str(self.field_offset),
            "reason": self.reason,
            "actionable": self.actionable,
        }
