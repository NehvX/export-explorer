#!/usr/bin/env python3
"""
render_report.py - turn a report.json produced by parse_export.py into a
single, self-contained HTML page with proper charts (Chart.js). Two ways to
view it:

  * Inside Claude: the export-explorer skill reads report.json and renders the
    charts inline in the conversation (see SKILL.md). Nothing is published.
  * On disk / in a browser: this script writes report.html. The chart library
    (Chart.js) loads from the jsDelivr CDN the first time you open the file;
    all of YOUR data is embedded in the file itself and is never sent anywhere.

Usage:
    python render_report.py <report.json | output-folder> [--out report.html]
"""
import argparse
import html
import json
from datetime import datetime
from pathlib import Path

# Spotify-ish per-source accent (hex works in the dark report shell)
ACCENT = {
    "spotify": "#1DB954", "netflix": "#E50914", "instagram": "#E1306C",
    "tiktok": "#25F4EE", "google_youtube": "#FF4E45", "unknown": "#6C8BFF",
}
CHART_JS = "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"


def esc(s):
    return html.escape(str(s), quote=True)


def render(report):
    src = report.get("source", "unknown")
    accent = ACCENT.get(src, ACCENT["unknown"])
    label = report.get("source_label", src)
    period = report.get("period", {}).get("label", "")
    when = ""
    if report.get("generated_at"):
        try:
            when = datetime.fromisoformat(report["generated_at"].replace("Z", "")).strftime("%b %d, %Y %H:%M")
        except Exception:
            when = report["generated_at"]

    cards = "".join(
        f"<div class='stat'><div class='stat-v'>{esc(h['value'])}</div>"
        f"<div class='stat-l'>{esc(h['label'])}</div>"
        + (f"<div class='stat-s'>{esc(h['sub'])}</div>" if h.get("sub") else "")
        + "</div>"
        for h in report.get("headline", []))

    # Build section HTML + a list of chart specs rendered by Chart.js after load.
    charts = []
    blocks = []

    anomalies = report.get("anomalies", [])
    if anomalies:
        items = "".join(
            f"<li><b>{esc(a['type'].title())}</b> in {esc(a['month'])} "
            f"<span class='muted'>({a['value']:,})</span></li>" for a in anomalies)
        blocks.append(f"<section class='card'><h2>Notable changes</h2><ul class='anom'>{items}</ul></section>")

    for i, s in enumerate(report.get("sections", [])):
        cid = f"c{i}"
        t = s["type"]
        title = esc(s["title"])
        if t in ("ranked_bars", "bars", "timeline"):
            labels = [it["label"] for it in s["items"]]
            values = [round(it.get("value", 0), 1) for it in s["items"]]
            displays = [it.get("display") or f"{it.get('value', 0):,}" for it in s["items"]]
            kind = {"ranked_bars": "hbar", "bars": "bar", "timeline": "line"}[t]
            if not labels:
                blocks.append(f"<section class='card'><h2>{title}</h2><p class='muted'>No data.</p></section>")
                continue
            h = max(200, min(len(labels) * 34 + 60, 620)) if kind == "hbar" else 230
            blocks.append(
                f"<section class='card'><h2>{title}</h2>"
                f"<div class='cwrap' style='height:{h}px'>"
                f"<canvas id='{cid}' role='img' aria-label='{title}'></canvas></div></section>")
            charts.append({"id": cid, "kind": kind, "labels": labels,
                           "values": values, "displays": displays})
        elif t == "table":
            head = "".join(f"<th>{esc(c)}</th>" for c in s["columns"])
            body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>"
                           for row in s["rows"])
            blocks.append(f"<section class='card'><h2>{title}</h2><div class='tablewrap'>"
                          f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>")
        elif t == "list":
            items = s.get("items", [])
            if not items:
                inner = f"<p class='muted'>{esc(s.get('empty', 'Nothing here.'))}</p>"
            else:
                inner = ("<div class='chips'>" +
                         "".join(f"<span class='chip'>{esc(it['label'])}</span>" for it in items) + "</div>")
            cnt = f"<span class='count'>{len(items)}</span>" if items else ""
            blocks.append(f"<section class='card'><h2>{title} {cnt}</h2>{inner}</section>")
        elif t == "callouts":
            inner = "".join(f"<div class='callout'>{esc(it['label'])}</div>" for it in s["items"])
            blocks.append(f"<section class='card'><h2>{title}</h2><div class='callouts'>{inner}</div></section>")

    notes = report.get("notes", [])
    if notes:
        blocks.append("<section class='card notes'><h2>Notes</h2><ul>" +
                      "".join(f"<li>{esc(n)}</li>" for n in notes) + "</ul></section>")

    chart_json = json.dumps(charts)
    sections_html = "\n".join(blocks)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(label)} — Export Explorer</title>
<style>
:root {{ --accent:{accent}; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
  background:#0d0f14; color:#e8eaed; line-height:1.45; }}
.hero {{ background:#12151d; padding:40px 24px 28px; border-bottom:1px solid #1e2230; }}
.wrap {{ max-width:1040px; margin:0 auto; padding:0 24px; }}
.badge {{ display:inline-block; font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase;
  color:#0d0f14; background:var(--accent); padding:4px 10px; border-radius:20px; }}
h1 {{ font-size:30px; margin:14px 0 4px; font-weight:700; }}
.sub {{ color:#9aa0ad; font-size:14px; }}
.stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:14px; margin-top:24px; }}
.stat {{ background:#141824; border:1px solid #232838; border-radius:14px; padding:16px 18px; }}
.stat-v {{ font-size:26px; font-weight:700; color:#fff; }}
.stat-l {{ font-size:13px; color:#c3c8d2; margin-top:2px; }}
.stat-s {{ font-size:12px; color:#7f8695; margin-top:3px; }}
main {{ padding:28px 0 60px; }}
.grid {{ display:grid; grid-template-columns:1fr; gap:18px; }}
.card {{ background:#141824; border:1px solid #232838; border-radius:16px; padding:20px 22px; }}
.card h2 {{ font-size:16px; margin:0 0 16px; font-weight:650; color:#fff; display:flex; align-items:center; gap:8px; }}
.count {{ font-size:12px; font-weight:600; color:#0d0f14; background:var(--accent); border-radius:20px; padding:1px 9px; }}
.cwrap {{ position:relative; width:100%; }}
.tablewrap {{ overflow-x:auto; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th {{ text-align:left; color:#9aa0ad; font-weight:600; padding:8px 10px; border-bottom:1px solid #2a3042; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
td {{ padding:8px 10px; border-bottom:1px solid #1b2030; color:#d6dae2; }}
tbody tr:hover {{ background:#181d2b; }} td:first-child {{ color:#fff; font-weight:500; }}
.chips {{ display:flex; flex-wrap:wrap; gap:7px; max-height:300px; overflow-y:auto; }}
.chip {{ background:#1d2231; border:1px solid #2a3042; color:#c3c8d2; font-size:12.5px; padding:4px 10px; border-radius:8px; }}
.callouts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; }}
.callout {{ background:#1d2231; border-left:3px solid var(--accent); padding:12px 14px; border-radius:8px; font-size:14px; }}
.anom {{ margin:0; padding-left:18px; }} .anom li {{ margin:4px 0; }}
.notes {{ background:#15161f; }} .notes ul {{ margin:0; padding-left:18px; color:#aab0bd; font-size:13px; }}
.muted {{ color:#7f8695; }}
footer {{ text-align:center; color:#5a606e; font-size:12px; padding:24px; }}
</style></head>
<body>
<div class="hero"><div class="wrap">
  <span class="badge">{esc(label)}</span>
  <h1>Your {esc(label)} in review</h1>
  <div class="sub">Period: {esc(period)} &nbsp;·&nbsp; Generated locally {esc(when)} &nbsp;·&nbsp; Your data never left your machine</div>
  <div class="stats">{cards}</div>
</div></div>
<main><div class="wrap"><div class="grid">
{sections_html}
</div></div></main>
<footer>Built by Export Explorer · parsed 100% offline · your data is embedded locally, not uploaded</footer>
<script src="{CHART_JS}"></script>
<script>
var ACCENT = "{accent}";
var CHARTS = {chart_json};
function go() {{
  if (!window.Chart) {{ return setTimeout(go, 50); }}
  Chart.defaults.color = "#9aa0ad"; Chart.defaults.font.size = 12;
  var grid = "#232838";
  CHARTS.forEach(function(c) {{
    var el = document.getElementById(c.id); if (!el) return;
    var horiz = c.kind === "hbar";
    var line = c.kind === "line";
    new Chart(el, {{
      type: line ? "line" : "bar",
      data: {{ labels: c.labels, datasets: [{{
        data: c.values, backgroundColor: line ? "rgba(255,255,255,0.08)" : ACCENT,
        borderColor: ACCENT, borderWidth: line ? 2 : 0, borderRadius: line ? 0 : 4,
        fill: line, tension: 0.3, pointRadius: 0, barThickness: horiz ? 20 : undefined,
        maxBarThickness: 34 }}] }},
      options: {{ indexAxis: horiz ? "y" : "x", responsive: true, maintainAspectRatio: false,
        plugins: {{ legend: {{ display: false }},
          tooltip: {{ callbacks: {{ label: function(ctx) {{
            return (c.displays && c.displays[ctx.dataIndex]) || ctx.formattedValue; }} }} }} }},
        scales: {{
          x: {{ grid: {{ display: !horiz ? false : true, color: grid }},
                ticks: {{ autoSkip: c.labels.length > 24, maxRotation: 45 }} }},
          y: {{ grid: {{ color: grid }}, beginAtZero: true }} }} }}
    }});
  }});
}}
go();
</script>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="report.json or the output folder containing it")
    ap.add_argument("--out", default=None, help="Output HTML path (default: report.html beside the JSON)")
    args = ap.parse_args()
    p = Path(args.input).resolve()
    if p.is_dir():
        p = p / "report.json"
    report = json.loads(p.read_text(encoding="utf-8"))
    out = Path(args.out).resolve() if args.out else p.with_name("report.html")
    out.write_text(render(report), encoding="utf-8")
    print(f"Wrote visual report to {out}")


if __name__ == "__main__":
    main()
