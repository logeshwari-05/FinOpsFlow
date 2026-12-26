# FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine

Analysis of one month (September 2024) of multi-cloud billing data: cost drivers, allocation, anomaly detection and unit economics.

## Run
```
pip install -r requirements.txt
python src/clean.py     # raw file -> star schema CSVs + SQLite database
python src/analyze.py   # SQL analysis, anomalies, evaluation, charts
```
Then follow `powerbi/BUILD_GUIDE.md`.

## Pipeline
raw FOCUS CSV -> `clean.py` -> star schema (CSV, SQLite) -> `sql/analysis.sql` + `analyze.py` -> outputs, charts -> Power BI

## Data source
FOCUS Sample Data, FinOps Foundation, anonymised billing data, licensed CC BY 4.0.
https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data
File: `FOCUS-1.0/focus_sample_100000.csv.gz`. This project cleans and reshapes it.

## Data dictionary (fact_cost)
| Column | Meaning |
|---|---|
| line_id | Source row id |
| charge_date | Day the charge applies to |
| service_key, account_key, tags_key | Links to dimension tables |
| region | Cloud region name |
| charge_category | Usage, Credit, Adjustment, Tax, Purchase |
| pricing_category | Standard, Committed, Dynamic, Other, Unknown |
| billed_cost | Invoiced amount in USD (main measure) |
| effective_cost | Amortised cost; appears rounded in this sample, so not used |
| list_cost | Cost at public list price |
| consumed_quantity, consumed_unit | Usage volume and unit |
| resource_id | Cloud resource identifier |
| is_repeat_line | 1 if identical to an earlier row apart from id (kept) |

## Cleaning rules
See `src/clean.py`; counts are in `outputs/data_quality.csv`.

## Anomaly method
Per sub-account and service, a day is flagged when cost exceeds the previous 7-day median by more than 3.5 robust deviations (MAD based, with a minimum spread) and by at least 2 USD.

## Limitations
- One month of a sample: no seasonality or forecasting, and totals are not a full bill.
- Order volumes in the unit economics are SIMULATED; billing data has no business metrics.
- Anomalies are statistical flags, not confirmed incidents.
- The evaluation uses artificial spikes on only 4 series with enough regular activity.
