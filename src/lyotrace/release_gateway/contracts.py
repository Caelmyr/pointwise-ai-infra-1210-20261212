from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ClaimPolicy:
    certificate_id: str
    diagnosis_version: int
    allowed_zones: tuple[str, ...]
    blocked_zones: tuple[str, ...]
    single_claim: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "diagnosis_version": self.diagnosis_version,
            "allowed_zones": list(self.allowed_zones),
            "blocked_zones": list(self.blocked_zones),
            "single_claim": self.single_claim,
        }


@dataclass(frozen=True)
class GatewayValidation:
    certificate_id: str
    problems: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "problems": list(self.problems),
            "valid": self.valid,
        }
