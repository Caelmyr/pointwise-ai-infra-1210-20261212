from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ReplayCase:
    seed: int
    batches: tuple[tuple, ...]
    expected_digest: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "batch_sizes": [len(batch) for batch in self.batches],
            "expected_digest": self.expected_digest,
        }


@dataclass(frozen=True)
class BenchSample:
    readings: int
    elapsed_ms: float
    p95_ms: float
    throughput: float
    peak_kib: float
    digest: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "readings": self.readings,
            "elapsed_ms": round(self.elapsed_ms, 3),
            "p95_ms": round(self.p95_ms, 3),
            "throughput": round(self.throughput, 2),
            "peak_kib": round(self.peak_kib, 2),
            "digest": self.digest,
        }
