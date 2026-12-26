"""Command-line interface for validating and querying governed KPIs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .engine import SemanticEngine
from .registry import GovernanceError, MetricRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC = REPO_ROOT / "metrics" / "saas_kpis.yaml"
DEFAULT_SCHEMA = REPO_ROOT / "schema" / "metric_spec.schema.json"
DEFAULT_DDL = REPO_ROOT / "sql" / "ddl.sql"
DEFAULT_DATA_DIR = REPO_ROOT / "data" / "sample"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="semantic-layer",
        description="Validate, inspect, and query governed business KPIs.",
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC, help="Path to metric YAML spec.")
    parser.add_argument(
        "--schema", type=Path, default=DEFAULT_SCHEMA, help="Path to JSON Schema file."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Validate metric specs against governance rules.")

    list_cmd = sub.add_parser("list", help="List available metrics and governance status.")
    list_cmd.add_argument(
        "--certified-only", action="store_true", help="Show only certified metrics."
    )

    query_cmd = sub.add_parser("query", help="Execute a governed KPI query.")
    query_cmd.add_argument("metric", help="Metric name (e.g., net_revenue_retention).")
    query_cmd.add_argument(
        "--by",
        default="",
        help="Comma-separated dimensions to group by (e.g., segment,region).",
    )
    query_cmd.add_argument("--period", default=None, help="Reporting month (YYYY-MM).")
    query_cmd.add_argument("--baseline", default=None, help="Baseline cohort month (YYYY-MM).")
    query_cmd.add_argument(
        "--certified-only",
        action="store_true",
        help="Block draft/deprecated metrics (recommended for AI agents).",
    )
    query_cmd.add_argument(
        "--show-sql", action="store_true", help="Include compiled SQL in JSON output."
    )

    drift_cmd = sub.add_parser(
        "compare-drift",
        help="Compare governed KPIs against common un-governed SQL bugs.",
    )
    drift_cmd.add_argument("--period", default="2026-12", help="Reporting month (YYYY-MM).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        registry = MetricRegistry.from_yaml(args.spec, schema_path=args.schema)

        if args.command == "validate":
            metrics = registry.list_metrics()
            certified = sum(1 for m in metrics if m.status == "certified")
            print(
                f"OK: {len(metrics)} metrics validated in '{registry.domain}' "
                f"(v{registry.version}; {certified} certified)."
            )
            return 0

        if args.command == "list":
            rows = [m.to_metadata() for m in registry.list_metrics(args.certified_only)]
            print(json.dumps(rows, indent=2))
            return 0

        with SemanticEngine(
            registry=registry,
            ddl_path=DEFAULT_DDL,
            data_dir=DEFAULT_DATA_DIR,
        ) as engine:
            if args.command == "query":
                dims = [d.strip() for d in args.by.split(",") if d.strip()]
                payload = engine.query(
                    metric_name=args.metric,
                    group_by=dims,
                    period=args.period,
                    baseline_period=args.baseline,
                    certified_only=args.certified_only,
                    include_sql=args.show_sql,
                )
                print(json.dumps(payload, indent=2))
                return 0

            if args.command == "compare-drift":
                report = engine.compare_drift(period=args.period)
                print(json.dumps(report, indent=2))
                return 0

    except GovernanceError as exc:
        print(f"Governance error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
