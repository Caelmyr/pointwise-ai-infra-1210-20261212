from __future__ import annotations

from decimal import Decimal

from lyotrace.paired_profile.contracts import ProfileReport

from .contracts import DiagnosisReport, ZoneDiagnosis


EXPECTED_ZONES = ("z1", "z2", "z3")


def diagnose_profile(
    profile: ProfileReport,
    field_limit: Decimal = Decimal("1"),
    expected_zones: tuple[str, ...] = EXPECTED_ZONES,
) -> DiagnosisReport:
    if field_limit < 0:
        raise ValueError("field_limit must not be negative")
    findings: dict[str, ZoneDiagnosis] = {}
    for zone in expected_zones:
        item = profile.zones.get(zone)
        if item is None or item.pairs < profile.min_pairs or item.bias is None:
            findings[zone] = ZoneDiagnosis(
                zone,
                "waiting",
                0 if item is None else item.pairs,
                None if item is None else item.bias,
                None if item is None else item.field_offset,
                "insufficient-pairs",
            )
            continue
        if not item.stable:
            findings[zone] = ZoneDiagnosis(
                zone,
                "sensor-unstable",
                item.pairs,
                item.bias,
                item.field_offset,
                "pair-spread",
            )
            continue
        if item.field_offset is None:
            status, reason = "waiting", "missing-field-reference"
        elif abs(item.field_offset) > field_limit:
            status, reason = "thermal-excursion", "field-offset"
        else:
            status, reason = "qualified", "within-field-limit"
        findings[zone] = ZoneDiagnosis(
            zone,
            status,
            item.pairs,
            item.bias,
            item.field_offset,
            reason,
        )
    complete = all(item.status != "waiting" for item in findings.values())
    return DiagnosisReport(
        batch_id=profile.batch_id,
        suite_version=profile.suite_version,
        zones=findings,
        evidence_digest=profile.input_digest,
        complete=complete,
    )


def release_zones(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(zone for zone, item in sorted(report.zones.items()) if item.release_capable)


def reject_zones(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(zone for zone, item in sorted(report.zones.items()) if item.reject_capable)


def waiting_zones(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(zone for zone, item in sorted(report.zones.items()) if item.status == "waiting")


def unstable_zones(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.status == "sensor-unstable"
    )


def status_counts(report: DiagnosisReport) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in report.zones.values():
        counts[item.status] = counts.get(item.status, 0) + 1
    return dict(sorted(counts.items()))


def validate_diagnosis(report: DiagnosisReport) -> tuple[str, ...]:
    problems: list[str] = []
    for zone, item in report.zones.items():
        if zone != item.zone:
            problems.append(f"zone-key:{zone}")
        if item.status not in {"qualified", "thermal-excursion", "sensor-unstable", "waiting"}:
            problems.append(f"unknown-status:{zone}")
        if item.status == "qualified" and item.field_offset is None:
            problems.append(f"qualified-without-field:{zone}")
        if item.pairs < 0:
            problems.append(f"negative-pairs:{zone}")
    expected_complete = all(item.status != "waiting" for item in report.zones.values())
    if report.complete != expected_complete:
        problems.append("complete-flag")
    return tuple(sorted(problems))


def diagnosis_signature(report: DiagnosisReport) -> dict[str, object]:
    return {
        "batch_id": report.batch_id,
        "suite_version": report.suite_version,
        "complete": report.complete,
        "digest": report.evidence_digest,
        "statuses": {zone: item.status for zone, item in sorted(report.zones.items())},
        "release": list(release_zones(report)),
        "reject": list(reject_zones(report)),
        "waiting": list(waiting_zones(report)),
    }


def zone_status_map(report: DiagnosisReport) -> dict[str, str]:
    return {zone: item.status for zone, item in sorted(report.zones.items())}


def requires_retest(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.status in {"waiting", "sensor-unstable"}
    )


def block_count(report: DiagnosisReport) -> int:
    return sum(1 for item in report.zones.values() if item.status in {"waiting", "sensor-unstable"})


def zone_count(report: DiagnosisReport) -> int:
    return len(report.zones)


def is_complete(report: DiagnosisReport) -> bool:
    return report.complete and bool(zone_count(report))


def actionable_count(report: DiagnosisReport) -> int:
    return len(release_zones(report)) + len(reject_zones(report))


def has_waiting(report: DiagnosisReport) -> bool:
    return bool(waiting_zones(report))
