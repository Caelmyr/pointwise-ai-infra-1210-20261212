from __future__ import annotations

from decimal import Decimal
import random
import time
import tracemalloc
from typing import Iterable

from lyotrace.paired_profile.service import build_profile
from lyotrace.sensor_intake.contracts import ProbeReading

from .contracts import BenchSample, ReplayCase


def build_synthetic_readings(count: int, seed: int = 13) -> tuple[ProbeReading, ...]:
    if count < 6:
        raise ValueError("count must be at least 6")
    rng = random.Random(seed)
    zones = (("z1", Decimal("2"), Decimal("0")), ("z2", Decimal("2"), Decimal("2")), ("z3", Decimal("0"), Decimal("0")))
    rows = []
    for index in range(count):
        zone, bias, field = zones[index % 3]
        companion = Decimal("-42") + Decimal(rng.randint(-2, 2)) / Decimal("10")
        reference = Decimal("-42")
        primary = companion + bias + field
        rows.append(
            ProbeReading(
                f"sim-{index:06d}",
                f"B{index // 9:04d}",
                zone,
                f"p{index:06d}",
                0,
                primary,
                companion,
                reference,
                5,
                1,
                True,
                f"batch-{index % 7}",
            )
        )
    return tuple(rows)


def partition_case(seed: int, count: int = 240, batches: int = 6) -> ReplayCase:
    rows = list(build_synthetic_readings(count, seed))
    rng = random.Random(seed)
    rng.shuffle(rows)
    buckets: list[list[ProbeReading]] = [[] for _ in range(batches)]
    for index, row in enumerate(rows):
        buckets[rng.randrange(batches)].append(row)
    # Replay uses a single authored diagnostic batch; source_batch partitions are labels only.
    normalized = [
        ProbeReading(
            row.reading_id, "B0000", row.zone, row.point, row.step,
            row.primary, row.companion, row.reference, row.suite_version,
            row.revision, row.valid, row.source_batch,
        )
        for row in rows
    ]
    digest = build_profile(normalized, 5).input_digest
    return ReplayCase(seed, tuple(tuple(bucket) for bucket in buckets), digest)


def replay(case: ReplayCase) -> dict[str, object]:
    rows = [row for batch in case.batches for row in batch]
    normalized = [
        ProbeReading(
            row.reading_id, "B0000", row.zone, row.point, row.step,
            row.primary, row.companion, row.reference, row.suite_version,
            row.revision, row.valid, row.source_batch,
        )
        for row in rows
    ]
    first = build_profile(normalized, 5)
    second = build_profile(reversed(normalized), 5)
    return {
        "seed": case.seed,
        "equal": first.input_digest == second.input_digest == case.expected_digest,
        "readings": len(rows),
        "zones": len(first.zones),
    }


def run_fuzz(trials: int, count: int = 240, batches: int = 6) -> dict[str, object]:
    if trials < 1:
        raise ValueError("trials must be positive")
    outcomes = [replay(partition_case(seed, count, batches)) for seed in range(trials)]
    return {
        "trials": trials,
        "passed": all(item["equal"] for item in outcomes),
        "readings_per_trial": count,
        "batches": batches,
    }


def measure_diagnosis(count: int) -> BenchSample:
    rows = build_synthetic_readings(count)
    normalized = [
        ProbeReading(
            row.reading_id, "B0000", row.zone, row.point, row.step,
            row.primary, row.companion, row.reference, row.suite_version,
            row.revision, row.valid, row.source_batch,
        )
        for row in rows
    ]
    tracemalloc.start()
    profile = build_profile(normalized, 5)
    timings: list[float] = []
    for _ in range(5):
        started = time.perf_counter()
        profile = build_profile(normalized, 5)
        timings.append((time.perf_counter() - started) * 1000)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed = sum(timings) / len(timings)
    ordered = sorted(timings)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    return BenchSample(
        readings=count,
        elapsed_ms=elapsed,
        p95_ms=p95,
        throughput=count / max(elapsed / 1000, 1e-9),
        peak_kib=peak / 1024,
        digest=profile.input_digest,
    )


def partition_sizes(case: ReplayCase) -> tuple[int, ...]:
    return tuple(len(batch) for batch in case.batches)


def compare_cases(left: ReplayCase, right: ReplayCase) -> dict[str, object]:
    return {
        "same_digest": left.expected_digest == right.expected_digest,
        "same_readings": sum(partition_sizes(left)) == sum(partition_sizes(right)),
        "left_batches": partition_sizes(left),
        "right_batches": partition_sizes(right),
        "both_pass": replay(left)["equal"] and replay(right)["equal"],
    }


def digest_count(cases: Iterable[ReplayCase]) -> int:
    return len({case.expected_digest for case in cases})


def total_readings(case: ReplayCase) -> int:
    return sum(partition_sizes(case))
