from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DiagnosisVersion:
    version: int
    batch_id: str
    suite_version: int
    mode: str
    release_zones: tuple[str, ...]
    reject_zones: tuple[str, ...]
    hold_zones: tuple[str, ...]
    evidence_digest: str
    created_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "batch_id": self.batch_id,
            "suite_version": self.suite_version,
            "mode": self.mode,
            "release_zones": list(self.release_zones),
            "reject_zones": list(self.reject_zones),
            "hold_zones": list(self.hold_zones),
            "evidence_digest": self.evidence_digest,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class DispositionDecision:
    batch_id: str
    suite_version: int
    mode: str
    release_zones: tuple[str, ...]
    reject_zones: tuple[str, ...]
    hold_zones: tuple[str, ...]
    evidence_digest: str
    reasons: tuple[str, ...]

    @property
    def actionable(self) -> bool:
        return bool(self.release_zones or self.reject_zones)

    def as_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "suite_version": self.suite_version,
            "mode": self.mode,
            "release_zones": list(self.release_zones),
            "reject_zones": list(self.reject_zones),
            "hold_zones": list(self.hold_zones),
            "evidence_digest": self.evidence_digest,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class ScopeAvailability:
    release_zones: tuple[str, ...]
    reject_zones: tuple[str, ...]
    hold_zones: tuple[str, ...]
    unstable_zones: tuple[str, ...]

    @property
    def incomplete(self) -> bool:
        return bool(self.hold_zones or self.unstable_zones)

    def as_dict(self) -> dict[str, Any]:
        return {
            "release_zones": list(self.release_zones),
            "reject_zones": list(self.reject_zones),
            "hold_zones": list(self.hold_zones),
            "unstable_zones": list(self.unstable_zones),
            "incomplete": self.incomplete,
        }
