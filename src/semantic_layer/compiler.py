"""Compile governed metric definitions into deterministic SQL."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Sequence

from .registry import GovernanceError, MetricDefinition

PERIOD_RE = re.compile(r"^([0-9]{4})-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class CompiledQuery:
    """Deterministic SQL query and bound parameters ready for execution."""

    metric: MetricDefinition
    sql: str
    params: dict[str, str]
    group_by: tuple[str, ...]


def validate_period(period: str) -> str:
    """Ensure a reporting period strictly matches YYYY-MM."""
    if not PERIOD_RE.match(period):
        raise GovernanceError(f"Invalid period '{period}'. Expected format YYYY-MM.")
    return period


def previous_year_period(period: str) -> str:
    """Return the period exactly 12 months prior to `period` (YYYY-MM)."""
    match = PERIOD_RE.match(period)
    if not match:
        raise GovernanceError(f"Invalid period '{period}'. Expected format YYYY-MM.")
    year = int(match.group(1))
    month = match.group(2)
    return f"{year - 1:04d}-{month}"


def compile_metric_query(
    metric: MetricDefinition,
    group_by: Sequence[str] = (),
    period: str | None = None,
    baseline_period: str | None = None,
) -> CompiledQuery:
    """Compile a metric definition into parameterized ANSI/SQLite SQL.

    Rejects unauthorized dimensions so BI tools and AI agents cannot slice KPIs
    in ways that violate governance rules or produce inconsistent totals.
    """
    normalized_dims = tuple(dim.strip() for dim in group_by if dim.strip())
    disallowed = [dim for dim in normalized_dims if dim not in metric.allowed_dimensions]
    if disallowed:
        raise GovernanceError(
            f"Dimension(s) {disallowed} are not permitted for metric '{metric.name}'. "
            f"Allowed dimensions: {list(metric.allowed_dimensions)}."
        )

    # Deduplicate while preserving requested order.
    deduped_dims: list[str] = []
    for dim in normalized_dims:
        if dim not in deduped_dims:
            deduped_dims.append(dim)

    resolved_period = validate_period(period or metric.default_period)
    params: dict[str, str] = {"period": resolved_period}

    if ":baseline_period" in metric.sql:
        resolved_baseline = validate_period(baseline_period or previous_year_period(resolved_period))
        params["baseline_period"] = resolved_baseline

    if deduped_dims:
        select_parts = [f"{metric.dimension_expressions[dim]} AS {dim}" for dim in deduped_dims]
        group_exprs = [metric.dimension_expressions[dim] for dim in deduped_dims]
        group_by_select = ", ".join(select_parts) + ","
        group_by_clause = (
            f"GROUP BY {', '.join(group_exprs)}\n"
            f"ORDER BY {', '.join(deduped_dims)}"
        )
    else:
        group_by_select = ""
        group_by_clause = ""

    compiled_sql = (
        metric.sql.replace("{group_by_select}", group_by_select)
        .replace("{group_by_clause}", group_by_clause)
        .strip()
    )

    return CompiledQuery(
        metric=metric,
        sql=compiled_sql,
        params=params,
        group_by=tuple(deduped_dims),
    )
