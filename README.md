# SRE Standards

**Central control repository for SRE standards** — define a check once, distribute it to every service.

**Repo version:** see [`VERSION`](VERSION) (2.1.0) · **Last updated:** 2026-12-29

---

## What this repo does

SRE Standards answers one question at the moment code is written: **which reliability, resilience, operability, and observability gaps does this repo (or this change) have?**

It contains two layers:

| Layer | What it is | Status |
|---|---|---|
| **Commit-time gap report** (`poc/`) | One deterministic Python script — 29 repo checks + 3 diff checks — that emits a JSON report and a human-readable summary. No agent, no network, no enforcement. A central dashboard aggregates reports by product. | **Current / recommended** (PoC, 2026-12-29) |
| **Pattern framework** (`mappings/`, `generators/`, `generated/`, `skills/`, `.github/workflows/`) | YAML pattern definitions → auto-generated bash check scripts, Claude skills, and a reusable GitHub Actions workflow. Services reference the central workflow `@main` — zero sync. | Existing (v2.1.0) |

Both layers are **advisory and non-blocking**: they surface gaps with evidence and fix guidance; the engineer decides whether to fix now or carry a known gap.

### What it helps with

- **Early gap visibility** — the same reliability, resilience, operability, and observability artifacts that design reviews, NPI, and PRR ask for are surfaced at the commit/PR that introduces them, with evidence (`file:line`) and a fix hint.
- **Consistency** — every service is checked against the same standards, defined once in this repo.
- **Central view** — every run emits JSON, so gaps are visible by product on one dashboard instead of scattered across repos.

> This does **not** automate NPI or PRR and changes no review process. It is an SRE standards report; whether a reviewer later finds it useful is a bonus.

---

## Quick start — service owners

### 1. Run the report locally

```bash
# Whole-repo scan
python3 poc/sre_report.py --repo /path/to/your-service --out sre-report

# Diff mode (commit-time): also runs the 3 change-scoped checks
python3 poc/sre_report.py --repo . --base main --out sre-report
```

Requirements: Python 3.9+ and PyYAML (`pip install pyyaml`; without it, YAML-based checks fall back to regex).
Exit code is always 0 — the report is advisory.

Output:
- `sre-report/<repo>.json` — machine-readable result (for the central dashboard)
- `sre-report/summary.json` — one-line-per-product roll-up
- stdout — the human-readable report: score + PASS/FAIL per check with severity, standard, question, evidence

### 2. Run it on every PR (non-blocking comment)

Copy `.github/workflows/sre-standards-report.yml` into your service repo (it needs `scripts/sre_report.py` in the repo — vendor the script or fetch it in a checkout step). On each PR it:

1. checks out with full history and runs `scripts/sre_report.py --repo . --base origin/<base> --out sre-report`
2. uploads the JSON report as an artifact
3. posts/updates **one** PR comment with the latest report (found by the `<!-- sre-standards-report -->` marker)

A working reference is in `ns-fazhar/payment-service` (workflow + `scripts/sre_report.py`; demo PR #5).

```yaml
name: SRE Standards Report (PoC)

on:
  pull_request:
    branches: [main, develop]
  workflow_dispatch:
    inputs:
      base_branch:
        default: 'main'
        type: string

permissions:
  contents: read
  pull-requests: write

jobs:
  report:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install pyyaml
      - name: Determine base ref
        id: base
        run: |
          if [ "${{ github.event_name }}" = "workflow_dispatch" ]; then
            echo "base=origin/${{ inputs.base_branch || 'main' }}" >> "$GITHUB_OUTPUT"
          else
            echo "base=origin/${{ github.event.pull_request.base.ref }}" >> "$GITHUB_OUTPUT"
          fi
      - run: python3 scripts/sre_report.py --repo . --base "${{ steps.base.outputs.base }}" --out sre-report
      - uses: actions/upload-artifact@v4
        with:
          name: sre-standards-report
          path: sre-report/
      # ... build comment.md from the JSON and post/update the PR comment (see payment-service for the full file)
```

### 3. Central dashboard

```bash
python3 poc/build_dashboard.py sre-report/
```

Aggregates every `*.json` in the directory into `dashboard.html`: per-product readiness score, open gaps, and most-common-gaps across products.

### Legacy: pattern framework checks

The original zero-sync framework still works and is unchanged:

```yaml
# .github/workflows/sre-checks.yml in your service repo
name: SRE Checks
on:
  pull_request:
    branches: [main, develop]
jobs:
  sre-standard-checks:
    permissions:
      contents: read
      pull-requests: write
    uses: ns-fazhar/sre-standards/.github/workflows/sre-standard-checks.yml@main
    with:
      fail_on_issues: false
```

Local options for the legacy scripts:
- **Claude skills** — install from `skills/` (`sre-checks.md`, `operability.md`, `observability.md`, `npi.md`) and run `/sre-checks`, `/operability`, etc.
- **Shell scripts** — `curl -fsSL https://raw.githubusercontent.com/ns-fazhar/sre-standards/main/generated/check-sre.sh | bash` (same for `check-operability.sh`, `check-observability.sh`, `check-npi.sh`)
- **Makefile** — see `templates/service-sre-checks.yml` for the copy-paste target set

---

## Check reference — `poc/sre_report.py`

**29 repo checks** (run always) + **3 diff checks** (run with `--base <ref>`).
Each finding carries: status (pass/fail/na) · severity · SRE standard · review question (PRC/PRR/NPI) · evidence · message.
A check that does not apply (e.g. Helm checks on a repo with no chart) is `na` and excluded from the score.

### Reliability (4)

| Check | What it detects | Severity | Maps to |
|---|---|---|---|
| `health_readiness` | `/health`, `/healthz`, `/ready`, `/readiness`, `/livez` route or probe | blocking | PRR Failure Scenarios |
| `graceful_shutdown` | SIGTERM handling, shutdown hook, or `terminationGracePeriodSeconds` | warning | PRR Failure Scenarios |
| `termination_grace_period` | Chart sets `terminationGracePeriodSeconds` or a `preStop` drain hook | warning | PRR Failure Scenarios |
| `resource_leak` | Bare `open()` (Python), unclosed HTTP body (Go), resource outside try-with-resources (Java) | warning | PRR Failure Scenarios |

### Resilience (11)

| Check | What it detects | Severity | Maps to |
|---|---|---|---|
| `helm_probes_present` | Deployment template has liveness **and** readiness probe | blocking | PRC Q3.1 / PRR health check |
| `helm_resources_present` | `resources.requests` and `limits` set (template or values) | blocking | PRC Q6.1 |
| `helm_pdb_present` | Chart with a Deployment has a PodDisruptionBudget | warning | PRR acceptable loss |
| `helm_hpa_present` | Chart with a Deployment has a HorizontalPodAutoscaler | warning | PRC Q7.1 |
| `replicas_min_two` | `replicas` / HPA `minReplicas` ≥ 2 (templated-unresolvable → na) | warning | PRR acceptable loss / redundancy |
| `startup_probe` | Liveness with `initialDelaySeconds` ≥ 30s and no startupProbe | warning | PRC Q3.1 |
| `topology_spread_configured` | `topologySpreadConstraints` present | warning | NPI Operational concerns |
| `pod_anti_affinity_configured` | `podAntiAffinity` present | warning | NPI Operational concerns |
| `priority_class_configured` | `priorityClassName` present | warning | NPI Operational concerns |
| `http_timeouts` | HTTP/AWS client calls without a timeout (Python, Go, Java, JS/TS) | blocking | PRR Failure Scenarios / cascading failures |
| `retry_exponential_backoff` | External-service calls present but no retry/backoff handling in repo | warning | PRR Failure Scenarios |

### Operability (9)

| Check | What it detects | Severity | Maps to |
|---|---|---|---|
| `dockerfile_present` | A Dockerfile exists | warning | PRC Q11.1 |
| `dockerfile_base_pinned` | Base image is `:latest` or untagged | warning | PRC Q11.1 |
| `dockerignore_present` | Dockerfile exists but no `.dockerignore` | warning | PRC Q11.1 |
| `image_not_latest` | `:latest` without a digest in deployment manifests | warning | PRC Q11.1 |
| `deployment_strategy_configured` | Rollout strategy (`strategy` / maxSurge / maxUnavailable) declared | warning | PRR Deployment Sequence |
| `strategy_max_unavailable_zero` | `maxUnavailable: 0` (zero-downtime rollout); undeclared → na | warning | PRR Deployment Sequence |
| `architecture_docs_present` | Architecture doc or diagram exists | warning | NPI doc #2 / PRR Architecture Review |
| `rollback_plan_doc_present` | Deployment or rollback plan doc exists | warning | NPI doc #7 / PRR Deployment Sequence |
| `runbook_link_present` | Runbook / on-call / playbook reference in docs | warning | NPI doc #8 / PRC Q9.2 |

### Observability (5)

| Check | What it detects | Severity | Maps to |
|---|---|---|---|
| `metrics_endpoint` | `/metrics` route, Prometheus client, or scrape config | blocking | PRC Q4.2 |
| `alert_rules_present` | Prometheus rule file in the repo (may live in a central monitoring repo) | warning | PRC Q4.1 |
| `alert_metadata_complete` | Every alert has `team`, `priority`, `runbook`, `dashboard` | warning | PRC Q4.1 |
| `runbook_linked_to_alerts` | Every alert has a `runbook` / `runbook_url` key | warning | NPI impl #4 |
| `servicemonitor_present` | Chart with a Deployment has a ServiceMonitor | warning | PRC Q4.2 |

### Diff mode — `--base <ref>` (3)

| Check | What it detects | Severity | Maps to |
|---|---|---|---|
| `database_migrations` | Model/entity change without a migration file (Python, Go, Java, Play/Scala `evolutions/`) | warning | NPI data consistency |
| `test_coverage` | Changed/new source file without a corresponding test file | warning | NPI impl #5 |
| `api_breaking_changes` | `DROP`/`RENAME` in schema changes, or a removed route decorator | warning | NPI backwards compatibility |

### Advisory scores on 6 real repos (2026-12-29)

| Product | Score |
|---|---|
| dspm-be | 11/13 (84.6%) |
| aicc | 15/26 (57.7%) |
| dlp-validator | 15/25 (60.0%) |
| spm-events | 15/25 (60.0%) |
| dspm-operator | 15/25 (60.0%) |
| payment-service | 7/13 (53.8%) |

Most common gaps: `alert_rules_present` (6/6), `topology_spread_configured` / `pod_anti_affinity_configured` / `deployment_strategy_configured` / `rollback_plan_doc_present` (4 each).

### Honest boundaries

- **Advisory only** — surfaces gaps; the team decides.
- **Presence ≠ quality** — doc checks verify an artifact exists, not that it is good; `retry_exponential_backoff` verifies a retry/backoff mechanism exists, not that the policy is right.
- **Deterministic only** — no agent judgment in the findings.
- **Alert rules** usually live in a central monitoring repo; run the alert checks against that repo too (verified against `prism/alerts/prod`).
- **Not yet covered** (planned for an agent-assisted later scope): circuit-breaker usage, timeout/retry value sanity, config-validation semantics, feature-flag code detection, doc quality, SLO/golden-signal quality.

---

## For the SRE team — how to control standards

### Pattern definitions (legacy framework)

```bash
# 1. Edit patterns
vim mappings/sre-patterns.yaml        # pattern definitions (20 patterns, 4 categories)
vim mappings/enabled-patterns.yaml    # enable/disable per category

# 2. Regenerate scripts and skills
make generate      # generated/check-*.sh + skills/*.md
make enhanced      # enhanced scripts (90% accuracy target)

# 3. Validate and test
make validate
make test

# 4. Commit and push — services pick it up via @main on their next PR
```

### Report engine (PoC)

The checks in `poc/sre_report.py` are standalone Python functions — add a check by writing a `check_<name>(root)` function (returns `finding(...)` with id, status, severity, standard, question, message, evidence) and registering it in `CHECKS`. Diff-scoped checks receive the diff context and run only with `--base`.

```bash
# Re-run the central report across repos and rebuild the dashboard
python3 poc/sre_report.py \
  --repo ~/github/dspm-be --repo ~/github/aicc --repo ~/github/dlp-validator \
  --repo ~/github/spm-events --repo ~/github/dspm-operator --repo ~/github/payment-service
python3 poc/build_dashboard.py
```

Outputs: `poc/reports/*.json`, `poc/reports/summary.json`, `poc/reports/dashboard.html`.

### Repository layout

```
sre-standards/
├── poc/                          ← Commit-time gap report (current)
│   ├── sre_report.py             ← 29 repo + 3 diff checks, JSON output
│   ├── build_dashboard.py        ← Central dashboard aggregator
│   └── reports/                  ← Per-repo JSON, summary.json, dashboard.html
├── mappings/
│   ├── sre-patterns.yaml         ← Pattern definitions (legacy framework)
│   └── enabled-patterns.yaml     ← Per-category enable/disable
├── generators/                   ← generate-all-patterns.py, generate-patterns.py, generate-enhanced-scripts.py
├── generated/                    ← Auto-generated bash scripts (don't edit)
├── skills/                       ← Auto-generated Claude skills (don't edit)
├── templates/
│   └── service-sre-checks.yml    ← Copy into a service repo
├── .github/workflows/
│   ├── sre-standard-checks.yml   ← Reusable workflow (services reference @main)
│   ├── sre-checks-reusable.yml
│   └── npi-checks-manual.yml
├── docs/patterns/                ← Pattern detection documentation
├── PATTERNS-README.md            ← Pattern framework deep-dive
├── Makefile                      ← generate / enhanced / validate / test
└── VERSION
```

---

## Support

- **Questions**: #sre-standards Slack channel
- **Issues**: [GitHub Issues](https://github.com/ns-fazhar/sre-standards/issues)
