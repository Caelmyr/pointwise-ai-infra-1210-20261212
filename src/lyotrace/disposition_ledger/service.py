from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from lyotrace.sensor_intake.contracts import ProbeReading, ReadingIssue
from lyotrace.disposition_policy.contracts import DiagnosisVersion

from .contracts import ClaimRecord, ReleaseCertificate


SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_batches (
    batch_id TEXT PRIMARY KEY,
    payload_hash TEXT NOT NULL,
    accepted_count INTEGER NOT NULL,
    issues_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS probe_readings (
    batch_id TEXT NOT NULL,
    reading_id TEXT NOT NULL,
    diagnostic_batch TEXT NOT NULL,
    zone TEXT NOT NULL,
    point TEXT NOT NULL,
    cycle_step INTEGER NOT NULL,
    primary_value TEXT NOT NULL,
    companion_value TEXT NOT NULL,
    reference_value TEXT NOT NULL,
    suite_version INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    valid INTEGER NOT NULL,
    source_batch TEXT NOT NULL,
    PRIMARY KEY (batch_id, reading_id, revision)
);
CREATE TABLE IF NOT EXISTS diagnosis_versions (
    version INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    suite_version INTEGER NOT NULL,
    mode TEXT NOT NULL,
    release_zones_json TEXT NOT NULL,
    reject_zones_json TEXT NOT NULL,
    hold_zones_json TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_certificates (
    certificate_id TEXT PRIMARY KEY,
    diagnosis_version INTEGER NOT NULL,
    batch_id TEXT NOT NULL,
    suite_version INTEGER NOT NULL,
    release_zones_json TEXT NOT NULL,
    reject_zones_json TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_claims (
    claim_id TEXT PRIMARY KEY,
    certificate_id TEXT UNIQUE NOT NULL,
    zones_json TEXT NOT NULL,
    claimed_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DispositionLedger:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._memory: sqlite3.Connection | None = None
        if self.path == ":memory:":
            self._memory = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory.row_factory = sqlite3.Row
        else:
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            if self.path != ":memory:":
                connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        if self._memory is not None:
            return self._memory
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def record_batch(
        self,
        batch_id: str,
        readings: Iterable[ProbeReading],
        issues: Iterable[ReadingIssue],
        payload_hash: str,
    ) -> bool:
        rows = tuple(readings)
        with self._connect() as connection:
            prior = connection.execute("SELECT payload_hash FROM ingestion_batches WHERE batch_id = ?", (batch_id,)).fetchone()
            if prior is not None:
                if prior["payload_hash"] != payload_hash:
                    raise ValueError("batch id reused with different payload")
                return False
            for row in rows:
                connection.execute(
                    """
                    INSERT INTO probe_readings
                    (batch_id, reading_id, diagnostic_batch, zone, point, cycle_step,
                     primary_value, companion_value, reference_value, suite_version,
                     revision, valid, source_batch)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        row.reading_id,
                        row.batch_id,
                        row.zone,
                        row.point,
                        row.step,
                        str(row.primary),
                        str(row.companion),
                        str(row.reference),
                        row.suite_version,
                        row.revision,
                        int(row.valid),
                        row.source_batch,
                    ),
                )
            connection.execute(
                "INSERT INTO ingestion_batches VALUES (?, ?, ?, ?, ?)",
                (
                    batch_id,
                    payload_hash,
                    len(rows),
                    json.dumps([item.as_dict() for item in issues], sort_keys=True),
                    _now(),
                ),
            )
        return True

    def load_readings(self) -> tuple[ProbeReading, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT reading_id, diagnostic_batch, zone, point, cycle_step,
                       primary_value, companion_value, reference_value, suite_version,
                       revision, valid, source_batch
                FROM probe_readings ORDER BY diagnostic_batch, zone, point, cycle_step, revision
                """
            ).fetchall()
        from decimal import Decimal

        return tuple(
            ProbeReading(
                row["reading_id"],
                row["diagnostic_batch"],
                row["zone"],
                row["point"],
                row["cycle_step"],
                Decimal(row["primary_value"]),
                Decimal(row["companion_value"]),
                Decimal(row["reference_value"]),
                row["suite_version"],
                row["revision"],
                bool(row["valid"]),
                row["source_batch"],
            )
            for row in rows
        )

    def publish_diagnosis(self, decision) -> DiagnosisVersion:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO diagnosis_versions
                (batch_id, suite_version, mode, release_zones_json, reject_zones_json,
                 hold_zones_json, evidence_digest, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.batch_id,
                    decision.suite_version,
                    decision.mode,
                    json.dumps(list(decision.release_zones)),
                    json.dumps(list(decision.reject_zones)),
                    json.dumps(list(decision.hold_zones)),
                    decision.evidence_digest,
                    _now(),
                ),
            )
            version = int(cursor.lastrowid)
        result = self.get_diagnosis(version)
        if result is None:
            raise RuntimeError("published diagnosis cannot be read")
        return result

    def _diagnosis(self, row: sqlite3.Row) -> DiagnosisVersion:
        return DiagnosisVersion(
            row["version"],
            row["batch_id"],
            row["suite_version"],
            row["mode"],
            tuple(json.loads(row["release_zones_json"])),
            tuple(json.loads(row["reject_zones_json"])),
            tuple(json.loads(row["hold_zones_json"])),
            row["evidence_digest"],
            row["created_at"],
        )

    def current_diagnosis(self, batch_id: str | None = None) -> DiagnosisVersion | None:
        with self._connect() as connection:
            if batch_id is None:
                row = connection.execute("SELECT * FROM diagnosis_versions ORDER BY version DESC LIMIT 1").fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM diagnosis_versions WHERE batch_id = ? ORDER BY version DESC LIMIT 1",
                    (batch_id,),
                ).fetchone()
        return None if row is None else self._diagnosis(row)

    def get_diagnosis(self, version: int) -> DiagnosisVersion | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM diagnosis_versions WHERE version = ?", (version,)).fetchone()
        return None if row is None else self._diagnosis(row)

    def diagnosis_history(self, batch_id: str | None = None) -> tuple[DiagnosisVersion, ...]:
        with self._connect() as connection:
            if batch_id is None:
                rows = connection.execute("SELECT * FROM diagnosis_versions ORDER BY version").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM diagnosis_versions WHERE batch_id = ? ORDER BY version",
                    (batch_id,),
                ).fetchall()
        return tuple(self._diagnosis(row) for row in rows)

    def certified_zones(self, batch_id: str) -> tuple[str, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT release_zones_json FROM release_certificates WHERE batch_id = ?",
                (batch_id,),
            ).fetchall()
        zones: set[str] = set()
        for row in rows:
            zones.update(json.loads(row["release_zones_json"]))
        return tuple(sorted(zones))

    def issue_certificate(self, certificate_id: str, diagnosis: DiagnosisVersion) -> ReleaseCertificate:
        with self._connect() as connection:
            prior = connection.execute("SELECT * FROM release_certificates WHERE certificate_id = ?", (certificate_id,)).fetchone()
            if prior is not None:
                return self._certificate(prior)
            certified: set[str] = set()
            for row in connection.execute(
                "SELECT release_zones_json FROM release_certificates WHERE batch_id = ?",
                (diagnosis.batch_id,),
            ).fetchall():
                certified.update(json.loads(row["release_zones_json"]))
            scope = tuple(zone for zone in diagnosis.release_zones if zone not in certified)
            if not scope:
                raise ValueError("diagnosis has no newly releasable zones")
            connection.execute(
                "INSERT INTO release_certificates VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    certificate_id,
                    diagnosis.version,
                    diagnosis.batch_id,
                    diagnosis.suite_version,
                    json.dumps(list(scope)),
                    json.dumps(list(diagnosis.reject_zones)),
                    diagnosis.evidence_digest,
                    _now(),
                ),
            )
            row = connection.execute("SELECT * FROM release_certificates WHERE certificate_id = ?", (certificate_id,)).fetchone()
        return self._certificate(row)

    def _certificate(self, row: sqlite3.Row) -> ReleaseCertificate:
        return ReleaseCertificate(
            row["certificate_id"],
            row["diagnosis_version"],
            row["batch_id"],
            row["suite_version"],
            tuple(json.loads(row["release_zones_json"])),
            tuple(json.loads(row["reject_zones_json"])),
            row["evidence_digest"],
            row["created_at"],
        )

    def get_certificate(self, certificate_id: str) -> ReleaseCertificate | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM release_certificates WHERE certificate_id = ?", (certificate_id,)).fetchone()
        return None if row is None else self._certificate(row)

    def claim(self, claim_id: str, certificate_id: str, zones: Iterable[str]) -> ClaimRecord:
        requested = tuple(sorted(dict.fromkeys(zones)))
        with self._connect() as connection:
            prior = connection.execute("SELECT * FROM release_claims WHERE claim_id = ?", (claim_id,)).fetchone()
            if prior is not None:
                if prior["certificate_id"] != certificate_id:
                    raise ValueError("claim id reused for another certificate")
                return self._claim(prior, True)
            certificate = connection.execute(
                "SELECT * FROM release_certificates WHERE certificate_id = ?",
                (certificate_id,),
            ).fetchone()
            if certificate is None:
                raise ValueError("release certificate does not exist")
            allowed = set(json.loads(certificate["release_zones_json"]))
            if not requested or not set(requested).issubset(allowed):
                raise ValueError("requested zones exceed release certificate")
            if connection.execute("SELECT 1 FROM release_claims WHERE certificate_id = ?", (certificate_id,)).fetchone():
                raise ValueError("certificate already claimed")
            connection.execute(
                "INSERT INTO release_claims VALUES (?, ?, ?, ?)",
                (claim_id, certificate_id, json.dumps(list(requested)), _now()),
            )
            row = connection.execute("SELECT * FROM release_claims WHERE claim_id = ?", (claim_id,)).fetchone()
        return self._claim(row, False)

    def _claim(self, row: sqlite3.Row, replayed: bool) -> ClaimRecord:
        return ClaimRecord(
            row["claim_id"],
            row["certificate_id"],
            tuple(json.loads(row["zones_json"])),
            row["claimed_at"],
            replayed,
        )

    def get_claim(self, claim_id: str) -> ClaimRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM release_claims WHERE claim_id = ?", (claim_id,)).fetchone()
        return None if row is None else self._claim(row, True)
