#!/usr/bin/env python3
"""SRE Standards - non-blocking gap report (PoC).

Runs deterministic, high-confidence checks against a service repo and emits:
  - a human-readable report (stdout)
  - a machine-readable JSON result (for central aggregation by product)

No agent, no network, no enforcement. Findings are advisory.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

try:
    import yaml
except ImportError:
    yaml = None

SEV_BLOCKING = "blocking"
SEV_WARNING = "warning"

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

# .sre-standards/ is the central repo checkout the reusable workflow places inside
# the service workspace — it is never part of the service being scanned.
def walk(root, exts=None, skip_dirs=(".git", "node_modules", "vendor", "dist", ".sre-standards")):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for f in filenames:
            if exts is None or any(f.endswith(e) for e in exts):
                yield os.path.join(dirpath, f)


def rel(root, path):
    return os.path.relpath(path, root)


def read(path, limit=200000):
    try:
        with open(path, "r", errors="ignore") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def grep_files(root, pattern, exts=None):
    rx = re.compile(pattern, re.IGNORECASE)
    hits = []
    for p in walk(root, exts):
        text = read(p)
        if rx.search(text):
            hits.append(p)
    return hits


def load_yaml(path):
    if yaml is None:
        return None
    try:
        with open(path, "r", errors="ignore") as fh:
            return list(yaml.safe_load_all(fh))
    except Exception:
        return None


def finding(check_id, status, severity, standard, question, message, evidence=None):
    return {
        "id": check_id,
        "status": status,  # pass | fail | na
        "severity": severity,
        "standard": standard,
        "question": question,
        "message": message,
        "evidence": evidence or [],
    }


# ---------------------------------------------------------------------------
# repo discovery
# ---------------------------------------------------------------------------

def helm_charts(root):
    charts = []
    for p in walk(root, ("Chart.yaml",)):
        charts.append(os.path.dirname(p))
    return charts


def is_deployment_doc(path):
    """True only for a real apps/ Deployment manifest (not HPA scaleTargetRef etc)."""
    docs = load_yaml(path)
    if docs:
        for doc in docs:
            if isinstance(doc, dict) and doc.get("kind") == "Deployment" and str(doc.get("apiVersion", "")).startswith("apps/"):
                return True
        return False
    text = read(path)
    return bool(re.search(r"^apiVersion:\s*apps/", text, re.M) and re.search(r"^kind:\s*Deployment\s*$", text, re.M))


def deployment_templates(chart):
    out = []
    tdir = os.path.join(chart, "templates")
    if not os.path.isdir(tdir):
        return out
    for p in walk(tdir, (".yaml", ".yml")):
        if is_deployment_doc(p):
            out.append(p)
    return out


def chart_values_text(chart):
    parts = []
    for p in walk(chart, (".yaml", ".yml")):
        if os.path.basename(p).endswith("values.yaml") or os.path.basename(p).endswith("values.yml"):
            parts.append(read(p))
    return "\n".join(parts)


def chart_has_kind(chart, kind):
    tdir = os.path.join(chart, "templates")
    if not os.path.isdir(tdir):
        return []
    return [p for p in walk(tdir, (".yaml", ".yml")) if re.search(r"kind:\s*" + kind + r"\b", read(p))]


def dockerfiles(root):
    return [p for p in walk(root) if os.path.basename(p).lower().startswith("dockerfile")]


def alert_rule_files(root):
    out = []
    for p in walk(root, (".yaml", ".yml")):
        text = read(p)
        if re.search(r"^\s*groups:\s*$", text, re.M) and re.search(r"^\s*-?\s*alert:\s*\S+", text, re.M):
            out.append(p)
    return out


def doc_files(root):
    return [p for p in walk(root, (".md", ".mdx", ".rst", ".adoc", ".txt", ".drawio", ".png", ".svg", ".mmd"))]


# ---------------------------------------------------------------------------
# checks (each returns a finding)
# ---------------------------------------------------------------------------

def check_dockerfile_present(root):
    dfs = dockerfiles(root)
    if dfs:
        return finding("dockerfile_present", "pass", SEV_WARNING, "Operability", "PRC Q11.1",
                       "Dockerfile present", [rel(root, dfs[0])])
    return finding("dockerfile_present", "fail", SEV_WARNING, "Operability", "PRC Q11.1",
                   "No Dockerfile found in repo")


def check_dockerfile_base_pinned(root):
    bad = []
    for p in dockerfiles(root):
        for i, line in enumerate(read(p).splitlines(), 1):
            m = re.match(r"\s*FROM\s+(\S+)", line, re.I)
            if not m:
                continue
            image = m.group(1)
            if image.startswith("$") or "${" in image or image.lower() == "scratch":
                continue
            if image.endswith(":latest") or (":" not in image and "@" not in image):
                bad.append(f"{rel(root, p)}:{i}: {image}")
    if bad:
        return finding("dockerfile_base_pinned", "fail", SEV_WARNING, "Operability", "PRC Q11.1",
                       "Dockerfile base image not pinned to a version/digest", bad)
    return finding("dockerfile_base_pinned", "pass", SEV_WARNING, "Operability", "PRC Q11.1",
                   "All Dockerfile base images pinned")


def check_dockerignore(root):
    if not dockerfiles(root):
        return finding("dockerignore_present", "na", SEV_WARNING, "Operability", "PRC Q11.1", "No Dockerfile")
    if os.path.exists(os.path.join(root, ".dockerignore")):
        return finding("dockerignore_present", "pass", SEV_WARNING, "Operability", "PRC Q11.1", ".dockerignore present")
    return finding("dockerignore_present", "fail", SEV_WARNING, "Operability", "PRC Q11.1",
                   "Dockerfile present but .dockerignore missing")


def check_image_not_latest(root):
    bad = []
    for p in walk(root, (".yaml", ".yml")):
        rp = rel(root, p)
        # only real deployment manifests, not CI workflows / dev compose / tests
        if not re.search(r"deployment|helm|chart|k8s|manifest", rp, re.I):
            continue
        if re.search(r"(^|/)(ft|dev|test|tests|examples|docs|ci|\.github)(/|_)", rp, re.I):
            continue
        for i, line in enumerate(read(p).splitlines(), 1):
            m = re.search(r"image:\s*[\"']?(\S+:latest)([\"']?)\s*$", line)
            if m and "@sha256" not in line:
                bad.append(f"{rp}:{i}")
    if bad:
        return finding("image_not_latest", "fail", SEV_WARNING, "Operability", "PRC Q11.1",
                       "Container image uses :latest without a digest", bad[:10])
    return finding("image_not_latest", "pass", SEV_WARNING, "Operability", "PRC Q11.1",
                   "No :latest images without digest")


def check_helm_probes(root):
    charts = helm_charts(root)
    if not charts:
        return finding("helm_probes_present", "na", SEV_BLOCKING, "Resilience", "PRC Q3.1 / PRR health check",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            text = read(t)
            if "livenessProbe" not in text or "readinessProbe" not in text:
                bad.append(rel(root, t))
    if bad:
        return finding("helm_probes_present", "fail", SEV_BLOCKING, "Resilience", "PRC Q3.1 / PRR health check",
                       "Deployment template missing liveness/readiness probes", bad)
    return finding("helm_probes_present", "pass", SEV_BLOCKING, "Resilience", "PRC Q3.1 / PRR health check",
                   "All Deployment templates define liveness and readiness probes")


def check_helm_resources(root):
    charts = helm_charts(root)
    if not charts:
        return finding("helm_resources_present", "na", SEV_BLOCKING, "Resilience", "PRC Q6.1", "No Helm chart found")
    bad = []
    for c in charts:
        values_text = chart_values_text(c)
        for t in deployment_templates(c):
            text = read(t)
            combined = text + "\n" + values_text
            if "resources:" not in combined or "requests:" not in combined or "limits:" not in combined:
                bad.append(rel(root, t))
    if bad:
        return finding("helm_resources_present", "fail", SEV_BLOCKING, "Resilience", "PRC Q6.1",
                       "Deployment template missing resource requests/limits", bad)
    return finding("helm_resources_present", "pass", SEV_BLOCKING, "Resilience", "PRC Q6.1",
                   "All Deployment templates define resource requests and limits")


def check_helm_pdb(root):
    charts = helm_charts(root)
    if not charts:
        return finding("helm_pdb_present", "na", SEV_WARNING, "Resilience", "PRR acceptable loss", "No Helm chart found")
    bad = []
    for c in charts:
        if deployment_templates(c) and not chart_has_kind(c, "PodDisruptionBudget"):
            bad.append(rel(root, c))
    if bad:
        return finding("helm_pdb_present", "fail", SEV_WARNING, "Resilience", "PRR acceptable loss",
                       "Chart has Deployment but no PodDisruptionBudget template", bad)
    return finding("helm_pdb_present", "pass", SEV_WARNING, "Resilience", "PRR acceptable loss",
                   "PodDisruptionBudget template present")


def check_helm_hpa(root):
    charts = helm_charts(root)
    if not charts:
        return finding("helm_hpa_present", "na", SEV_WARNING, "Resilience", "PRC Q7.1", "No Helm chart found")
    bad = [rel(root, c) for c in charts if deployment_templates(c) and not chart_has_kind(c, "HorizontalPodAutoscaler")]
    if bad:
        return finding("helm_hpa_present", "fail", SEV_WARNING, "Resilience", "PRC Q7.1",
                       "Chart has Deployment but no HorizontalPodAutoscaler template", bad)
    return finding("helm_hpa_present", "pass", SEV_WARNING, "Resilience", "PRC Q7.1",
                   "HorizontalPodAutoscaler template present")


def check_deployment_strategy(root):
    charts = helm_charts(root)
    if not charts:
        return finding("deployment_strategy_configured", "na", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            text = read(t)
            if not re.search(r"maxSurge|maxUnavailable|strategy:", text):
                bad.append(rel(root, t))
    if bad:
        return finding("deployment_strategy_configured", "fail", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                       "No explicit rollout strategy (K8s default RollingUpdate applies)", bad)
    return finding("deployment_strategy_configured", "pass", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                   "Rollout strategy declared")


# ---------------------------------------------------------------------------
# code-level resilience checks (ported from mappings/sre-patterns.yaml)
# ---------------------------------------------------------------------------

# paths where findings are noise, not product code
NOISE_PATH_RX = re.compile(
    r"(^|/)(tests?|examples?|docs?|mocks?|fixtures?|node_modules|vendor|\.github|\.sre-standards)(/|_|$)"
    r"|(_test\.go|test_[^/]*\.py|_test\.py)$|sre_report\.py$",
    re.I)


def source_files(root, exts):
    for p in walk(root, exts):
        if NOISE_PATH_RX.search(rel(root, p)):
            continue
        yield p


def _window(lines, i, n=5):
    return "\n".join(lines[i:i + n])


def check_http_timeouts(root):
    bad = []
    for p in source_files(root, (".py", ".go", ".js", ".ts", ".jsx", ".tsx", ".java")):
        lines = read(p).splitlines()
        joined = "\n".join(lines)
        rp = rel(root, p)
        if p.endswith(".py"):
            for i, line in enumerate(lines):
                if re.search(r"requests\.(get|post|put|delete|patch|head)\s*\(", line):
                    if not re.search(r"timeout\s*=", _window(lines, i)):
                        bad.append(f"{rp}:{i + 1}")
            if "boto3.client" in joined and not re.search(r"connect_timeout|read_timeout", joined):
                bad.append(f"{rp}: boto3.client without timeout config")
        elif p.endswith(".go"):
            for i, line in enumerate(lines):
                if re.search(r"&?http\.Client\s*\{", line):
                    if not re.search(r"Timeout\s*:", _window(lines, i, 8)):
                        bad.append(f"{rp}:{i + 1}")
            if re.search(r"(awsconfig|config)\.LoadDefaultConfig", joined) and "WithHTTPClient" not in joined:
                bad.append(f"{rp}: AWS SDK config without HTTP client timeout")
        elif p.endswith((".js", ".ts", ".jsx", ".tsx")):
            for i, line in enumerate(lines):
                if re.search(r"axios\.(get|post|put|delete|patch)\s*\(", line):
                    if not re.search(r"timeout\s*:", _window(lines, i)):
                        bad.append(f"{rp}:{i + 1}")
                if re.search(r"(^|[^.\w])fetch\s*\(", line):
                    if not re.search(r"signal\s*[:=]|timeout", _window(lines, i)):
                        bad.append(f"{rp}:{i + 1}")
            if "new AWS." in joined and "httpOptions" not in joined:
                bad.append(f"{rp}: AWS SDK client without httpOptions timeout")
        elif p.endswith(".java"):
            if "new RestTemplate()" in joined and not re.search(
                    r"setConnectTimeout|setReadTimeout|RequestFactory", joined):
                bad.append(f"{rp}: new RestTemplate() without timeout config")
            if "HttpClient.newHttpClient()" in joined and "connectTimeout" not in joined:
                bad.append(f"{rp}: HttpClient.newHttpClient() without timeout")
            if re.search(r"AmazonS3ClientBuilder|AmazonDynamoDBClientBuilder", joined) \
                    and "withClientConfiguration" not in joined:
                bad.append(f"{rp}: AWS client builder without client configuration")
    if bad:
        return finding("http_timeouts", "fail", SEV_BLOCKING, "Resilience", "PRR Failure Scenarios / cascading failures",
                       "HTTP/AWS client calls without timeout (can hang indefinitely)", bad[:12])
    has_code = any(source_files(root, (".py", ".go", ".js", ".ts", ".jsx", ".tsx", ".java")))
    if not has_code:
        return finding("http_timeouts", "na", SEV_BLOCKING, "Resilience", "PRR Failure Scenarios / cascading failures",
                       "No supported source files")
    return finding("http_timeouts", "pass", SEV_BLOCKING, "Resilience", "PRR Failure Scenarios / cascading failures",
                   "HTTP/AWS client calls have timeouts configured")


RETRY_RX = re.compile(
    r"tenacity|@retry|@Retryable|RetryPolicy|RetryTemplate|Resilience4j|backoff|Backoff|MaxRetries|"
    r"NackRedeliveryDelay|retryingOn|cenkalti|aws_retry|retries\s*=", re.I)
EXTERNAL_CALL_RX = re.compile(
    r"requests\.(get|post|put|delete|patch)\s*\(|boto3\.client|http\.Client|grpc\.Dial|axios\.|"
    r"(^|[^.\w])fetch\s*\(|RestTemplate|AmazonS3ClientBuilder|AmazonDynamoDBClientBuilder|sql\.Open|redis\.NewClient")


def check_retry_backoff(root):
    calls = []
    retries = []
    for p in source_files(root, (".py", ".go", ".js", ".ts", ".java")):
        text = read(p)
        if EXTERNAL_CALL_RX.search(text):
            calls.append(p)
        if RETRY_RX.search(text):
            retries.append(p)
    if not calls:
        return finding("retry_exponential_backoff", "na", SEV_WARNING, "Resilience", "PRR Failure Scenarios",
                       "No external-service calls detected")
    if retries:
        return finding("retry_exponential_backoff", "pass", SEV_WARNING, "Resilience", "PRR Failure Scenarios",
                       "Retry/backoff handling found (presence of a library ≠ correct policy)",
                       [rel(root, retries[0])])
    return finding("retry_exponential_backoff", "fail", SEV_WARNING, "Resilience", "PRR Failure Scenarios",
                   "External-service calls present but no retry/backoff handling found in repo",
                   [rel(root, c) for c in calls[:6]])


def check_resource_leak(root):
    bad = []
    for p in source_files(root, (".py", ".go", ".java")):
        lines = read(p).splitlines()
        joined = "\n".join(lines)
        rp = rel(root, p)
        if p.endswith(".py"):
            for i, line in enumerate(lines):
                if re.search(r"(^|[^.\w])open\s*\(", line) and "with" not in line.split("open")[0]:
                    bad.append(f"{rp}:{i + 1}")
        elif p.endswith(".go"):
            if re.search(r"http\.(Get|Post|Head|Do)\s*\(|client\.(Get|Post|Do)\s*\(", joined) \
                    and not re.search(r"defer\s+.*Body\.Close\(\)", joined):
                bad.append(f"{rp}: HTTP response body not closed with defer")
        elif p.endswith(".java"):
            if re.search(r"new FileInputStream|new BufferedReader|new Connection", joined) \
                    and "try (" not in joined and ".close()" not in joined:
                bad.append(f"{rp}: resource not in try-with-resources")
    if bad:
        return finding("resource_leak", "fail", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                       "Resources opened without guaranteed close (context manager / defer / try-with-resources)", bad[:12])
    has_code = any(source_files(root, (".py", ".go", ".java")))
    if not has_code:
        return finding("resource_leak", "na", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                       "No supported source files")
    return finding("resource_leak", "pass", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                   "Resource handling patterns look safe")


# ---------------------------------------------------------------------------
# additional Helm/K8s checks
# ---------------------------------------------------------------------------

def check_termination_grace(root):
    charts = helm_charts(root)
    if not charts:
        return finding("termination_grace_period", "na", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            if "terminationGracePeriodSeconds" not in combined and "preStop" not in combined:
                bad.append(rel(root, t))
    if bad:
        return finding("termination_grace_period", "fail", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                       "No terminationGracePeriodSeconds or preStop drain hook (K8s default 30s applies)", bad)
    return finding("termination_grace_period", "pass", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                   "Graceful termination configured (grace period and/or preStop hook)")


def check_replicas_min_two(root):
    charts = helm_charts(root)
    if not charts:
        return finding("replicas_min_two", "na", SEV_WARNING, "Resilience", "PRR acceptable loss / redundancy",
                       "No Helm chart found")
    bad = []
    unresolvable = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            counts = [int(m.group(1)) for m in re.finditer(r"\breplicas:\s*(\d+)", combined)]
            counts += [int(m.group(1)) for m in re.finditer(r"\bminReplicas:\s*(\d+)", combined)]
            if counts:
                if max(counts) < 2:
                    bad.append(f"{rel(root, t)} (replicas/minReplicas found: {sorted(set(counts))})")
            elif "{{" in combined and "replicas" in combined:
                unresolvable.append(rel(root, t))
            else:
                bad.append(rel(root, t))  # no replicas declared -> K8s default 1
    if bad:
        return finding("replicas_min_two", "fail", SEV_WARNING, "Resilience", "PRR acceptable loss / redundancy",
                       "Single replica possible (replicas/minReplicas: 1, or default) — every rollout/pod restart can be an outage", bad)
    if unresolvable:
        return finding("replicas_min_two", "na", SEV_WARNING, "Resilience", "PRR acceptable loss / redundancy",
                       "Replica count is templated and not statically resolvable", unresolvable)
    return finding("replicas_min_two", "pass", SEV_WARNING, "Resilience", "PRR acceptable loss / redundancy",
                   "At least 2 replicas (or HPA minReplicas >= 2)")


def check_strategy_max_unavailable(root):
    charts = helm_charts(root)
    if not charts:
        return finding("strategy_max_unavailable_zero", "na", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                       "No Helm chart found")
    bad = []
    undeclared = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            m = re.search(r"maxUnavailable:\s*(\d+)", combined)
            if m:
                if int(m.group(1)) != 0:
                    bad.append(f"{rel(root, t)} (maxUnavailable: {m.group(1)})")
            else:
                undeclared.append(rel(root, t))
    if bad:
        return finding("strategy_max_unavailable_zero", "fail", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                       "maxUnavailable > 0 — running pods are killed during rollout", bad)
    if undeclared:
        return finding("strategy_max_unavailable_zero", "na", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                       "maxUnavailable not declared (K8s default 25% of pods)", undeclared)
    return finding("strategy_max_unavailable_zero", "pass", SEV_WARNING, "Operability", "PRR Deployment Sequence",
                   "maxUnavailable: 0 — zero-downtime rollout")


def check_topology_spread(root):
    charts = helm_charts(root)
    if not charts:
        return finding("topology_spread_configured", "na", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            if "topologySpreadConstraints" not in combined:
                bad.append(rel(root, t))
    if bad:
        return finding("topology_spread_configured", "fail", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No topologySpreadConstraints — replicas can land on one node/zone", bad)
    return finding("topology_spread_configured", "pass", SEV_WARNING, "Resilience", "NPI Operational concerns",
                   "topologySpreadConstraints present")


def check_pod_anti_affinity(root):
    charts = helm_charts(root)
    if not charts:
        return finding("pod_anti_affinity_configured", "na", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            if "podAntiAffinity" not in combined:
                bad.append(rel(root, t))
    if bad:
        return finding("pod_anti_affinity_configured", "fail", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No podAntiAffinity — no co-location protection (topologySpreadConstraints may cover this)", bad)
    return finding("pod_anti_affinity_configured", "pass", SEV_WARNING, "Resilience", "NPI Operational concerns",
                   "podAntiAffinity present")


def check_priority_class(root):
    charts = helm_charts(root)
    if not charts:
        return finding("priority_class_configured", "na", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No Helm chart found")
    bad = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            if "priorityClassName" not in combined:
                bad.append(rel(root, t))
    if bad:
        return finding("priority_class_configured", "fail", SEV_WARNING, "Resilience", "NPI Operational concerns",
                       "No priorityClassName — pods compete with everything else under resource pressure", bad)
    return finding("priority_class_configured", "pass", SEV_WARNING, "Resilience", "NPI Operational concerns",
                   "priorityClassName present")


def check_startup_probe(root):
    charts = helm_charts(root)
    if not charts:
        return finding("startup_probe", "na", SEV_WARNING, "Resilience", "PRC Q3.1", "No Helm chart found")
    bad = []
    checked = []
    for c in charts:
        for t in deployment_templates(c):
            combined = read(t) + "\n" + chart_values_text(c)
            if "livenessProbe" in combined and "startupProbe" not in combined:
                checked.append(t)
                delays = [int(m.group(1)) for m in re.finditer(r"initialDelaySeconds:\s*(\d+)", combined)]
                if delays and max(delays) >= 30:
                    bad.append(f"{rel(root, t)} (initialDelaySeconds: {max(delays)})")
    if bad:
        return finding("startup_probe", "fail", SEV_WARNING, "Resilience", "PRC Q3.1",
                       "Slow-start liveness (initialDelaySeconds >= 30s) without a startupProbe", bad)
    if not checked:
        return finding("startup_probe", "na", SEV_WARNING, "Resilience", "PRC Q3.1",
                       "No livenessProbe without startupProbe")
    return finding("startup_probe", "pass", SEV_WARNING, "Resilience", "PRC Q3.1",
                   "No slow-start liveness without startupProbe")


def check_servicemonitor(root):
    charts = helm_charts(root)
    if not charts:
        return finding("servicemonitor_present", "na", SEV_WARNING, "Observability", "PRC Q4.2", "No Helm chart found")
    bad = [rel(root, c) for c in charts if deployment_templates(c) and not chart_has_kind(c, "ServiceMonitor")]
    if bad:
        return finding("servicemonitor_present", "fail", SEV_WARNING, "Observability", "PRC Q4.2",
                       "Chart has Deployment but no ServiceMonitor template", bad)
    return finding("servicemonitor_present", "pass", SEV_WARNING, "Observability", "PRC Q4.2",
                   "ServiceMonitor template present")


def check_alert_rules(root):
    files = alert_rule_files(root)
    if files:
        return finding("alert_rules_present", "pass", SEV_WARNING, "Observability", "PRC Q4.1",
                       "Prometheus alert rules found", [rel(root, f) for f in files[:5]])
    return finding("alert_rules_present", "fail", SEV_WARNING, "Observability", "PRC Q4.1",
                   "No Prometheus alert rule file in this repo (may live in a central monitoring repo)")


REQUIRED_ALERT_ANNOTATIONS = ("team", "priority", "runbook", "dashboard")


def _find_groups(node):
    """Yield every 'groups' list found anywhere in a parsed YAML tree
    (Prometheus rules may sit at top level or nested, e.g. detection.rules.groups)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "groups" and isinstance(v, list):
                yield v
            else:
                yield from _find_groups(v)
    elif isinstance(node, list):
        for item in node:
            yield from _find_groups(item)


def iter_alert_rules(root):
    """Yield (path, alert_name, rule_dict) for every alert rule in the repo."""
    for p in alert_rule_files(root):
        docs = load_yaml(p)
        if not docs:
            continue
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            for groups in _find_groups(doc):
                for group in groups:
                    if not isinstance(group, dict):
                        continue
                    for rule in group.get("rules", []) or []:
                        if isinstance(rule, dict) and rule.get("alert"):
                            yield p, str(rule["alert"]), rule


def check_alert_metadata(root):
    files = alert_rule_files(root)
    if not files:
        return finding("alert_metadata_complete", "na", SEV_WARNING, "Observability", "PRC Q4.1",
                       "No alert rule files")
    bad = []
    for p, name, rule in iter_alert_rules(root):
        ann = rule.get("annotations", {}) or {}
        labels = rule.get("labels", {}) or {}
        missing = [a for a in REQUIRED_ALERT_ANNOTATIONS if a not in ann and a not in labels]
        if missing:
            bad.append(f"{rel(root, p)}: {name} missing {','.join(missing)}")
    if bad:
        return finding("alert_metadata_complete", "fail", SEV_WARNING, "Observability", "PRC Q4.1",
                       "Alerts missing required metadata (team/priority/runbook/dashboard)", bad[:15])
    return finding("alert_metadata_complete", "pass", SEV_WARNING, "Observability", "PRC Q4.1",
                   "All alerts have team/priority/runbook/dashboard")


def check_runbook_linked_to_alerts(root):
    files = alert_rule_files(root)
    if not files:
        return finding("runbook_linked_to_alerts", "na", SEV_WARNING, "Observability", "NPI impl #4",
                       "No alert rule files")
    bad = []
    for p, name, rule in iter_alert_rules(root):
        ann = rule.get("annotations", {}) or {}
        labels = rule.get("labels", {}) or {}
        keys = [str(k).lower() for k in list(ann) + list(labels)]
        if not any("runbook" in k for k in keys):
            bad.append(f"{rel(root, p)}: {name}")
    if bad:
        return finding("runbook_linked_to_alerts", "fail", SEV_WARNING, "Observability", "NPI impl #4",
                       "Alerts without a runbook link (runbook / runbook_url key)", bad[:15])
    return finding("runbook_linked_to_alerts", "pass", SEV_WARNING, "Observability", "NPI impl #4",
                   "Alerts link to runbooks")


def check_health_readiness(root):
    hits = grep_files(root, r"/health|/healthz|/ready|/readiness|/livez",
                      (".py", ".go", ".js", ".ts", ".java", ".scala", ".yaml", ".yml"))
    if hits:
        return finding("health_readiness", "pass", SEV_BLOCKING, "Reliability", "PRR Failure Scenarios",
                       "Health/readiness endpoint or probe path found", [rel(root, hits[0])])
    return finding("health_readiness", "fail", SEV_BLOCKING, "Reliability", "PRR Failure Scenarios",
                   "No health/readiness endpoint found")


def check_graceful_shutdown(root):
    hits = grep_files(root,
                      r"signal\.Notify|SIGTERM|ShutdownHook|addShutdownHook|gracefulShutdown|server\.shutdown|"
                      r"register_shutdown|atexit|process\.on\(['\"]SIGTERM|terminationGracePeriodSeconds",
                      (".py", ".go", ".js", ".ts", ".java", ".scala", ".yaml", ".yml"))
    if hits:
        return finding("graceful_shutdown", "pass", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                       "Graceful shutdown handling found", [rel(root, hits[0])])
    return finding("graceful_shutdown", "fail", SEV_WARNING, "Reliability", "PRR Failure Scenarios",
                   "No graceful shutdown / SIGTERM handling found")


def check_metrics_endpoint(root):
    hits = grep_files(root, r"/metrics|prometheus|ServiceMonitor|metrics_path",
                      (".py", ".go", ".js", ".ts", ".java", ".scala", ".yaml", ".yml"))
    if hits:
        return finding("metrics_endpoint", "pass", SEV_BLOCKING, "Observability", "PRC Q4.2",
                       "Metrics endpoint / scrape config found", [rel(root, hits[0])])
    return finding("metrics_endpoint", "fail", SEV_BLOCKING, "Observability", "PRC Q4.2",
                   "No metrics endpoint or scrape config found")


def _doc_check(root, check_id, patterns, standard, question, label):
    rx = re.compile("|".join(patterns), re.I)
    hits = []
    for p in doc_files(root):
        base = os.path.basename(p)
        if rx.search(base) or rx.search(read(p, 4000)):
            hits.append(p)
            if len(hits) >= 3:
                break
    if hits:
        return finding(check_id, "pass", SEV_WARNING, standard, question, f"{label} found",
                       [rel(root, h) for h in hits])
    return finding(check_id, "fail", SEV_WARNING, standard, question, f"{label} not found in repo docs")


def check_architecture_docs(root):
    return _doc_check(root, "architecture_docs_present",
                      [r"architecture", r"design[-_ ]?doc", r"\.drawio$", r"\.mmd$", r"```mermaid"],
                      "Operability", "NPI doc #2 / PRR Architecture Review", "Architecture diagram/doc")


def check_rollback_plan(root):
    return _doc_check(root, "rollback_plan_doc_present",
                      [r"rollback", r"roll[-_ ]?back", r"deployment[-_ ]?plan"],
                      "Operability", "NPI doc #7 / PRR Deployment Sequence", "Deployment/rollback plan doc")


def check_runbook_link(root):
    return _doc_check(root, "runbook_link_present",
                      [r"runbook", r"on[-_ ]?call", r"oncall", r"playbook"],
                      "Operability", "NPI doc #8 / PRC Q9.2", "Runbook / on-call reference")


CHECKS = [
    # reliability
    check_health_readiness,
    check_graceful_shutdown,
    check_termination_grace,
    check_resource_leak,
    # resilience
    check_helm_probes,
    check_helm_resources,
    check_helm_pdb,
    check_helm_hpa,
    check_replicas_min_two,
    check_startup_probe,
    check_topology_spread,
    check_pod_anti_affinity,
    check_priority_class,
    check_http_timeouts,
    check_retry_backoff,
    # operability
    check_dockerfile_present,
    check_dockerfile_base_pinned,
    check_dockerignore,
    check_image_not_latest,
    check_deployment_strategy,
    check_strategy_max_unavailable,
    check_architecture_docs,
    check_rollback_plan,
    check_runbook_link,
    # observability
    check_metrics_endpoint,
    check_alert_rules,
    check_alert_metadata,
    check_runbook_linked_to_alerts,
    check_servicemonitor,
]


# ---------------------------------------------------------------------------
# diff mode (--base <ref>): checks that only make sense on the change
# ---------------------------------------------------------------------------

def git_output(root, *args):
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
        if r.returncode != 0:
            return None
        return r.stdout
    except Exception:
        return None


def diff_context(root, base):
    """Changed files and added/removed lines between base and the working tree."""
    if git_output(root, "rev-parse", "--verify", base) is None:
        return None
    files_out = git_output(root, "diff", "--name-only", "--diff-filter=ACMR", base) or ""
    files = [l for l in files_out.splitlines() if l]
    untracked = git_output(root, "ls-files", "--others", "--exclude-standard") or ""
    files += [l for l in untracked.splitlines()
              if l and l != ".sre-standards" and not l.startswith(".sre-standards/")]
    added, removed = [], []
    current = None
    raw = git_output(root, "diff", "-U0", base) or ""
    for line in raw.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            added.append((current, line[1:]))
        elif line.startswith("-") and not line.startswith("---"):
            removed.append((current, line[1:]))
    return {"files": sorted(set(files)), "added": added, "removed": removed}


MODEL_PATH_RX = re.compile(r"(^|/)(models\.py|models|entities|entity|model|evolutions)/", re.I)
MIGRATION_PATH_RX = re.compile(r"(^|/)(migrations|alembic/versions|db/migration|migrate|evolutions)/", re.I)


def check_db_migrations_diff(ctx):
    model_files = [f for f in ctx["files"]
                   if MODEL_PATH_RX.search(f) and not f.endswith((".md", ".json", ".sql"))]
    if not model_files:
        return finding("database_migrations", "na", SEV_WARNING, "Reliability", "NPI data consistency",
                       "No database model files in this change")
    migration_files = [f for f in ctx["files"] if MIGRATION_PATH_RX.search(f)]
    if migration_files:
        return finding("database_migrations", "pass", SEV_WARNING, "Reliability", "NPI data consistency",
                       "Model change shipped with migration(s)", migration_files[:5])
    return finding("database_migrations", "fail", SEV_WARNING, "Reliability", "NPI data consistency",
                   "Database model changed without a migration file", model_files[:5])


TEST_BASENAMES_RX = re.compile(r"(_test\.go|test_[^/]*\.py|_test\.py|Tests?\.java|Spec\.scala)$", re.I)
ROUTE_RX = re.compile(
    r"@(app\.route|router\.(get|post|put|delete|patch)|GetMapping|PostMapping|PutMapping|DeleteMapping|RequestMapping)"
    r"|http\.HandleFunc\(|r\.(GET|POST|PUT|DELETE)\(\"")


def _test_exists_for(root, name, ext):
    stem = name.rsplit(".", 1)[0]
    wanted = {"py": (f"test_{stem}.py", f"{stem}_test.py"),
              "go": (f"{stem}_test.go",),
              "java": (f"{stem}Test.java",),
              "scala": (f"{stem}Spec.scala", f"{stem}Test.scala")}.get(ext, ())
    for p in walk(root, ("." + ext,)):
        if os.path.basename(p) in wanted:
            return p
    return None


def check_test_coverage_diff(root, ctx):
    missing = []
    seen_any = False
    for f in ctx["files"]:
        if TEST_BASENAMES_RX.search(f) or f.endswith(("__init__.py", ".sql", ".md", ".json", ".yaml", ".yml")):
            continue
        ext = f.rsplit(".", 1)[-1] if "." in f else ""
        if ext not in ("py", "go", "java", "scala"):
            continue
        seen_any = True
        if not _test_exists_for(root, os.path.basename(f), ext):
            missing.append(f)
    if not seen_any:
        return finding("test_coverage", "na", SEV_WARNING, "Operability", "NPI impl #5",
                       "No new source files in this change")
    if missing:
        return finding("test_coverage", "fail", SEV_WARNING, "Operability", "NPI impl #5",
                       "Changed/new source files without a corresponding test file", missing[:8])
    return finding("test_coverage", "pass", SEV_WARNING, "Operability", "NPI impl #5",
                   "All changed source files have test files")


def check_api_breaking_diff(ctx):
    bad = []
    for f, line in ctx["added"]:
        if f and (f.endswith(".sql") or MIGRATION_PATH_RX.search(f)):
            if re.search(r"DROP\s+TABLE|DROP\s+COLUMN|RENAME\s+COLUMN", line, re.I):
                bad.append(f"{f}: {line.strip()[:80]}")
    for f, line in ctx["removed"]:
        if f and f.endswith((".py", ".java", ".go")) and ROUTE_RX.search(line):
            bad.append(f"{f}: removed route: {line.strip()[:80]}")
    if bad:
        return finding("api_breaking_changes", "fail", SEV_WARNING, "Operability", "NPI backwards compatibility",
                       "Potentially breaking change (schema DROP/RENAME or removed endpoint)", bad[:8])
    has_src = any(f and f.endswith((".sql", ".py", ".java", ".go")) for f, _ in ctx["added"] + ctx["removed"])
    if not has_src:
        return finding("api_breaking_changes", "na", SEV_WARNING, "Operability", "NPI backwards compatibility",
                       "No code/schema changes in this change")
    return finding("api_breaking_changes", "pass", SEV_WARNING, "Operability", "NPI backwards compatibility",
                   "No breaking-change pattern in this diff")


def git_info(root):
    def run(*args):
        try:
            return subprocess.check_output(["git", "-C", root] + list(args), stderr=subprocess.DEVNULL).decode().strip()
        except Exception:
            return ""
    branch = run("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD" and os.environ.get("GITHUB_HEAD_REF"):
        branch = os.environ["GITHUB_HEAD_REF"]  # PR merge checkout is detached
    return {"commit": run("rev-parse", "--short", "HEAD"), "branch": branch}


def run_repo(root, base=None):
    root = os.path.abspath(root)
    findings = [c(root) for c in CHECKS]
    mode = "repo"
    changed = []
    if base:
        ctx = diff_context(root, base)
        if ctx is None:
            findings.append(finding("diff_mode", "na", SEV_WARNING, "Operability", "commit-time checks",
                                    f"--base {base} could not be resolved; diff checks skipped"))
        else:
            mode = "diff"
            changed = ctx["files"]
            findings.append(check_db_migrations_diff(ctx))
            findings.append(check_test_coverage_diff(root, ctx))
            findings.append(check_api_breaking_diff(ctx))
    applicable = [f for f in findings if f["status"] != "na"]
    passed = [f for f in applicable if f["status"] == "pass"]
    failed = [f for f in applicable if f["status"] == "fail"]
    info = git_info(root)
    return {
        "product": os.path.basename(root),
        "repo": root,
        "commit": info["commit"],
        "branch": info["branch"],
        "mode": mode,
        "base": base,
        "changed_files": changed,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "score": {"passed": len(passed), "failed": len(failed), "applicable": len(applicable),
                  "pct": round(100.0 * len(passed) / len(applicable), 1) if applicable else None},
        "findings": findings,
    }


def print_report(result):
    s = result["score"]
    print(f"\n=== SRE Standards report: {result['product']} ({result['branch']}@{result['commit']}) ===")
    if result.get("mode") == "diff":
        print(f"Diff mode vs {result['base']}: {len(result['changed_files'])} changed file(s)")
    print(f"Score: {s['passed']}/{s['applicable']} checks passing ({s['pct']}%) — advisory, non-blocking\n")
    for f in result["findings"]:
        if f["status"] == "na":
            continue
        mark = "PASS" if f["status"] == "pass" else "FAIL"
        print(f"[{mark}] {f['id']}  ({f['severity']})  [{f['standard']} | {f['question']}]")
        print(f"       {f['message']}")
        if f["status"] == "fail":
            for e in f["evidence"][:5]:
                print(f"       - {e}")
    print()


def main():
    ap = argparse.ArgumentParser(description="SRE Standards gap report (PoC)")
    ap.add_argument("--repo", action="append", required=True, help="Path to a service repo (repeatable)")
    ap.add_argument("--out", default="poc/reports", help="Output directory for JSON results")
    ap.add_argument("--base", default=None,
                    help="Diff mode: check only what changed vs this git ref (e.g. main); adds commit-time checks")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    results = []
    for r in args.repo:
        if not os.path.isdir(r):
            print(f"skip: {r} not a directory", file=sys.stderr)
            continue
        result = run_repo(r, base=args.base)
        results.append(result)
        print_report(result)
        out_path = os.path.join(args.out, result["product"] + ".json")
        with open(out_path, "w") as fh:
            json.dump(result, fh, indent=2)
        print(f"JSON result: {out_path}")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "products": [
            {"product": r["product"], "commit": r["commit"], "score": r["score"],
             "failures": [f["id"] for f in r["findings"] if f["status"] == "fail"]}
            for r in results
        ],
    }
    with open(os.path.join(args.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print(f"\nCentral summary: {os.path.join(args.out, 'summary.json')}")


if __name__ == "__main__":
    main()
