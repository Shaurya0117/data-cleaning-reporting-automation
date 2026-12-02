# Data Cleaning & Reporting Automation Summary

- **Raw Rows Ingested:** `5,703` -> **Clean Valid Rows:** `5,433` (`67` quarantined, `203` duplicates removed)
- **Data Health Improvement:** **94.56%** -> **100.00%** (`+5.44` pts)

## Audit Trail

| Step | Stage | Records Affected | Rule Applied |
|---:|---|---:|---|
| 1 | Null Token Normalization | 815 | Converted tokens ['', 'na', 'n/a', 'null', 'none']... to standard NaN |
| 2 | Whitespace & Casing Trim | 1,169 | Stripped leading/trailing spaces and collapsed repeated whitespace |
| 3 | Categorical Canonicalization | 2,827 | Mapped typos, abbreviations, and casing variants to canonical labels |
| 4 | Currency & Numeric Parsing | 1,547 | Stripped currency symbols/commas ($, USD) and cast to float64 |
| 5 | Multi-Format Date Standardization | 5,686 | Standardized ISO, DD/MM/YYYY, Mon DD YYYY, and YYYY.MM.DD formats |
| 6 | Deduplication | 203 | Removed exact & normalized-ID duplicate records (keep='first') |
| 7 | Validation Gate & Quarantine | 67 | Isolated rows with missing Order ID or corrupt/out-of-range dates |
| 8 | Missing & Invalid Value Imputation | 861 | Applied reference SKU lookup, median numeric imputation & mode fill |
| 9 | Outlier Control & Metric Reconciliation | 0 | Capped unit_price > Q3 + 3.0*IQR and recomputed clean_net_total |