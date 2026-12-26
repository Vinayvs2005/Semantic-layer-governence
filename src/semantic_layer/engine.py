"""Execute governed semantic queries against a local SQLite warehouse."""

from __future__ import annotations

import csv
from pathlib import Path
import sqlite3
from typing import Any, Sequence

from .compiler import compile_metric_query, previous_year_period
from .registry import MetricRegistry


class SemanticEngine:
    """Loads sample business tables into SQLite and executes governed KPIs."""

    def __init__(
        self,
        registry: MetricRegistry,
        ddl_path: Path,
        data_dir: Path,
        db_path: str = ":memory:",
    ) -> None:
        self.registry = registry
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._load_schema(ddl_path)
        self._load_csv_table(data_dir / "customers.csv", "customers")
        self._load_csv_table(data_dir / "monthly_subscriptions.csv", "monthly_subscriptions")
        self._load_csv_table(data_dir / "monthly_financials.csv", "monthly_financials")

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "SemanticEngine":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _load_schema(self, ddl_path: Path) -> None:
        self.conn.executescript(ddl_path.read_text(encoding="utf-8"))

    def _load_csv_table(self, csv_path: Path, table_name: str) -> None:
        with csv_path.open(mode="r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
        if not rows:
            return
        columns = list(rows[0].keys())
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
        values = [tuple(row[col] for col in columns) for row in rows]
        self.conn.executemany(sql, values)
        self.conn.commit()

    def query(
        self,
        metric_name: str,
        group_by: Sequence[str] = (),
        period: str | None = None,
        baseline_period: str | None = None,
        certified_only: bool = False,
        include_sql: bool = False,
    ) -> dict[str, Any]:
        """Run a governed KPI query and return values with full provenance."""
        metric = self.registry.get(metric_name, certified_only=certified_only)
        compiled = compile_metric_query(
            metric=metric,
            group_by=group_by,
            period=period,
            baseline_period=baseline_period,
        )
        cursor = self.conn.execute(compiled.sql, compiled.params)
        rows = [dict(row) for row in cursor.fetchall()]

        payload: dict[str, Any] = {
            "metric": metric.name,
            "display_name": metric.display_name,
            "version": metric.version,
            "status": metric.status,
            "owner": metric.owner,
            "unit": metric.unit,
            "params": compiled.params,
            "group_by": list(compiled.group_by),
            "results": rows,
        }
        if include_sql:
            payload["compiled_sql"] = compiled.sql
        return payload

    def compare_drift(self, period: str = "2026-12") -> list[dict[str, Any]]:
        """Contrast governed KPI outputs with common un-governed SQL mistakes."""
        baseline = previous_year_period(period)
        naive_queries: list[tuple[str, str, str, dict[str, str]]] = [
            (
                "active_customer",
                "Counts trial accounts and forgets to exclude internal QA tenants.",
                """
                SELECT COUNT(DISTINCT customer_id) AS value
                FROM monthly_subscriptions
                WHERE month = :period
                  AND status IN ('active', 'trial')
                """,
                {"period": period},
            ),
            (
                "mrr",
                "Forgets to exclude internal QA tenant MRR.",
                """
                SELECT ROUND(SUM(mrr_usd), 2) AS value
                FROM monthly_subscriptions
                WHERE month = :period
                  AND status = 'active'
                """,
                {"period": period},
            ),
            (
                "net_revenue_retention",
                "Accidentally includes new logos acquired after the baseline month.",
                """
                WITH start_mrr AS (
                  SELECT SUM(ms.mrr_usd) AS val
                  FROM monthly_subscriptions ms
                  INNER JOIN customers c ON ms.customer_id = c.customer_id
                  WHERE ms.month = :baseline_period AND ms.status = 'active' AND c.is_internal = 0
                ),
                end_mrr AS (
                  SELECT SUM(ms.mrr_usd) AS val
                  FROM monthly_subscriptions ms
                  INNER JOIN customers c ON ms.customer_id = c.customer_id
                  WHERE ms.month = :period AND ms.status = 'active' AND c.is_internal = 0
                )
                SELECT ROUND((end_mrr.val * 100.0) / NULLIF(start_mrr.val, 0.0), 2) AS value
                FROM start_mrr, end_mrr
                """,
                {"period": period, "baseline_period": baseline},
            ),
            (
                "gross_margin",
                "Averages segment margins instead of using ratio-of-sums (Simpson's paradox).",
                """
                SELECT ROUND(
                  AVG((subscription_revenue_usd - cogs_usd) * 100.0 / NULLIF(subscription_revenue_usd, 0.0)),
                  2
                ) AS value
                FROM monthly_financials
                WHERE month = :period
                """,
                {"period": period},
            ),
        ]

        comparisons: list[dict[str, Any]] = []
        for metric_name, bug_description, naive_sql, params in naive_queries:
            governed_res = self.query(
                metric_name=metric_name,
                period=period,
                baseline_period=baseline,
                certified_only=True,
            )
            governed_value = governed_res["results"][0][metric_name]
            naive_value = self.conn.execute(naive_sql, params).fetchone()["value"]
            delta = round(float(naive_value) - float(governed_value), 2)
            comparisons.append(
                {
                    "metric": metric_name,
                    "unit": governed_res["unit"],
                    "period": period,
                    "governed_value": governed_value,
                    "naive_value": naive_value,
                    "drift_delta": delta,
                    "root_cause": bug_description,
                }
            )
        return comparisons
