from __future__ import annotations

from typing import Iterable

from lyotrace.disposition_ledger.service import DispositionLedger


ACTIONABLE_MODES = ("partial", "full")


def issue_release(ledger: DispositionLedger, certificate_id: str, version: int | None = None):
    diagnosis = (
        ledger.current_diagnosis()
        if version is None
        else ledger.get_diagnosis(version)
    )
    if diagnosis is None:
        raise ValueError("diagnosis version does not exist")
    if diagnosis.mode not in ACTIONABLE_MODES:
        raise ValueError("diagnosis is not actionable")
    return ledger.issue_certificate(certificate_id, diagnosis)


def claim_release(
    ledger: DispositionLedger,
    claim_id: str,
    certificate_id: str,
    zones: Iterable[str],
):
    if not claim_id.strip() or not certificate_id.strip():
        raise ValueError("claim and certificate ids must not be empty")
    return ledger.claim(claim_id.strip(), certificate_id.strip(), tuple(zones))


def gateway_audit(ledger: DispositionLedger, certificate_id: str) -> dict[str, object]:
    certificate = ledger.get_certificate(certificate_id)
    if certificate is None:
        raise ValueError("release certificate does not exist")
    diagnosis = ledger.get_diagnosis(certificate.diagnosis_version)
    return {
        "certificate_exists": True,
        "diagnosis_exists": diagnosis is not None,
        "release_zones": list(certificate.release_zones),
        "reject_zones": list(certificate.reject_zones),
        "scope_matches": diagnosis is not None and set(certificate.release_zones).issubset(diagnosis.release_zones),
        "evidence_matches": diagnosis is not None and certificate.evidence_digest == diagnosis.evidence_digest,
    }


def claim_scope(certificate) -> tuple[str, ...]:
    return tuple(sorted(certificate.release_zones))


def rejected_scope(certificate) -> tuple[str, ...]:
    return tuple(sorted(certificate.reject_zones))


def allows_zone(certificate, zone: str) -> bool:
    return zone in certificate.release_zones


def claim_policy(certificate) -> dict[str, object]:
    return {
        "certificate_id": certificate.certificate_id,
        "allowed_zones": list(certificate.release_zones),
        "blocked_zones": list(certificate.reject_zones),
        "single_claim": True,
        "version_pinned": certificate.diagnosis_version,
    }


def validate_certificate(ledger: DispositionLedger, certificate_id: str) -> tuple[str, ...]:
    certificate = ledger.get_certificate(certificate_id)
    if certificate is None:
        return ("certificate-missing",)
    problems: list[str] = []
    diagnosis = ledger.get_diagnosis(certificate.diagnosis_version)
    if diagnosis is None:
        return ("diagnosis-missing",)
    if not certificate.release_zones:
        problems.append("empty-release-scope")
    if set(certificate.release_zones) & set(certificate.reject_zones):
        problems.append("release-reject-overlap")
    if certificate.batch_id != diagnosis.batch_id:
        problems.append("batch-mismatch")
    if certificate.suite_version != diagnosis.suite_version:
        problems.append("suite-mismatch")
    if not set(certificate.release_zones).issubset(diagnosis.release_zones):
        problems.append("release-scope-exceeds-diagnosis")
    if not set(certificate.reject_zones).issubset(diagnosis.reject_zones):
        problems.append("reject-scope-exceeds-diagnosis")
    if certificate.evidence_digest != diagnosis.evidence_digest:
        problems.append("evidence-mismatch")
    return tuple(sorted(problems))


def certificate_chain(ledger: DispositionLedger, certificate_id: str) -> dict[str, object]:
    certificate = ledger.get_certificate(certificate_id)
    if certificate is None:
        raise ValueError("release certificate does not exist")
    diagnosis = ledger.get_diagnosis(certificate.diagnosis_version)
    return {
        "certificate": certificate.as_dict(),
        "diagnosis": None if diagnosis is None else diagnosis.as_dict(),
        "validation": list(validate_certificate(ledger, certificate_id)),
    }


def claim_result(ledger: DispositionLedger, claim_id: str) -> dict[str, object] | None:
    claim = ledger.get_claim(claim_id)
    if claim is None:
        return None
    certificate = ledger.get_certificate(claim.certificate_id)
    return {
        "claim": claim.as_dict(),
        "certificate": None if certificate is None else certificate.as_dict(),
        "still_released": certificate is not None and set(claim.zones).issubset(certificate.release_zones),
    }


def scope_partition(certificate) -> dict[str, list[str]]:
    return {
        "released": list(certificate.release_zones),
        "rejected": list(certificate.reject_zones),
    }


def claimable(certificate) -> bool:
    return bool(certificate.release_zones) and not (
        set(certificate.release_zones) & set(certificate.reject_zones)
    )


def certificate_summary(certificate) -> dict[str, object]:
    return {
        "id": certificate.certificate_id,
        "batch": certificate.batch_id,
        "version": certificate.diagnosis_version,
        "suite": certificate.suite_version,
        "release": list(certificate.release_zones),
        "reject": list(certificate.reject_zones),
        "claimable": claimable(certificate),
    }


def claim_guard(certificate, zones: Iterable[str]) -> tuple[str, ...]:
    requested = tuple(sorted(dict.fromkeys(zones)))
    problems: list[str] = []
    if not requested:
        problems.append("empty-request")
    if not set(requested).issubset(certificate.release_zones):
        problems.append("outside-release-scope")
    if set(requested) & set(certificate.reject_zones):
        problems.append("requested-rejected-zone")
    if not claimable(certificate):
        problems.append("certificate-not-claimable")
    return tuple(sorted(problems))


def validate_claim_request(certificate, zones: Iterable[str]) -> bool:
    return not claim_guard(certificate, zones)


def release_allowed(certificate, zone: str) -> bool:
    return zone in certificate.release_zones and zone not in certificate.reject_zones


def claim_scope_counts(certificate) -> dict[str, int]:
    return {
        "released": len(certificate.release_zones),
        "rejected": len(certificate.reject_zones),
    }


def certificate_version(certificate) -> tuple[str, int, str]:
    return certificate.certificate_id, certificate.diagnosis_version, certificate.evidence_digest


def claimable_zones(certificate) -> tuple[str, ...]:
    return tuple(zone for zone in certificate.release_zones if zone not in certificate.reject_zones)


def blocked_zones(certificate) -> tuple[str, ...]:
    return tuple(sorted(set(certificate.reject_zones) - set(certificate.release_zones)))


def requires_new_certificate(certificate, requested: Iterable[str]) -> bool:
    return not set(requested).issubset(claimable_zones(certificate))


def certificate_batch(certificate) -> str:
    return certificate.batch_id


def certificate_suite(certificate) -> int:
    return certificate.suite_version


def rejected_count(certificate) -> int:
    return len(certificate.reject_zones)


def release_count(certificate) -> int:
    return len(certificate.release_zones)


def evidence_pin(certificate) -> str:
    return certificate.evidence_digest


def scope_overlap(certificate) -> tuple[str, ...]:
    return tuple(sorted(set(certificate.release_zones) & set(certificate.reject_zones)))


def has_rejection(certificate) -> bool:
    return bool(certificate.reject_zones)


def release_ready(certificate) -> bool:
    return claimable(certificate) and not scope_overlap(certificate)


def certificate_scope_size(certificate) -> int:
    return len(certificate.release_zones) + len(certificate.reject_zones)
