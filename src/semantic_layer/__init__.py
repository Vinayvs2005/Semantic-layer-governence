"""Semantic Layer Governance package.

Defines, validates, compiles, and executes governed business KPIs so BI tools
and AI agents always compute identical numbers without metric drift.
"""

from .compiler import CompiledQuery, compile_metric_query, previous_year_period
from .engine import SemanticEngine
from .registry import GovernanceError, MetricDefinition, MetricRegistry

__all__ = [
    "CompiledQuery",
    "GovernanceError",
    "MetricDefinition",
    "MetricRegistry",
    "SemanticEngine",
    "compile_metric_query",
    "previous_year_period",
]
