from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class ProbeReading:
    reading_id: str
    batch_id: str
    zone: str
    point: str
    step: int
    primary: Decimal
    companion: Decimal
    reference: Decimal
    suite_version: int
    revision: int
    valid: bool
    source_batch: str

    def cell_key(self) -> tuple[str, str, str, int]:
        return self.batch_id, self.zone, self.point, self.step

    def semantic_key(self) -> tuple[Any, ...]:
        return (
            self.batch_id,
            self.zone,
            self.point,
            self.step,
            str(self.primary),
            str(self.companion),
            str(self.reference),
            self.suite_version,
            self.revision,
            self.valid,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "reading_id": self.reading_id,
            "batch_id": self.batch_id,
            "zone": self.zone,
            "point": self.point,
            "step": self.step,
            "primary": str(self.primary),
            "companion": str(self.companion),
            "reference": str(self.reference),
            "suite_version": self.suite_version,
            "revision": self.revision,
            "valid": self.valid,
            "source_batch": self.source_batch,
        }


@dataclass(frozen=True)
class ReadingIssue:
    reading_id: str
    reason: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"reading_id": self.reading_id, "reason": self.reason, "detail": self.detail}


@dataclass(frozen=True)
class CanonicalReadings:
    readings: tuple[ProbeReading, ...]
    issues: tuple[ReadingIssue, ...]
    superseded: int
    digest: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "readings": [item.as_dict() for item in self.readings],
            "issues": [item.as_dict() for item in self.issues],
            "superseded": self.superseded,
            "digest": self.digest,
        }
