from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import json
from typing import Any, Iterable

from .contracts import CanonicalReadings, ProbeReading, ReadingIssue


def _decimal(value: Any, name: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{name} must be decimal") from error
    if not number.is_finite():
        raise ValueError(f"{name} must be finite")
    return number


def parse_reading(payload: dict[str, Any], source_batch: str) -> ProbeReading:
    required = {
        "reading_id",
        "batch_id",
        "zone",
        "point",
        "step",
        "primary",
        "companion",
        "reference",
        "suite_version",
        "revision",
        "valid",
    }
    missing = sorted(required - payload.keys())
    if missing:
        raise ValueError("missing fields: " + ",".join(missing))
    reading_id = str(payload["reading_id"]).strip()
    batch_id = str(payload["batch_id"]).strip()
    zone = str(payload["zone"]).strip().lower()
    point = str(payload["point"]).strip()
    if not reading_id or not batch_id or not zone or not point:
        raise ValueError("identity fields must not be empty")
    try:
        step = int(payload["step"])
        suite_version = int(payload["suite_version"])
        revision = int(payload["revision"])
    except (TypeError, ValueError) as error:
        raise ValueError("step, suite_version and revision must be integers") from error
    if step < 0 or suite_version < 1 or revision < 1:
        raise ValueError("step, suite_version and revision are out of range")
    return ProbeReading(
        reading_id=reading_id,
        batch_id=batch_id,
        zone=zone,
        point=point,
        step=step,
        primary=_decimal(payload["primary"], "primary"),
        companion=_decimal(payload["companion"], "companion"),
        reference=_decimal(payload["reference"], "reference"),
        suite_version=suite_version,
        revision=revision,
        valid=bool(payload["valid"]),
        source_batch=source_batch,
    )


def normalize_batch(
    batch_id: str,
    payloads: Iterable[dict[str, Any]],
) -> tuple[tuple[ProbeReading, ...], tuple[ReadingIssue, ...]]:
    accepted: list[ProbeReading] = []
    issues: list[ReadingIssue] = []
    seen: set[tuple[Any, ...]] = set()
    for index, payload in enumerate(payloads):
        identity = str(payload.get("reading_id", f"row-{index}"))
        try:
            row = parse_reading(payload, batch_id)
        except (TypeError, ValueError) as error:
            issues.append(ReadingIssue(identity, "invalid-row", str(error)))
            continue
        if row.semantic_key() in seen:
            issues.append(ReadingIssue(row.reading_id, "duplicate-row", "same content repeated"))
            continue
        seen.add(row.semantic_key())
        if not row.valid:
            issues.append(ReadingIssue(row.reading_id, "masked", "valid flag is false"))
            continue
        accepted.append(row)
    accepted.sort(key=lambda item: (item.batch_id, item.zone, item.point, item.step, item.revision))
    issues.sort(key=lambda item: (item.reading_id, item.reason))
    return tuple(accepted), tuple(issues)


def _digest(readings: Iterable[ProbeReading]) -> str:
    rows = [item.semantic_key() for item in sorted(readings, key=lambda row: row.semantic_key())]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), default=str).encode()).hexdigest()


def canonicalize_readings(readings: Iterable[ProbeReading]) -> CanonicalReadings:
    grouped: dict[tuple[str, str, str, int], list[ProbeReading]] = defaultdict(list)
    for row in readings:
        grouped[row.cell_key()].append(row)
    selected: list[ProbeReading] = []
    issues: list[ReadingIssue] = []
    superseded = 0
    for key in sorted(grouped):
        rows = grouped[key]
        revision = max(item.revision for item in rows)
        latest = [item for item in rows if item.revision == revision]
        superseded += sum(1 for item in rows if item.revision < revision)
        identities = {item.semantic_key() for item in latest}
        if len(identities) > 1:
            issues.append(ReadingIssue(key[2], "revision-conflict", f"{key[0]}/{key[1]}/{key[2]} step {key[3]}"))
            continue
        winner = sorted(latest, key=lambda item: item.source_batch)[0]
        if not winner.valid:
            issues.append(ReadingIssue(winner.reading_id, "masked", "latest revision masked"))
            continue
        selected.append(winner)
    selected.sort(key=lambda item: (item.batch_id, item.zone, item.point, item.step))
    issues.sort(key=lambda item: (item.reading_id, item.reason))
    return CanonicalReadings(tuple(selected), tuple(issues), superseded, _digest(selected))
