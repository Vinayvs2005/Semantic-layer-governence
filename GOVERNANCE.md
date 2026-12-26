# KPI Governance Policy

This policy keeps BI dashboards and AI agents aligned on identical business definitions.

## 1. Lifecycle Statuses

| Status | Allowed in Production BI / AI Agents? | Requirements |
|---|---|---|
| `draft` | No (blocked by `--certified-only`) | Owner assigned, SQL compiles cleanly, under stakeholder review |
| `certified` | Yes | Executive/domain owner sign-off, explicit `exclusions`, substantive `anti_drift_notes`, semantic version bump |
| `deprecated` | No (migration window only) | Replacement KPI documented in `anti_drift_notes` |

## 2. Semantic Versioning Rules

- **MAJOR (`X.0.0`)** — Breaking definition change (e.g., changing cohort window, adding/removing an exclusion that alters historical numbers). Requires Finance/owner sign-off and re-certification.
- **MINOR (`x.Y.0`)** — Backward-compatible enhancement (e.g., adding a new `allowed_dimension` without altering totals).
- **PATCH (`x.y.Z`)** — Documentation, wording, or non-semantic formatting fix.

## 3. Pull Request Checklist

- [ ] `semantic-layer validate` passes with zero errors
- [ ] `owner` and `steward_team` are accurate
- [ ] `exclusions` explicitly state which rows/accounts are filtered out
- [ ] `anti_drift_notes` explain which common miscalculation the metric prevents
- [ ] `allowed_dimensions` only permit slices that preserve mathematical validity
- [ ] Ratio metrics use ratio-of-sums rather than averaging pre-aggregated percentages
- [ ] Version number bumped according to the rules above

## 4. AI Agent Guardrails

1. Agents **must** call the governed metric tool (`query_governed_metric`) instead of writing ad-hoc SQL against raw tables.
2. Production agents **must** pass `certified_only: true`.
3. Every agent answer quoting a KPI **must** retain provenance (`metric`, `version`, `owner`, `period`).
