from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class PairProfile:
    reading_id: str
    zone: str
    bias: Decimal
    field_offset: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "reading_id": self.reading_id,
            "zone": self.zone,
            "bias": str(self.bias),
            "field_offset": str(self.field_offset),
        }


@dataclass(frozen=True)
class ZoneProfile:
    zone: str
    pairs: int
    bias: Decimal | None
    field_offset: Decimal | None
    bias_spread: Decimal
    field_spread: Decimal
    stable: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "zone": self.zone,
            "pairs": self.pairs,
            "bias": None if self.bias is None else str(self.bias),
            "field_offset": None if self.field_offset is None else str(self.field_offset),
            "bias_spread": str(self.bias_spread),
            "field_spread": str(self.field_spread),
            "stable": self.stable,
        }


@dataclass(frozen=True)
class ProfileReport:
    batch_id: str
    suite_version: int
    min_pairs: int
    zones: dict[str, ZoneProfile]
    pairs: tuple[PairProfile, ...]
    input_digest: str
    canonical_count: int
    superseded: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "suite_version": self.suite_version,
            "min_pairs": self.min_pairs,
            "zones": {zone: item.as_dict() for zone, item in sorted(self.zones.items())},
            "pairs": [item.as_dict() for item in self.pairs],
            "input_digest": self.input_digest,
            "canonical_count": self.canonical_count,
            "superseded": self.superseded,
        }
