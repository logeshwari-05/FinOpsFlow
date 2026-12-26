# Build the Power BI dashboard (Power BI Desktop, Windows)

## 1. Load data
Get data > Text/CSV. Load these from the project folder (run `python pipeline.py` first):
`fact_cost`, `dim_service`, `dim_owner`, `dim_date`, `business_metrics_SIMULATED`.
In Power Query set every `date` column to Date and every cost column to Decimal number. Close & Apply.

## 2. Relationships (Model view, all many-to-one, single direction)
| From | To |
|---|---|
| fact_cost[service_key] | dim_service[service_key] |
| fact_cost[owner_key] | dim_owner[owner_key] |
| fact_cost[date] | dim_date[date] |
| business_metrics_SIMULATED[date] | dim_date[date] (one-to-one is fine) |

Mark `dim_date` as the date table.

## 3. Measures and theme
Modeling > New measure: paste each line of `measures.dax`. Format `Untagged %` as percentage.
View > Themes > Browse > `theme.json`.

## 4. Pages
**1. Executive overview**: cards for Usage Cost, Credits, Net Cost, Untagged %. Line: dim_date[date] x Usage Cost. Bar: ProviderName x Usage Cost.

**2. Allocation**: bar: business_unit x Usage Cost (Top N = 10). Donut: environment x Usage Cost. Matrix: business_unit > application with Usage Cost. Card: Untagged Cost.

**3. Unit economics**: line: date x Cost per 1000 Tx (Simulated). Table: ServiceName, ConsumedUnit, sum ConsumedQuantity, Usage Cost. Title the line chart "SIMULATED transaction volume".

**4. Anomalies**: import `anomalies.csv`. Table: date, service, actual_cost, expected_cost, excess_cost, sorted by excess_cost.

Add a slicer for ProviderName on each page. Save as `FinOpsFlow.pbix` and export screenshots for your report.
