from __future__ import annotations

from lyotrace.invariant_diagnosis.contracts import DiagnosisReport

from .contracts import EvidenceSummary, ZoneEvidenceItem


def summarize_evidence(report: DiagnosisReport) -> EvidenceSummary:
    release = tuple(zone for zone, item in sorted(report.zones.items()) if item.release_capable)
    reject = tuple(zone for zone, item in sorted(report.zones.items()) if item.reject_capable)
    hold = tuple(zone for zone, item in sorted(report.zones.items()) if item.status == "waiting")
    unstable = tuple(zone for zone, item in sorted(report.zones.items()) if item.status == "sensor-unstable")
    return EvidenceSummary(
        report.batch_id,
        release,
        reject,
        hold,
        unstable,
        report.complete,
    )


def zone_count(summary: EvidenceSummary) -> dict[str, int]:
    return {
        "release": len(summary.release_zones),
        "reject": len(summary.reject_zones),
        "hold": len(summary.hold_zones),
        "unstable": len(summary.unstable_zones),
    }


def all_zones(summary: EvidenceSummary) -> tuple[str, ...]:
    zones = set(summary.release_zones) | set(summary.reject_zones) | set(summary.hold_zones) | set(summary.unstable_zones)
    return tuple(sorted(zones))


def evidence_items(report: DiagnosisReport) -> tuple[ZoneEvidenceItem, ...]:
    return tuple(
        ZoneEvidenceItem(
            zone=item.zone,
            status=item.status,
            pairs=item.pairs,
            bias=item.bias,
            field_offset=item.field_offset,
            reason=item.reason,
        )
        for _, item in sorted(report.zones.items())
    )


def hold_reasons(report: DiagnosisReport) -> dict[str, str]:
    return {
        zone: item.reason
        for zone, item in sorted(report.zones.items())
        if item.status not in {"qualified", "thermal-excursion"}
    }


def validate_summary(
    report: DiagnosisReport,
    summary: EvidenceSummary,
) -> tuple[str, ...]:
    problems: list[str] = []
    seen: list[str] = []
    for zones in (
        summary.release_zones,
        summary.reject_zones,
        summary.hold_zones,
        summary.unstable_zones,
    ):
        seen.extend(zones)
        if len(set(zones)) != len(zones):
            problems.append("duplicate-zone-in-group")
    if len(set(seen)) != len(seen):
        problems.append("zone-in-multiple-groups")
    if set(seen) != set(report.zones):
        problems.append("zone-set-mismatch")
    if summary.complete != report.complete:
        problems.append("complete-flag")
    expected_release = tuple(zone for zone, item in sorted(report.zones.items()) if item.release_capable)
    if summary.release_zones != expected_release:
        problems.append("release-group")
    return tuple(sorted(set(problems)))


def summary_signature(summary: EvidenceSummary) -> dict[str, object]:
    return {
        "batch_id": summary.batch_id,
        "release": list(summary.release_zones),
        "reject": list(summary.reject_zones),
        "hold": list(summary.hold_zones),
        "unstable": list(summary.unstable_zones),
        "complete": summary.complete,
        "counts": zone_count(summary),
    }


def actionable_zones(report: DiagnosisReport) -> tuple[str, ...]:
    return tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.status in {"qualified", "thermal-excursion"}
    )


def zone_pairs(report: DiagnosisReport) -> dict[str, int]:
    return {zone: item.pairs for zone, item in sorted(report.zones.items())}


def evidence_map(report: DiagnosisReport) -> dict[str, dict[str, object]]:
    return {item.zone: item.as_dict() for item in evidence_items(report)}


def complete_release(report: DiagnosisReport) -> bool:
    return report.complete and not unstable_zones(report) and bool(release_zones(report))


def group_counts(summary: EvidenceSummary) -> dict[str, int]:
    return {
        "release": len(summary.release_zones),
        "reject": len(summary.reject_zones),
        "hold": len(summary.hold_zones),
        "unstable": len(summary.unstable_zones),
    }


def is_held(report: DiagnosisReport, zone: str) -> bool:
    item = report.zones.get(zone)
    return item is not None and item.status in {"waiting", "sensor-unstable"}


def summary_batch(summary: EvidenceSummary) -> str:
    return summary.batch_id


def empty_summary(summary: EvidenceSummary) -> bool:
    return not any((summary.release_zones, summary.reject_zones, summary.hold_zones, summary.unstable_zones))
