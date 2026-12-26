# semantic-layer-governance

> Define business KPIs once so BI dashboards and AI agents compute identical numbers — without metric drift.

## Why This Repo Exists

When teams let dashboards, spreadsheets, and AI agents each write their own SQL, business KPIs quietly diverge:
- **Active Customer** shifts depending on whether trials or internal QA accounts are excluded.
- **Net Revenue Retention (NRR)** gets inflated when new logos sneak into the cohort or churned rows drop via an `INNER JOIN`.
- **Gross Margin** gets distorted by averaging segment percentages instead of computing a ratio of sums (Simpson's paradox).

This repository provides a minimal, runnable reference implementation of **Semantic Layer Governance**:
1. **Metrics-as-Code (`metrics/saas_kpis.yaml`)** — versioned KPI definitions with owners, steward teams, grain, rounding, allowed dimensions, exclusions, and anti-drift guardrails.
2. **Schema & Policy Validation (`schema/metric_spec.schema.json`)** — enforces required governance metadata before a KPI can be marked `certified`.
3. **Deterministic SQL Compiler (`src/semantic_layer/compiler.py`)** — compiles authorized metric + dimension requests into parameterized ANSI/SQLite SQL.
4. **Shared Query Layer for BI & AI (`src/semantic_layer/cli.py`, `examples/agent_tool_schema.json`)** — exposes the exact same governed contract to dashboards and tool-calling AI agents (with `--certified-only` enforcement).

## Drift Prevention Demo (Sample Data: `2026-12` vs `2025-12`)

| KPI | Governed Value | Common Naive SQL Bug | Naive Value | Drift |
|---|---:|---|---:|---:|
| `active_customer` | **7** | Includes trials & internal QA tenant | 9 | +2 |
| `mrr` | **$40,000.00** | Forgets `is_internal = 0` filter | $42,000.00 | +$2,000.00 |
| `net_revenue_retention` | **110.00%** | Includes new logo MRR acquired post-baseline | 133.33% | +23.33 pts |
| `gross_margin` | **77.30%** | Averages segment margins (Simpson's paradox) | 71.43% | -5.87 pts |

## Project Layout

```text
semantic-layer-governance/
├── metrics/
│   └── saas_kpis.yaml              # Single source of truth for KPIs
├── schema/
│   └── metric_spec.schema.json     # JSON Schema validating metric specs
├── sql/
│   └── ddl.sql                     # Relational table definitions
├── data/sample/
│   ├── customers.csv               # External + internal QA accounts
│   ├── monthly_subscriptions.csv   # Baseline (2025-12) & current (2026-12)
│   └── monthly_financials.csv      # Revenue & COGS by segment/region
├── examples/
│   └── agent_tool_schema.json      # Function-calling contract for AI agents
├── src/semantic_layer/
│   ├── registry.py                 # YAML loader & governance validator
│   ├── compiler.py                 # Deterministic SQL compiler & guardrails
│   ├── engine.py                   # SQLite runner & drift comparison
│   └── cli.py                      # CLI: validate, list, query, compare-drift
├── GOVERNANCE.md                   # KPI lifecycle & change-control policy
├── pyproject.toml
└── requirements.txt
```

## Quickstart

Requires **Python 3.10+**.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[validation]"

# 1. Validate all metric specs against governance rules & JSON Schema
semantic-layer validate

# 2. List certified KPIs and provenance (for BI catalogs & AI agent discovery)
semantic-layer list --certified-only

# 3. Query a governed KPI with compiled SQL provenance
semantic-layer query net_revenue_retention --by segment --certified-only --show-sql

# 4. Run the drift comparison against naive SQL mistakes
semantic-layer compare-drift --period 2026-12
```

## Included KPIs

| Metric | Status | Owner | Grain | Allowed Dimensions |
|---|---|---|---|---|
| `active_customer` | `certified` | `vp-finance@example.com` | `month` | `month`, `segment`, `region` |
| `mrr` | `certified` | `vp-finance@example.com` | `month` | `month`, `segment`, `region` |
| `net_revenue_retention` | `certified` | `cfo@example.com` | `cohort_12m` | `segment`, `region` |
| `gross_margin` | `certified` | `cfo@example.com` | `month` | `month`, `segment`, `region` |
| `logo_churn_rate` | `draft` | `vp-cs@example.com` | `cohort_12m` | `segment`, `region` |

See [GOVERNANCE.md](GOVERNANCE.md) for the certification lifecycle and change-control rules.
