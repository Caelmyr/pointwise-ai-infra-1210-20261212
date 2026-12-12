from __future__ import annotations

import argparse
import json
from pathlib import Path

from lyotrace.application import LyophilizationApplication
from lyotrace.demo import run_demo
from lyotrace.diagnostic_replay.service import measure_diagnosis, run_fuzz
from lyotrace.disposition_policy.service import STRATEGIES, STRATEGY_ZONE_EARLY
from lyotrace.http_api import build_server


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description="Freeze-dryer thermal diagnosis")
    main.add_argument("--db", default="lyotrace.db")
    main.add_argument("--strategy", choices=STRATEGIES, default=STRATEGY_ZONE_EARLY)
    commands = main.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    bench = commands.add_parser("bench")
    bench.add_argument("--readings", type=int, default=4000)
    fuzz = commands.add_parser("fuzz")
    fuzz.add_argument("--trials", type=int, default=30)
    ingest = commands.add_parser("ingest")
    ingest.add_argument("--batch-id", required=True)
    ingest.add_argument("--file", required=True)
    settle = commands.add_parser("settle")
    settle.add_argument("--batch-id")
    commands.add_parser("evidence")
    commands.add_parser("current")
    commands.add_parser("history")
    issue = commands.add_parser("issue")
    issue.add_argument("--certificate-id", required=True)
    claim = commands.add_parser("claim")
    claim.add_argument("--claim-id", required=True)
    claim.add_argument("--certificate-id", required=True)
    claim.add_argument("--zones", nargs="+", required=True)
    commands.add_parser("audit")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=24482)
    return main


def _zones(raw: list[str]) -> list[str]:
    zones: list[str] = []
    for item in raw:
        zones.extend(part for part in item.split(",") if part)
    return zones


def main() -> None:
    args = parser().parse_args()
    if args.command == "demo":
        print(json.dumps(run_demo(), ensure_ascii=False, indent=2, sort_keys=True))
        return
    if args.command == "bench":
        print(json.dumps(measure_diagnosis(args.readings).as_dict(), sort_keys=True))
        return
    if args.command == "fuzz":
        result = run_fuzz(args.trials)
        print(json.dumps(result, sort_keys=True))
        if not result["passed"]:
            raise SystemExit(1)
        return
    try:
        _run_command(args)
    except ValueError as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False, sort_keys=True))
        raise SystemExit(2) from error


def _run_command(args: argparse.Namespace) -> None:
    app = LyophilizationApplication(args.db, strategy=args.strategy)
    if args.command == "ingest":
        rows = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise SystemExit("input file must contain an array")
        print(json.dumps(app.ingest(args.batch_id, rows), ensure_ascii=False, sort_keys=True))
        return
    if args.command == "settle":
        print(json.dumps(app.settle(args.batch_id), ensure_ascii=False, sort_keys=True))
        return
    if args.command == "evidence":
        print(json.dumps(app.assess(), ensure_ascii=False, sort_keys=True))
        return
    if args.command == "current":
        print(json.dumps({"current": app.current()}, ensure_ascii=False, sort_keys=True))
        return
    if args.command == "history":
        print(json.dumps({"history": app.diagnosis_history()}, ensure_ascii=False, sort_keys=True))
        return
    if args.command == "issue":
        print(json.dumps(app.issue_certificate(args.certificate_id), ensure_ascii=False, sort_keys=True))
        return
    if args.command == "claim":
        print(
            json.dumps(
                app.claim(args.claim_id, args.certificate_id, _zones(args.zones)),
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return
    if args.command == "audit":
        print(json.dumps(app.audit(), ensure_ascii=False, sort_keys=True))
        return
    if args.command == "serve":
        server = build_server(app, args.host, args.port)
        print(json.dumps({"status": "listening", "host": args.host, "port": args.port, "strategy": args.strategy}))
        server.serve_forever()


if __name__ == "__main__":
    main()
