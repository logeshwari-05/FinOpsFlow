# FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine

Cleans multi-cloud billing data in the FOCUS 1.0 format, allocates cost to owners, computes unit rates,
flags daily cost anomalies and prepares a Power BI model.

## Run
    pip install -r requirements.txt
    python pipeline.py

## Files
All files are in one folder.
- `pipeline.py`: the whole pipeline
- `analysis.sql`: six analysis queries (SQLite)
- `focus_sample_100000.csv.gz`: source data (licence in `DATA_LICENSE.md`)
- `measures.dax`, `theme.json`, `BUILD_DASHBOARD.md`: Power BI
- `.csv`, `.json`, `.txt`, `.png`: results and charts
- `.docx`, `.pptx`: report, documentation and presentation

## Data
FinOps Foundation FOCUS Sample Data (anonymized), CC BY 4.0:
https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data
Changes made: filtered to September 2024, cleaned text casing, filled a few missing costs, harmonised tag keys.

`business_metrics_SIMULATED.csv` is randomly generated (seed 42). It is not real business data.
