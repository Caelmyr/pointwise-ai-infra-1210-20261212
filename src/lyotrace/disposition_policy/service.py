from __future__ import annotations

from lyotrace.invariant_diagnosis.contracts import DiagnosisReport

from .contracts import DispositionDecision, ScopeAvailability


def decide_disposition(report: DiagnosisReport) -> DispositionDecision:
    waiting = tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.status == "waiting"
    )
    unstable = tuple(
        zone for zone, item in sorted(report.zones.items())
        if item.status == "sensor-unstable"
    )
    if waiting or unstable:
        held = tuple(sorted(report.zones))
        return DispositionDecision(
            report.batch_id,
            report.suite_version,
            "waiting",
            (),
            (),
            held,
            report.evidence_digest,
            ("complete-zone-evidence-required",),
        )
    release = tuple(zone for zone, item in sorted(report.zones.items()) if item.release_capable)
    reject = tuple(zone for zone, item in sorted(report.zones.items()) if item.reject_capable)
    return DispositionDecision(
        report.batch_id,
        report.suite_version,
        "full",
        release,
        reject,
        (),
        report.evidence_digest,
        ("whole-chamber-decided",),
    )


def available_scope(report: DiagnosisReport) -> ScopeAvailability:
    return ScopeAvailability(
        release_zones=tuple(zone for zone, item in sorted(report.zones.items()) if item.release_capable),
        reject_zones=tuple(zone for zone, item in sorted(report.zones.items()) if item.reject_capable),
        hold_zones=tuple(zone for zone, item in sorted(report.zones.items()) if item.status == "waiting"),
        unstable_zones=tuple(zone for zone, item in sorted(report.zones.items()) if item.status == "sensor-unstable"),
    )


def scope_sets(decision: DispositionDecision) -> dict[str, set[str]]:
    return {
        "release": set(decision.release_zones),
        "reject": set(decision.reject_zones),
        "hold": set(decision.hold_zones),
    }


def validate_decision(decision: DispositionDecision) -> tuple[str, ...]:
    problems: list[str] = []
    groups = scope_sets(decision)
    if any(groups[left] & groups[right] for left in groups for right in groups if left < right):
        problems.append("overlapping-zones")
    if decision.mode not in {"waiting", "full"}:
        problems.append("invalid-mode")
    if decision.mode == "waiting" and decision.actionable:
        problems.append("waiting-is-actionable")
    if decision.mode == "waiting" and not decision.hold_zones:
        problems.append("waiting-without-holds")
    if decision.mode == "full" and decision.hold_zones:
        problems.append("full-with-holds")
    if not decision.evidence_digest:
        problems.append("missing-evidence")
    return tuple(sorted(problems))


def decision_signature(decision: DispositionDecision) -> dict[str, object]:
    return {
        "batch_id": decision.batch_id,
        "suite_version": decision.suite_version,
        "mode": decision.mode,
        "release": list(decision.release_zones),
        "reject": list(decision.reject_zones),
        "hold": list(decision.hold_zones),
        "evidence": decision.evidence_digest,
        "actionable": decision.actionable,
    }


def scope_totals(decision: DispositionDecision) -> dict[str, int]:
    return {
        "release": len(decision.release_zones),
        "reject": len(decision.reject_zones),
        "hold": len(decision.hold_zones),
    }


def all_holds(decision: DispositionDecision) -> bool:
    return not decision.actionable and bool(decision.hold_zones)


def policy_complete(decision: DispositionDecision) -> bool:
    return decision.mode == "full" and not validate_decision(decision)


def has_release(decision: DispositionDecision) -> bool:
    return bool(decision.release_zones)


def has_reject(decision: DispositionDecision) -> bool:
    return bool(decision.reject_zones)


def holds_all_zones(decision: DispositionDecision, zones: tuple[str, ...]) -> bool:
    return set(decision.hold_zones) == set(zones) and not decision.actionable
