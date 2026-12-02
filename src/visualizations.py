"""Publication-grade 300-DPI Matplotlib visual summaries for Data Cleaning & Automation."""

from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from src.cleaner import CleaningResult


plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
    }
)


def generate_automation_charts(result: CleaningResult, figures_dir: str | Path) -> List[Path]:
    """Create 4 automated visual summaries comparing raw vs cleaned data and business KPIs."""
    fig_path = Path(figures_dir)
    fig_path.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []

    sc = result.scorecard
    before = sc["before"]
    after = sc["after"]

    # 1. Data Health Scorecard: Before vs After
    dims = ["Completeness", "Uniqueness", "Validity", "Consistency", "Overall Health"]
    keys = ["completeness", "uniqueness", "validity", "consistency", "overall_health"]
    b_vals = [before[k] for k in keys]
    a_vals = [after[k] for k in keys]

    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    x = np.arange(len(dims))
    w = 0.36
    bars_b = ax.bar(x - w / 2, b_vals, width=w, color="#e74c3c", alpha=0.85, label="Before Cleaning (Raw)")
    bars_a = ax.bar(x + w / 2, a_vals, width=w, color="#27ae60", alpha=0.90, label="After Automated Cleaning")
    ax.set_xticks(x)
    ax.set_xticklabels(dims, fontsize=10, fontweight="bold")
    ax.set_ylim(0, 114)
    ax.set_ylabel("Quality Score (%)")
    ax.set_title("Automated Data Quality Scorecard: Before vs. After Cleaning", fontsize=13, fontweight="bold", pad=12)
    ax.legend(loc="lower right")
    for b in bars_b:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}%", ha="center", fontsize=8.5)
    for b in bars_a:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}%", ha="center", fontsize=8.5, fontweight="bold")
    fig.tight_layout()
    p1 = fig_path / "01_data_health_before_after.png"
    fig.savefig(p1, dpi=300)
    plt.close(fig)
    saved.append(p1)

    # 2. Column Missingness Comparison
    prof = result.column_profile_df.sort_values("raw_missing_pct", ascending=True)
    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    y = np.arange(len(prof))
    ax.barh(y - 0.18, prof["raw_missing_pct"], height=0.35, color="#e67e22", label="Raw Missing %")
    ax.barh(y + 0.18, prof["clean_missing_pct"], height=0.35, color="#2ecc71", label="Clean Missing %")
    ax.set_yticks(y)
    ax.set_yticklabels(prof["column"], fontsize=9.5)
    ax.set_xlabel("Missing Values (%)")
    ax.set_title("Column-Level Missingness Reduction After Automation", fontsize=13, fontweight="bold")
    ax.legend()
    fig.tight_layout()
    p2 = fig_path / "02_column_missingness_comparison.png"
    fig.savefig(p2, dpi=300)
    plt.close(fig)
    saved.append(p2)

    # 3. Audit Log Transformations Applied
    audit = result.audit_log_df.sort_values("records_affected", ascending=True)
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    y_a = np.arange(len(audit))
    bars = ax.barh(y_a, audit["records_affected"], color="#1f4e78", height=0.62)
    ax.set_yticks(y_a)
    ax.set_yticklabels(audit["stage"], fontsize=9.5)
    ax.set_xlabel("Records Processed / Repaired")
    ax.set_title("Automated Cleaning Actions Executed by Stage", fontsize=13, fontweight="bold")
    for b in bars:
        ax.text(b.get_width() + max(1.0, float(audit["records_affected"].max()) * 0.015), b.get_y() + b.get_height() / 2, f"{int(b.get_width()):,}", va="center", fontsize=8.5)
    ax.set_xlim(0, max(10.0, float(audit["records_affected"].max()) * 1.18))
    fig.tight_layout()
    p3 = fig_path / "03_audit_transformations_breakdown.png"
    fig.savefig(p3, dpi=300)
    plt.close(fig)
    saved.append(p3)

    # 4. Clean Business Summary: Monthly Revenue & Category Breakdown
    clean = result.cleaned_df
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(13, 5.0))
    if "order_date" in clean.columns and "clean_net_total" in clean.columns:
        tmp = clean.copy()
        tmp["month"] = pd.to_datetime(tmp["order_date"]).dt.to_period("M").astype(str)
        m_rev = tmp.groupby("month", as_index=False)["clean_net_total"].sum().sort_values("month")
        ax_l.plot(m_rev["month"], m_rev["clean_net_total"], marker="o", linewidth=2.2, color="#1b6ca8")
        ax_l.tick_params(axis="x", rotation=45)
        ax_l.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v / 1_000:,.0f}K"))
        ax_l.set_title("Cleaned Monthly Net Revenue Trend", fontsize=12, fontweight="bold")

    if "category" in clean.columns and "clean_net_total" in clean.columns:
        c_rev = clean.groupby("category", as_index=False)["clean_net_total"].sum().sort_values("clean_net_total", ascending=True)
        ax_r.barh(c_rev["category"], c_rev["clean_net_total"], color="#27ae60")
        ax_r.xaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v / 1_000:,.0f}K"))
        ax_r.set_title("Cleaned Revenue by Canonical Category", fontsize=12, fontweight="bold")

    fig.tight_layout()
    p4 = fig_path / "04_clean_executive_summary.png"
    fig.savefig(p4, dpi=300)
    plt.close(fig)
    saved.append(p4)

    return saved
