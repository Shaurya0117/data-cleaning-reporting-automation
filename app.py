"""Interactive Streamlit Data Cleaning & Automated Reporting Studio."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.cleaner import load_cleaning_rules, run_automated_cleaning
from src.data_generator import generate_messy_datasets
from src.reporting import export_automated_reports
from src.visualizations import generate_automation_charts


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
DEFAULT_RULES = BASE_DIR / "config" / "cleaning_rules.yaml"

st.set_page_config(page_title="Data Cleaning & Reporting Automation", page_icon="🧹", layout="wide")


@st.cache_data(show_spinner=False)
def _load_default_messy_feeds():
    if not (RAW_DIR / "messy_sales_orders.csv").exists():
        generate_messy_datasets(RAW_DIR)
    csv_df = pd.read_csv(RAW_DIR / "messy_sales_orders.csv", dtype=str, keep_default_na=False)
    json_records = json.loads((RAW_DIR / "messy_regional_feed.json").read_text(encoding="utf-8"))
    raw_df = pd.concat([csv_df, pd.DataFrame(json_records)], ignore_index=True)
    ref_df = pd.read_excel(RAW_DIR / "messy_product_reference.xlsx", sheet_name="product_reference")
    return raw_df, ref_df


def main() -> None:
    st.title("🧹 Automated Data Cleaning & Executive Reporting Studio")
    st.caption(
        "Config-driven preprocessing workflow that handles missing values, duplicates, mixed dates, "
        "currency formatting, and categorical typos — then auto-generates Excel, HTML & visual reports."
    )

    rules = load_cleaning_rules(DEFAULT_RULES)

    with st.sidebar:
        st.header("1. Data Feed Selection")
        source_mode = st.radio("Source", ["Built-in Messy Enterprise Feeds (CSV+Excel+JSON)", "Upload Custom Messy File"])
        ref_df = None
        if source_mode == "Upload Custom Messy File":
            uploaded = st.file_uploader("Upload messy CSV or Excel (.xlsx)", type=["csv", "xlsx", "xls"])
            if uploaded is None:
                st.info("Upload a messy CSV/Excel file or switch to the built-in enterprise feed.")
                st.stop()
            if uploaded.name.lower().endswith((".xlsx", ".xls")):
                raw_df = pd.read_excel(io.BytesIO(uploaded.read()), dtype=str)
            else:
                raw_df = pd.read_csv(io.BytesIO(uploaded.read()), dtype=str, keep_default_na=False)
        else:
            raw_df, ref_df = _load_default_messy_feeds()

        st.divider()
        st.header("2. Automation Rule Controls")
        enable_dedup = st.checkbox("Remove Exact & Near-Duplicate IDs", value=True)
        enable_typo = st.checkbox("Canonicalize Categorical Typos & Casing", value=True)
        impute_strategy = st.selectbox("Numeric Imputation Strategy", ["median", "mean", "zero"])
        iqr_mult = st.slider("Outlier IQR Winsorization Multiplier", min_value=1.5, max_value=5.0, value=3.0, step=0.5)

    result = run_automated_cleaning(
        raw_df,
        rules=rules,
        reference_df=ref_df,
        enable_dedup=enable_dedup,
        enable_typo_fix=enable_typo,
        numeric_impute_strategy=impute_strategy,
        outlier_iqr_mult=iqr_mult,
    )
    sc = result.scorecard

    # KPI Cards
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Overall Health Score", f"{sc['after']['overall_health']:.1f}%", f"+{sc['health_gain_pts']:.1f} pts vs raw")
    c2.metric("Clean Records", f"{sc['clean_rows']:,}", f"From {sc['raw_rows']:,} raw rows")
    c3.metric("Duplicates Removed", f"{sc['duplicates_removed']:,}", f"Uniqueness: {sc['after']['uniqueness']:.1f}%")
    c4.metric("Quarantined Rows", f"{sc['quarantined_rows']:,}", "Corrupt dates / missing IDs")
    c5.metric("Completeness", f"{sc['after']['completeness']:.1f}%", f"Was {sc['before']['completeness']:.1f}%")

    tab1, tab2, tab3, tab4 = st.tabs(
        ["📊 Quality Before vs After", "📜 Audit Log & Quarantine", "📈 Automated Business Summary", "⬇️ Export Reports (CSV / Excel / HTML)"]
    )

    with tab1:
        dims = ["Completeness", "Uniqueness", "Validity", "Consistency", "Overall Health"]
        keys = ["completeness", "uniqueness", "validity", "consistency", "overall_health"]
        fig_q = go.Figure(
            data=[
                go.Bar(name="Before Cleaning (Raw)", x=dims, y=[sc["before"][k] for k in keys], marker_color="#e74c3c"),
                go.Bar(name="After Cleaning", x=dims, y=[sc["after"][k] for k in keys], marker_color="#27ae60"),
            ]
        )
        fig_q.update_layout(barmode="group", yaxis_range=[0, 110], title="4-Pillar Data Quality Scorecard", height=400)
        st.plotly_chart(fig_q, use_container_width=True)

        st.subheader("Column-Level Missingness & Cardinality Profile")
        st.dataframe(result.column_profile_df, use_container_width=True, hide_index=True)

    with tab2:
        col_a, col_b = st.columns([1.2, 1.0])
        with col_a:
            st.subheader("Transformation Audit Trail")
            st.dataframe(result.audit_log_df, use_container_width=True, hide_index=True)
        with col_b:
            fig_aud = px.bar(
                result.audit_log_df.sort_values("records_affected"),
                x="records_affected",
                y="stage",
                orientation="h",
                title="Records Repaired / Filtered by Stage",
            )
            st.plotly_chart(fig_aud, use_container_width=True)

        st.subheader(f"Quarantined Exception Records ({len(result.quarantine_df):,})")
        st.dataframe(result.quarantine_df.head(200), use_container_width=True, hide_index=True)

    with tab3:
        clean = result.cleaned_df
        if {"category", "clean_net_total"}.issubset(clean.columns):
            g1, g2 = st.columns(2)
            with g1:
                cat_rev = clean.groupby("category", as_index=False)["clean_net_total"].sum().sort_values("clean_net_total", ascending=False)
                st.plotly_chart(px.bar(cat_rev, x="category", y="clean_net_total", title="Cleaned Revenue by Category"), use_container_width=True)
            with g2:
                if "region" in clean.columns:
                    reg_rev = clean.groupby("region", as_index=False)["clean_net_total"].sum()
                    st.plotly_chart(px.pie(reg_rev, names="region", values="clean_net_total", hole=0.45, title="Revenue Share by Canonical Region"), use_container_width=True)
        st.subheader("Cleaned Dataset Preview")
        st.dataframe(clean.head(300), use_container_width=True, hide_index=True)

    with tab4:
        st.subheader("One-Click Automated Deliverable Downloads")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            charts = generate_automation_charts(result, tmp_path / "figs")
            rep_files = export_automated_reports(result, charts, tmp_path / "proc", tmp_path / "reps")

            b1, b2, b3, b4 = st.columns(4)
            with b1:
                st.download_button(
                    "⬇️ Cleaned Dataset (.csv)",
                    data=rep_files["cleaned_csv"].read_bytes(),
                    file_name="cleaned_orders.csv",
                    mime="text/csv",
                )
            with b2:
                st.download_button(
                    "⬇️ Excel Executive Report (.xlsx)",
                    data=rep_files["excel"].read_bytes(),
                    file_name="automated_executive_report.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            with b3:
                st.download_button(
                    "⬇️ Standalone HTML Report (.html)",
                    data=rep_files["html"].read_bytes(),
                    file_name="automated_report.html",
                    mime="text/html",
                )
            with b4:
                st.download_button(
                    "⬇️ Audit Log (.json)",
                    data=rep_files["audit_json"].read_bytes(),
                    file_name="cleaning_audit_log.json",
                    mime="application/json",
                )


if __name__ == "__main__":
    main()
