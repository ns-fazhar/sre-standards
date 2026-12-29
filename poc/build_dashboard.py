#!/usr/bin/env python3
"""Build the central gap-visibility dashboard from collected SRE Standards reports.

Usage: python3 build_dashboard.py <reports_dir>

Scans <reports_dir> recursively for report JSONs (excluding summary.json),
groups them by product, and renders a single static dashboard:

  - latest score per product with a trend sparkline over collected history
  - most-common gaps across products (latest snapshot)
  - per-product open gaps with evidence

Writes <reports_dir>/dashboard.html and <reports_dir>/index.html (same content;
index.html is what GitHub Pages serves at the site root).

No external dependencies — pure Python + inline SVG/CSS, works offline.
"""
import glob
import html
import json
import os
import sys
from collections import Counter

OUT = sys.argv[1] if len(sys.argv) > 1 else "poc/reports"
HTML = os.path.join(OUT, "dashboard.html")
INDEX = os.path.join(OUT, "index.html")

results = []
for p in sorted(glob.glob(os.path.join(OUT, "**", "*.json"), recursive=True)):
    if os.path.basename(p) == "summary.json":
        continue
    if os.path.relpath(p, OUT).startswith("api" + os.sep):
        continue  # don't re-ingest our own API output
    try:
        with open(p) as fh:
            r = json.load(fh)
        if "product" in r and "findings" in r and "score" in r:
            r["_path"] = p
            results.append(r)
    except (OSError, ValueError):
        continue

# group by product, keep chronological history (oldest -> newest)
history = {}
for r in results:
    history.setdefault(r["product"], []).append(r)
for runs in history.values():
    runs.sort(key=lambda r: r.get("timestamp") or "")

products = sorted(
    history.items(),
    key=lambda kv: (kv[1][-1]["score"].get("pct") if kv[1][-1]["score"].get("pct") is not None else 0),
    reverse=True,
)

generated = max((r.get("timestamp") or "" for r in results), default="")


def pct(r):
    p = r["score"].get("pct")
    return p if p is not None else 0


def color(p):
    return "#2e7d32" if p >= 75 else "#ef6c00" if p >= 50 else "#c62828"


def sparkline(runs):
    """Inline SVG polyline of score pct over run history."""
    w, h, pad = 90, 24, 3
    pts = [pct(r) for r in runs]
    if len(pts) < 2:
        return "<span style='color:#999'>—</span>"
    n = len(pts)
    xs = [pad + i * (w - 2 * pad) / (n - 1) for i in range(n)]
    ys = [h - pad - (v / 100.0) * (h - 2 * pad) for v in pts]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    last = pts[-1]
    return (f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' aria-label='score trend'>"
            f"<polyline points='{poly}' fill='none' stroke='{color(last)}' stroke-width='1.5'/>"
            f"<circle cx='{xs[-1]:.1f}' cy='{ys[-1]:.1f}' r='2.2' fill='{color(last)}'/></svg>")


rows = []
fail_counts = Counter()
total_reports = 0
for product, runs in products:
    latest = runs[-1]
    s = latest["score"]
    total_reports += len(runs)
    fails = [f for f in latest["findings"] if f["status"] == "fail"]
    for f in fails:
        fail_counts[f["id"]] += 1
    delta = ""
    if len(runs) >= 2:
        d = round(pct(runs[-1]) - pct(runs[-2]), 1)
        if d > 0:
            delta = f" <span style='color:#2e7d32'>▲{d}</span>"
        elif d < 0:
            delta = f" <span style='color:#c62828'>▼{abs(d)}</span>"
    details = "".join(
        f"<li><b>{html.escape(f['id'])}</b> — {html.escape(f['message'])}"
        + ("".join(f"<br><code>{html.escape(e)}</code>" for e in f["evidence"][:3]) if f["evidence"] else "")
        + "</li>" for f in fails)
    mode = latest.get("mode", "repo")
    base = f" vs {html.escape(str(latest.get('base')))}" if latest.get("base") else ""
    rows.append(
        f"<tr><td><b>{html.escape(product)}</b><br><small>{html.escape(latest.get('branch', ''))}@{html.escape(latest.get('commit', ''))} · "
        f"{html.escape(mode)}{base}</small></td>"
        f"<td style='color:{color(pct(latest))};font-weight:700;white-space:nowrap'>{s['passed']}/{s['applicable']} ({s['pct']}%){delta}</td>"
        f"<td>{sparkline(runs)}</td>"
        f"<td>{len(runs)}</td>"
        f"<td><small>{html.escape((latest.get('timestamp') or '')[:19].replace('T', ' '))}Z</small></td>"
        f"<td><ul>{details}</ul></td></tr>")

common_rows = "".join(
    f"<tr><td><code>{html.escape(k)}</code></td><td>{v} of {len(products)}</td></tr>"
    for k, v in fail_counts.most_common())

page = f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SRE Standards — Central Gap Report</title>
<style>
:root{{--fg:#1a1a1a;--muted:#666;--bg:#fafafa;--card:#fff;--line:#e0e0e0;--head:#f0f0f0;--note:#fff8e1;--noteline:#f0d060}}
@media (prefers-color-scheme: dark){{:root{{--fg:#e6e6e6;--muted:#9a9a9a;--bg:#111417;--card:#1a1e22;--line:#2c333a;--head:#232a31;--note:#2a2517;--noteline:#5a4d1e}}}}
body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:2rem auto;max-width:1200px;padding:0 16px;background:var(--bg);color:var(--fg)}}
h1{{font-size:1.4rem;margin-bottom:.2rem}} h2{{font-size:1.1rem;margin-top:1.6rem}}
.meta{{color:var(--muted);font-size:.9em}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin:1rem 0}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:130px}}
.kpi b{{font-size:1.3rem;display:block}}
.kpi span{{color:var(--muted);font-size:.8em}}
table{{border-collapse:collapse;width:100%;background:var(--card);font-size:.92em}}
td,th{{border:1px solid var(--line);padding:8px;vertical-align:top;text-align:left}}
th{{background:var(--head)}}
ul{{margin:0;padding-left:1rem}} small{{color:var(--muted)}}
code{{background:var(--head);padding:0 3px;font-size:.85em;border-radius:3px}}
.note{{background:var(--note);border:1px solid var(--noteline);padding:8px 12px;font-size:.9em;margin:1rem 0;border-radius:6px}}
.wrap{{overflow-x:auto}}
</style></head><body>
<h1>SRE Standards — Central Gap Report</h1>
<p class="meta">Non-blocking, advisory. Latest report collected: {html.escape(generated[:19].replace('T', ' '))}Z</p>
<div class="kpis">
  <div class="kpi"><b>{len(products)}</b><span>products tracked</span></div>
  <div class="kpi"><b>{total_reports}</b><span>reports collected</span></div>
  <div class="kpi"><b>{sum(1 for _, r in products if any(f['status'] == 'fail' for f in r[-1]['findings']))}</b><span>products with open gaps</span></div>
  <div class="kpi"><b>{len(fail_counts)}</b><span>distinct gap types</span></div>
</div>
<div class="note">Each row is the latest report for a product; the sparkline shows the score trend over collected history.
Findings are what the product's repo <i>does not yet show</i> at commit time — presence ≠ quality; design judgment stays with the engineer.
Gaps surfaced here are the same artifacts NPI / PRR reviews ask for.</div>
<h2>Per-product readiness</h2>
<div class="wrap"><table>
<tr><th>Product</th><th>Latest score</th><th>Trend</th><th>Reports</th><th>Last report</th><th>Open gaps</th></tr>
{''.join(rows)}
</table></div>
<h2>Most common gaps across products (latest report each)</h2>
<table><tr><th>Check</th><th>Products failing</th></tr>{common_rows}</table>
</body></html>"""

for path in (HTML, INDEX):
    with open(path, "w") as fh:
        fh.write(page)

# ---------------------------------------------------------------------------
# Hosted JSON API (static files served by the same GitHub Pages site)
#   api/reports.json          — index: per-product latest summary + history
#   api/latest/<product>.json — full latest report JSON for a product
# ---------------------------------------------------------------------------
api_dir = os.path.join(OUT, "api")
latest_dir = os.path.join(api_dir, "latest")
os.makedirs(latest_dir, exist_ok=True)

api = {"generated_at": generated, "products": {}, "common_gaps": dict(fail_counts.most_common())}
for product, runs in products:
    latest = runs[-1]
    fails = [f for f in latest["findings"] if f["status"] == "fail"]
    api["products"][product] = {
        "latest": {
            "timestamp": latest.get("timestamp"),
            "score": latest["score"],
            "branch": latest.get("branch"),
            "commit": latest.get("commit"),
            "mode": latest.get("mode"),
            "base": latest.get("base"),
            "gaps": [f["id"] for f in fails],
            "report_url": f"api/latest/{product}.json",
        },
        "history": [
            {"timestamp": r.get("timestamp"), "score": r["score"],
             "report_url": os.path.relpath(r["_path"], OUT).replace(os.sep, "/")}
            for r in runs
        ],
    }
    with open(os.path.join(latest_dir, product + ".json"), "w") as fh:
        json.dump(latest, fh, indent=2)
with open(os.path.join(api_dir, "reports.json"), "w") as fh:
    json.dump(api, fh, indent=2)

print(f"Dashboard: {os.path.abspath(HTML)} ({len(products)} products, {total_reports} reports)")
print(f"API index: {os.path.abspath(os.path.join(api_dir, 'reports.json'))}")
