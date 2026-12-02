# Data Cleaning & Reporting Automation

An end-to-end **Automated Data Preprocessing, Validation & Executive Reporting Pipeline** built with **Python, Pandas, PyYAML, Jinja2, OpenPyXL, XlsxWriter, Matplotlib, Plotly, and Streamlit**.

## Key Features Implemented

1. **Config-Driven Cleaning & Quarantine (`config/cleaning_rules.yaml`, `src/cleaner.py`)**
   - Unifies multi-format raw feeds (`CSV`, `Excel`, `JSON`).
   - Normalizes null placeholders (`"N/A"`, `"null"`, `"--"`, `"?"`), strips whitespace, and canonicalizes typos/casing variants (`"electornics"` → `"Electronics"`, `"N-Zone"` → `"North"`).
   - Parses mixed currency strings (`"$1,299.50"`, `"USD 89.00"`) and 6+ mixed date formats.
   - Removes exact and near-duplicate order IDs, quarantines unrecoverable rows with explicit reason codes (`MISSING_ORDER_ID`, `INVALID_OR_OUT_OF_RANGE_DATE`), imputes missing values via reference lookup & median/mode rules, and winsorizes extreme price outliers.

2. **Automated Executive Reporting (`src/reporting.py`, `src/visualizations.py`)**
   - Scores data quality **Before vs. After** across Completeness, Uniqueness, Validity, and Consistency.
   - Generates 4 publication-grade 300-DPI PNG charts (`outputs/figures/`).
   - Auto-exports **Cleaned CSV**, **Quarantine CSV**, **Audit Log (`.json` & `.csv`)**, **Multi-Sheet Styled Excel Report (`.xlsx`)**, and a **Standalone Jinja2 HTML Executive Report (`.html`)** with embedded visual summaries.

3. **Interactive Studio (`app.py`)**
   - Upload any messy CSV/Excel file or test on the built-in messy feeds, toggle cleaning rules live, inspect quarantined exceptions, and download all cleaned data and reports in one click.

## Quick Start

```bash
pip install -r requirements.txt
python run_pipeline.py
# Or automate any custom CSV/Excel file:
python run_pipeline.py --input path/to/messy_file.csv

streamlit run app.py
python -m unittest discover -s tests -v
```
