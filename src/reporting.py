"""Automated report generators: Cleaned CSV, JSON audit log, styled Excel workbook, Jinja2 HTML report & Markdown."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Dict, List

from jinja2 import Template
import pandas as pd

from src.cleaner import CleaningResult


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Automated Data Quality & Executive Report</title>
<style>
  body { font-family: 'Segoe UI', Arial, sans-serif; margin: 32px auto; max-width: 1100px; color: #1f2937; line-height: 1.5; }
  h1 { color: #1f4e78; border-bottom: 3px solid #1f4e78; padding-bottom: 8px; }
  h2 { color: #1f4e78; margin-top: 28px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin: 20px 0; }
  .card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; }
  .card .label { font-size: 12px; text-transform: uppercase; color: #64748b; font-weight: 600; }
  .card .val { font-size: 24px; font-weight: 700; color: #0f172a; margin-top: 4px; }
  .card .sub { font-size: 12px; color: #16a34a; margin-top: 2px; }
  table { width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }
  th { background: #1f4e78; color: white; text-align: left; padding: 8px 10px; }
  td { border-bottom: 1px solid #e5e7eb; padding: 7px 10px; }
  tr:nth-child(even) { background: #f9fafb; }
  .charts { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 16px; }
  .charts img { width: 100%; border: 1px solid #e2e8f0; border-radius: 6px; }
</style>
</head>
<body>
  <h1>Automated Data Cleaning & Executive Summary Report</h1>
  <p>Generated automatically by the <strong>Data Cleaning & Reporting Workflow</strong>.</p>

  <div class="kpi-grid">
    <div class="card">
      <div class="label">Overall Health Score</div>
      <div class="val">{{ scorecard.after.overall_health }}%</div>
      <div class="sub">+{{ scorecard.health_gain_pts }} pts (from {{ scorecard.before.overall_health }}%)</div>
    </div>
    <div class="card">
      <div class="label">Clean Valid Records</div>
      <div class="val">{{ "{:,}".format(scorecard.clean_rows) }}</div>
      <div class="sub">From {{ "{:,}".format(scorecard.raw_rows) }} raw rows</div>
    </div>
    <div class="card">
      <div class="label">Duplicates Removed</div>
      <div class="val">{{ "{:,}".format(scorecard.duplicates_removed) }}</div>
      <div class="sub">Uniqueness: {{ scorecard.after.uniqueness }}%</div>
    </div>
    <div class="card">
      <div class="label">Quarantined Exceptions</div>
      <div class="val">{{ "{:,}".format(scorecard.quarantined_rows) }}</div>
      <div class="sub">Isolated for audit review</div>
    </div>
  </div>

  <h2>Transformation Audit Log</h2>
  <table>
    <thead><tr><th>Step</th><th>Stage</th><th>Records Affected</th><th>Rule Applied</th></tr></thead>
    <tbody>
      {% for row in audit_rows %}
      <tr><td>{{ row.step_order }}</td><td><strong>{{ row.stage }}</strong></td><td>{{ "{:,}".format(row.records_affected) }}</td><td>{{ row.rule_applied }}</td></tr>
      {% endfor %}
    </tbody>
  </table>

  <h2>Visual Quality & Business Summaries</h2>
  <div class="charts">
    {% for b64 in chart_b64_list %}
    <img src="data:image/png;base64,{{ b64 }}" alt="Automated Chart" />
    {% endfor %}
  </div>
</body>
</html>
"""


def export_automated_reports(
    result: CleaningResult,
    chart_paths: List[Path],
    processed_dir: str | Path,
    reports_dir: str | Path,
) -> Dict[str, Path]:
    proc_path = Path(processed_dir)
    rep_path = Path(reports_dir)
    proc_path.mkdir(parents=True, exist_ok=True)
    rep_path.mkdir(parents=True, exist_ok=True)

    clean_csv = proc_path / "cleaned_orders.csv"
    quarantine_csv = proc_path / "quarantined_records.csv"
    result.cleaned_df.to_csv(clean_csv, index=False)
    result.quarantine_df.to_csv(quarantine_csv, index=False)

    audit_csv = rep_path / "cleaning_audit_log.csv"
    audit_json = rep_path / "cleaning_audit_log.json"
    result.audit_log_df.to_csv(audit_csv, index=False)
    audit_payload = {
        "scorecard": result.scorecard,
        "steps": result.audit_log_df.to_dict(orient="records"),
    }
    audit_json.write_text(json.dumps(audit_payload, indent=2), encoding="utf-8")

    # Multi-sheet Styled Excel Executive Report
    excel_file = rep_path / "automated_executive_report.xlsx"
    clean = result.cleaned_df
    cat_summary = (
        clean.groupby("category", as_index=False)
        .agg(orders=("order_id", "count"), units=("quantity", "sum"), net_revenue=("clean_net_total", "sum"))
        .sort_values("net_revenue", ascending=False)
        if {"category", "order_id", "quantity", "clean_net_total"}.issubset(clean.columns)
        else pd.DataFrame()
    )
    reg_summary = (
        clean.groupby("region", as_index=False)
        .agg(orders=("order_id", "count"), net_revenue=("clean_net_total", "sum"))
        .sort_values("net_revenue", ascending=False)
        if {"region", "order_id", "clean_net_total"}.issubset(clean.columns)
        else pd.DataFrame()
    )

    sc = result.scorecard
    score_df = pd.DataFrame(
        [
            {"Metric": "Total Raw Rows", "Before": sc["raw_rows"], "After": sc["clean_rows"]},
            {"Metric": "Completeness (%)", "Before": sc["before"]["completeness"], "After": sc["after"]["completeness"]},
            {"Metric": "Uniqueness (%)", "Before": sc["before"]["uniqueness"], "After": sc["after"]["uniqueness"]},
            {"Metric": "Validity (%)", "Before": sc["before"]["validity"], "After": sc["after"]["validity"]},
            {"Metric": "Consistency (%)", "Before": sc["before"]["consistency"], "After": sc["after"]["consistency"]},
            {"Metric": "Overall Data Health (%)", "Before": sc["before"]["overall_health"], "After": sc["after"]["overall_health"]},
        ]
    )

    with pd.ExcelWriter(excel_file, engine="xlsxwriter") as writer:
        wb = writer.book
        hdr_fmt = wb.add_format({"bold": True, "bg_color": "#1F4E78", "font_color": "white", "border": 1})
        sheets = [
            ("Executive_Summary", score_df),
            ("Audit_Log", result.audit_log_df),
            ("Column_Profile", result.column_profile_df),
            ("Category_Summary", cat_summary),
            ("Region_Summary", reg_summary),
            ("Quarantine_Exceptions", result.quarantine_df),
            ("Clean_Data_Sample_500", clean.head(500)),
        ]
        for s_name, s_df in sheets:
            if s_df.empty:
                continue
            s_df.to_excel(writer, sheet_name=s_name, index=False)
            ws = writer.sheets[s_name]
            for c_idx, col_name in enumerate(s_df.columns):
                ws.write(0, c_idx, col_name, hdr_fmt)
                ws.set_column(c_idx, c_idx, max(len(str(col_name)) + 4, 15))

        if chart_paths and chart_paths[0].exists():
            writer.sheets["Executive_Summary"].insert_image("E2", str(chart_paths[0]), {"x_scale": 0.58, "y_scale": 0.58})

    # Standalone Jinja2 HTML report with embedded Base64 charts
    chart_b64_list = [base64.b64encode(p.read_bytes()).decode("ascii") for p in chart_paths if p.exists()]
    html_rendered = Template(HTML_TEMPLATE).render(
        scorecard=sc,
        audit_rows=result.audit_log_df.to_dict(orient="records"),
        chart_b64_list=chart_b64_list,
    )
    html_file = rep_path / "automated_report.html"
    html_file.write_text(html_rendered, encoding="utf-8")

    # Markdown summary
    md_lines = [
        "# Data Cleaning & Reporting Automation Summary",
        "",
        f"- **Raw Rows Ingested:** `{sc['raw_rows']:,}` -> **Clean Valid Rows:** `{sc['clean_rows']:,}` (`{sc['quarantined_rows']:,}` quarantined, `{sc['duplicates_removed']:,}` duplicates removed)",
        f"- **Data Health Improvement:** **{sc['before']['overall_health']:.2f}%** -> **{sc['after']['overall_health']:.2f}%** (`+{sc['health_gain_pts']:.2f}` pts)",
        "",
        "## Audit Trail",
        "",
        "| Step | Stage | Records Affected | Rule Applied |",
        "|---:|---|---:|---|",
    ]
    for _, r in result.audit_log_df.iterrows():
        md_lines.append(f"| {int(r['step_order'])} | {r['stage']} | {int(r['records_affected']):,} | {r['rule_applied']} |")

    md_file = rep_path / "automation_summary.md"
    md_file.write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "cleaned_csv": clean_csv,
        "quarantine_csv": quarantine_csv,
        "audit_csv": audit_csv,
        "audit_json": audit_json,
        "excel": excel_file,
        "html": html_file,
        "markdown": md_file,
    }
