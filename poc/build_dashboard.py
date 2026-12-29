#!/usr/bin/env python3
"""Build the central gap-visibility dashboard from poc/reports/*.json (PoC)."""
import glob
import json
import os
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "poc/reports"
HTML = os.path.join(OUT, "dashboard.html")

results = []
for p in sorted(glob.glob(os.path.join(OUT, "*.json"))):
    if os.path.basename(p) == "summary.json":
        continue
    with open(p) as fh:
        results.append(json.load(fh))

results.sort(key=lambda r: r["score"]["pct"] if r["score"]["pct"] is not None else 0, reverse=True)

fail_counts = {}
for r in results:
    for f in r["findings"]:
        if f["status"] == "fail":
            fail_counts[f["id"]] = fail_counts.get(f["id"], 0) + 1
common = sorted(fail_counts.items(), key=lambda kv: -kv[1])

rows = []
for r in results:
    s = r["score"]
    color = "#2e7d32" if s["pct"] >= 75 else "#ef6c00" if s["pct"] >= 50 else "#c62828"
    fails = [f for f in r["findings"] if f["status"] == "fail"]
    details = "".join(
        f"<li><b>{f['id']}</b> — {f['message']}"
        + ("".join(f"<br><code>{e}</code>" for e in f["evidence"][:3]) if f["evidence"] else "")
        + f"</li>" for f in fails)
    rows.append(
        f"<tr><td><b>{r['product']}</b><br><small>{r['branch']}@{r['commit']}</small></td>"
        f"<td style='color:{color};font-weight:700'>{s['passed']}/{s['applicable']} ({s['pct']}%)</td>"
        f"<td>{len(fails)}</td><td><ul>{details}</ul></td></tr>")

common_rows = "".join(
    f"<tr><td><code>{k}</code></td><td>{v}</td></tr>" for k, v in common)

html = f"""<!doctype html><html><head><meta charset="utf-8"><title>SRE Standards — Central Gap Report</title>
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:2rem;background:#fafafa;color:#1a1a1a}}
h1{{font-size:1.4rem}} h2{{font-size:1.1rem;margin-top:1.5rem}}
table{{border-collapse:collapse;width:100%;background:#fff}}
td,th{{border:1px solid #e0e0e0;padding:8px;vertical-align:top;text-align:left}}
th{{background:#f0f0f0}}
ul{{margin:0;padding-left:1rem}} small{{color:#666}} code{{background:#f4f4f4;padding:0 3px;font-size:.85em}}
.note{{background:#fff8e1;border:1px solid #f0d060;padding:8px 12px;font-size:.9em;margin:1rem 0}}
</style></head><body>
<h1>SRE Standards — Central Gap Report</h1>
<p>Non-blocking, advisory. Generated {results[0]['timestamp'] if results else ''} — findings are what each product's repo
<i>does not yet show</i> at commit time. Presence ≠ quality; design questions remain in review.</p>
<div class="note">This report consolidates per-repo findings so gaps by product are visible centrally,
before they surface in NPI / PRR reviews.</div>
<h2>Per-product readiness</h2>
<table><tr><th>Product</th><th>Score</th><th>Open gaps</th><th>Findings</th></tr>{''.join(rows)}</table>
<h2>Most common gaps across products</h2>
<table><tr><th>Check</th><th>Products failing</th></tr>{common_rows}</table>
</body></html>"""

with open(HTML, "w") as fh:
    fh.write(html)
print(f"Dashboard: {os.path.abspath(HTML)}")
