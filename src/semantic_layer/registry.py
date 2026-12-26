"""Load and validate governed metric specifications from YAML."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import re
from typing import Any

import yaml

SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
METRIC_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
VALID_STATUSES = {"certified", "draft", "deprecated"}
VALID_UNITS = {"count", "currency_usd", "ratio", "percent"}
VALID_GRAINS = {"month", "month_segment", "month_region", "cohort_12m"}
REQUIRED_METRIC_FIELDS = {
    "name",
    "display_name",
    "version",
    "status",
    "owner",
    "steward_team",
    "business_definition",
    "unit",
    "rounding",
    "grain",
    "allowed_dimensions",
    "source_tables",
    "guardrails",
    "sql",
}


class GovernanceError(ValueError):
    """Raised when a metric definition or query violates governance rules."""


@dataclass(frozen=True)
class MetricDefinition:
    """Immutable representation of a governed KPI definition."""

    name: str
    display_name: str
    version: str
    status: str
    owner: str
    steward_team: str
    business_definition: str
    unit: str
    rounding: int
    grain: str
    allowed_dimensions: tuple[str, ...]
    source_tables: tuple[str, ...]
    exclusions: tuple[str, ...]
    anti_drift_notes: str
    sql: str
    dimension_expressions: dict[str, str]
    formula_human: str = ""
    default_period: str = "2026-12"
    tags: tuple[str, ...] = field(default_factory=tuple)

    def to_metadata(self) -> dict[str, Any]:
        """Return governance provenance suitable for BI tooltips and AI agents."""
        return {
            "name": self.name,
            "display_name": self.display_name,
            "version": self.version,
            "status": self.status,
            "owner": self.owner,
            "steward_team": self.steward_team,
            "business_definition": " ".join(self.business_definition.split()),
            "formula_human": self.formula_human,
            "unit": self.unit,
            "rounding": self.rounding,
            "grain": self.grain,
            "allowed_dimensions": list(self.allowed_dimensions),
            "source_tables": list(self.source_tables),
            "exclusions": list(self.exclusions),
            "anti_drift_notes": " ".join(self.anti_drift_notes.split()),
            "tags": list(self.tags),
        }


class MetricRegistry:
    """In-memory catalog of validated metric definitions."""

    def __init__(self, domain: str, version: str, metrics: dict[str, MetricDefinition]) -> None:
        self.domain = domain
        self.version = version
        self._metrics = metrics

    @classmethod
    def from_yaml(
        cls,
        spec_path: Path,
        schema_path: Path | None = None,
    ) -> "MetricRegistry":
        """Load a metric spec YAML file and run governance validation."""
        raw = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        errors = validate_spec_dict(raw, schema_path=schema_path)
        if errors:
            bullet_list = "\n  - ".join(errors)
            raise GovernanceError(f"Metric spec validation failed:\n  - {bullet_list}")

        metrics: dict[str, MetricDefinition] = {}
        for item in raw["metrics"]:
            guardrails = item["guardrails"]
            metric = MetricDefinition(
                name=item["name"],
                display_name=item["display_name"],
                version=item["version"],
                status=item["status"],
                owner=item["owner"],
                steward_team=item["steward_team"],
                business_definition=item["business_definition"],
                formula_human=item.get("formula_human", ""),
                unit=item["unit"],
                rounding=int(item["rounding"]),
                grain=item["grain"],
                default_period=item.get("default_period", "2026-12"),
                allowed_dimensions=tuple(item["allowed_dimensions"]),
                source_tables=tuple(item["source_tables"]),
                exclusions=tuple(guardrails["exclusions"]),
                anti_drift_notes=guardrails["anti_drift_notes"],
                sql=item["sql"],
                dimension_expressions=dict(item.get("dimension_expressions", {})),
                tags=tuple(item.get("tags", [])),
            )
            metrics[metric.name] = metric

        return cls(domain=raw["domain"], version=raw["version"], metrics=metrics)

    def list_metrics(self, certified_only: bool = False) -> list[MetricDefinition]:
        metrics = list(self._metrics.values())
        if certified_only:
            metrics = [m for m in metrics if m.status == "certified"]
        return sorted(metrics, key=lambda m: m.name)

    def get(self, name: str, certified_only: bool = False) -> MetricDefinition:
        if name not in self._metrics:
            available = ", ".join(sorted(self._metrics))
            raise GovernanceError(f"Unknown metric '{name}'. Available metrics: {available}")
        metric = self._metrics[name]
        if certified_only and metric.status != "certified":
            raise GovernanceError(
                f"Metric '{name}' has status '{metric.status}'. "
                "Certified-only mode blocks uncertified KPIs from production BI/AI use."
            )
        return metric


def validate_spec_dict(raw: Any, schema_path: Path | None = None) -> list[str]:
    """Validate a parsed metric spec dictionary and return a list of errors."""
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ["Top-level spec must be a YAML mapping."]

    if schema_path is not None and schema_path.exists():
        try:
            import jsonschema  # type: ignore[import-untyped]
        except ImportError:
            jsonschema = None
        if jsonschema is not None:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            validator = jsonschema.Draft202012Validator(schema)
            for err in sorted(validator.iter_errors(raw), key=lambda e: list(e.path)):
                loc = ".".join(str(p) for p in err.path) or "<root>"
                errors.append(f"[schema] {loc}: {err.message}")

    for key in ("version", "domain", "metrics"):
        if key not in raw:
            errors.append(f"Missing required top-level field '{key}'.")

    if "version" in raw and (not isinstance(raw["version"], str) or not SEMVER_RE.match(raw["version"])):
        errors.append("Top-level 'version' must follow semantic versioning (X.Y.Z).")

    raw_metrics = raw.get("metrics")
    if not isinstance(raw_metrics, list) or not raw_metrics:
        errors.append("'metrics' must be a non-empty list.")
        return errors

    seen_names: set[str] = set()
    for idx, item in enumerate(raw_metrics):
        prefix = f"metrics[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: entry must be a mapping.")
            continue

        name = item.get("name")
        if isinstance(name, str) and name:
            prefix = f"metric '{name}'"
            if not METRIC_NAME_RE.match(name):
                errors.append(f"{prefix}: name must be lowercase snake_case.")
            if name in seen_names:
                errors.append(f"{prefix}: duplicate metric name.")
            seen_names.add(name)

        missing = sorted(REQUIRED_METRIC_FIELDS - set(item.keys()))
        if missing:
            errors.append(f"{prefix}: missing required fields: {', '.join(missing)}.")

        if item.get("version") and not SEMVER_RE.match(str(item["version"])):
            errors.append(f"{prefix}: version must follow X.Y.Z format.")

        status = item.get("status")
        if status and status not in VALID_STATUSES:
            errors.append(f"{prefix}: status '{status}' must be one of {sorted(VALID_STATUSES)}.")

        unit = item.get("unit")
        if unit and unit not in VALID_UNITS:
            errors.append(f"{prefix}: unit '{unit}' must be one of {sorted(VALID_UNITS)}.")

        grain = item.get("grain")
        if grain and grain not in VALID_GRAINS:
            errors.append(f"{prefix}: grain '{grain}' must be one of {sorted(VALID_GRAINS)}.")

        allowed_dims = item.get("allowed_dimensions", [])
        dim_exprs = item.get("dimension_expressions", {})
        if isinstance(allowed_dims, list) and isinstance(dim_exprs, dict):
            for dim in allowed_dims:
                if dim not in dim_exprs:
                    errors.append(
                        f"{prefix}: allowed dimension '{dim}' is missing from 'dimension_expressions'."
                    )

        guardrails = item.get("guardrails")
        if isinstance(guardrails, dict):
            exclusions = guardrails.get("exclusions")
            notes = guardrails.get("anti_drift_notes")
            if status == "certified" and not exclusions:
                errors.append(f"{prefix}: certified metrics must document at least one exclusion rule.")
            if status == "certified" and (not isinstance(notes, str) or len(notes.strip()) < 10):
                errors.append(f"{prefix}: certified metrics must include substantive anti_drift_notes.")

        sql = item.get("sql", "")
        if isinstance(sql, str):
            if "{group_by_select}" not in sql or "{group_by_clause}" not in sql:
                errors.append(
                    f"{prefix}: sql template must contain '{{group_by_select}}' and '{{group_by_clause}}'."
                )
            if grain == "cohort_12m" and ":baseline_period" not in sql:
                errors.append(f"{prefix}: cohort_12m metric sql must reference ':baseline_period'.")

    return errors
