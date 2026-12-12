from __future__ import annotations

from decimal import Decimal
from statistics import median
from typing import Iterable

from lyotrace.sensor_intake.service import canonicalize_readings

from .contracts import PairProfile, ProfileReport, ZoneProfile


def _spread(values: list[Decimal]) -> Decimal:
    return Decimal("0") if not values else max(values) - min(values)


def build_profile(
    readings: Iterable,
    suite_version: int,
    min_pairs: int = 2,
    stability_tolerance: Decimal = Decimal("0.5"),
) -> ProfileReport:
    if suite_version < 1 or min_pairs < 1:
        raise ValueError("suite_version and min_pairs must be positive")
    canonical = canonicalize_readings(readings)
    current = tuple(
        row for row in canonical.readings
        if row.suite_version == suite_version
    )
    if not current:
        return ProfileReport("", suite_version, min_pairs, {}, (), canonical.digest, 0, canonical.superseded)
    batch_ids = sorted({row.batch_id for row in current})
    if len(batch_ids) != 1:
        raise ValueError("profile input must contain exactly one batch")
    by_zone: dict[str, list] = {}
    for row in current:
        by_zone.setdefault(row.zone, []).append(row)
    zones: dict[str, ZoneProfile] = {}
    pairs: list[PairProfile] = []
    for zone in sorted(by_zone):
        rows = by_zone[zone]
        biases = [row.primary - row.companion for row in rows]
        bias = median(biases) if len(rows) >= min_pairs else None
        field_values = []
        if bias is not None:
            field_values = [row.primary - bias - row.reference for row in rows]
        field_offset = median(field_values) if field_values else None
        bias_spread = _spread(biases)
        field_spread = _spread(field_values)
        stable = bool(
            len(rows) >= min_pairs
            and bias_spread <= stability_tolerance
            and field_spread <= stability_tolerance
        )
        zones[zone] = ZoneProfile(
            zone,
            len(rows),
            bias,
            field_offset,
            bias_spread,
            field_spread,
            stable,
        )
        pairs.extend(
            PairProfile(
                row.reading_id,
                zone,
                row.primary - row.companion,
                row.primary - (bias or Decimal("0")) - row.reference,
            )
            for row in rows
        )
    pairs.sort(key=lambda item: (item.zone, item.reading_id))
    return ProfileReport(
        batch_ids[0],
        suite_version,
        min_pairs,
        zones,
        tuple(pairs),
        canonical.digest,
        len(current),
        canonical.superseded,
    )


def zone_pair_counts(report: ProfileReport) -> dict[str, int]:
    return {zone: item.pairs for zone, item in sorted(report.zones.items())}


def stable_zones(report: ProfileReport) -> tuple[str, ...]:
    return tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.pairs >= report.min_pairs and item.stable
    )


def validate_profile(report: ProfileReport) -> tuple[str, ...]:
    problems: list[str] = []
    if report.min_pairs < 1:
        problems.append("invalid-min-pairs")
    if report.canonical_count < 0:
        problems.append("negative-count")
    for zone, item in report.zones.items():
        if zone != item.zone:
            problems.append(f"zone-key:{zone}")
        if item.pairs < report.min_pairs and item.bias is not None:
            problems.append(f"bias-before-threshold:{zone}")
        if item.bias_spread < 0 or item.field_spread < 0:
            problems.append(f"negative-spread:{zone}")
    return tuple(sorted(problems))


def profile_signature(report: ProfileReport) -> dict[str, object]:
    return {
        "batch_id": report.batch_id,
        "suite_version": report.suite_version,
        "digest": report.input_digest,
        "zones": {
            zone: {
                "pairs": item.pairs,
                "bias": None if item.bias is None else str(item.bias),
                "field": None if item.field_offset is None else str(item.field_offset),
                "stable": item.stable,
            }
            for zone, item in sorted(report.zones.items())
        },
    }
