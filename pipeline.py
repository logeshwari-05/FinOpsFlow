"""FinOpsFlow: clean FOCUS billing data, compute unit economics, detect anomalies.
Keep all files in one folder, then run:  python pipeline.py"""
import json, sqlite3, re
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "focus_sample_100000.csv.gz"
PRO = OUT = CHARTS = ROOT
COSTS = ["BilledCost", "EffectiveCost", "ListCost", "ContractedCost"]

def clean():
    df = pd.read_csv(RAW, low_memory=False)
    q = {"raw_rows": len(df)}
    case_fix = 0
    for c in ["ChargeCategory", "PricingCategory"]:
        new = df[c].str.strip().str.capitalize()
        case_fix += int((df[c].notna() & (df[c] != new)).sum()); df[c] = new
    q["inconsistent_case_fixed"] = case_fix
    for c in ["ChargePeriodStart", "BillingPeriodStart"]:
        df[c] = pd.to_datetime(df[c])
    keep = (df.ChargePeriodStart >= "2024-09-01") & (df.ChargePeriodStart < "2024-10-01")
    q["rows_outside_sep_2024_removed"] = int((~keep).sum())
    df = df[keep].copy()
    q["missing_contracted_cost_filled"] = int(df.ContractedCost.isna().sum())
    q["missing_list_cost_filled"] = int(df.ListCost.isna().sum())
    df["ContractedCost"] = df.ContractedCost.fillna(df.EffectiveCost)
    df["ListCost"] = df.ListCost.fillna(df.ContractedCost)

    def tags(s):
        try: return {k.strip().lower(): v for k, v in json.loads(s).items()}
        except (TypeError, ValueError, AttributeError): return {}
    t = df.Tags.map(tags)
    # Providers name the same tag differently (Microsoft uses env/org/project).
    before = (df.ChargeCategory == "Usage") & t.map(lambda d: not d.get("business_unit"))
    q["untagged_usage_cost_before_key_mapping"] = round(float(df.loc[before, "EffectiveCost"].sum()), 2)
    for key, alias in [("business_unit","org"), ("application","project"), ("environment","env")]:
        df[key] = t.map(lambda d: str(d.get(key) or d.get(alias) or "Untagged"))
    df["environment"] = df.environment.str.lower().replace({"untagged": "Untagged", "devtest": "dev", "development": "dev", "production": "prod"})
    df.loc[~df.environment.isin(["dev","prod","test","Untagged"]), "environment"] = "Other"
    df["date"] = df.ChargePeriodStart.dt.strftime("%Y-%m-%d")
    df["is_tagged"] = (df.business_unit != "Untagged").astype(int)
    q["clean_rows"] = len(df)
    cols = ["date","ProviderName","SubAccountName","ServiceCategory","ServiceName","RegionName",
            "ChargeCategory","PricingCategory","business_unit","application","environment",
            "is_tagged","ResourceId","ConsumedUnit","ConsumedQuantity"] + COSTS
    df = df[cols]
    df.to_csv(PRO / "billing_clean.csv", index=False)
    return df, q

def star_schema(df):
    """Fact table plus dimensions for Power BI."""
    fact = df.copy()
    def dim(cols, key, name):
        d = df[cols].fillna("Unknown").drop_duplicates().sort_values(cols).reset_index(drop=True)
        d.insert(0, key, range(1, len(d) + 1))
        d.to_csv(PRO / f"{name}.csv", index=False)
        nonlocal fact
        fact[cols] = fact[cols].fillna("Unknown")
        fact = fact.merge(d, on=cols, how="left", validate="m:1").drop(columns=cols)
    dim(["ProviderName","ServiceCategory","ServiceName"], "service_key", "dim_service")
    dim(["business_unit","application","environment"], "owner_key", "dim_owner")
    dates = pd.DataFrame({"date": pd.date_range("2024-09-01", "2024-09-30")})
    dates["day_name"] = dates.date.dt.day_name()
    dates["week_of_month"] = (dates.date.dt.day - 1)//7 + 1
    dates["is_weekend"] = (dates.date.dt.dayofweek >= 5).astype(int)
    dates.to_csv(PRO / "dim_date.csv", index=False)
    fact.drop(columns=["ResourceId"]).to_csv(PRO / "fact_cost.csv", index=False)

def usage_only(df):
    """Spend before credits, adjustments, tax and purchases."""
    return df[df.ChargeCategory == "Usage"]

def unit_economics(df):
    u = df[(df.ChargeCategory == "Usage") & (df.ConsumedQuantity > 0)]
    rates = (u.groupby(["ProviderName","ServiceName","ConsumedUnit"], as_index=False)
               [["EffectiveCost","ListCost","ConsumedQuantity"]].sum())
    rates["effective_cost_per_unit"] = rates.EffectiveCost / rates.ConsumedQuantity
    rates.sort_values("EffectiveCost", ascending=False).to_csv(OUT / "unit_rates.csv", index=False)
    # SIMULATED business driver: billing data holds no transaction counts.
    days = pd.date_range("2024-09-01", "2024-09-30")
    rng = np.random.default_rng(42)
    tx = np.where(days.dayofweek < 5, 50000, 32000) * rng.normal(1, .06, len(days))
    bm = pd.DataFrame({"date": days.strftime("%Y-%m-%d"), "transactions": tx.round().astype(int)})
    bm.to_csv(PRO / "business_metrics_SIMULATED.csv", index=False)
    daily = usage_only(df).groupby("date", as_index=False).EffectiveCost.sum().merge(bm, how="right", on="date").fillna(0)
    daily["cost_per_1000_tx"] = daily.EffectiveCost / daily.transactions * 1000
    daily.to_csv(OUT / "daily_unit_economics.csv", index=False)
    return daily

def flag(series, window=7, z=3.5, min_jump=5.0):
    """Robust z-score against the previous `window` days (median and MAD)."""
    out = []
    v = series.to_numpy(float)
    for i in range(window, len(v)):
        h = v[i-window:i]; med = np.median(h)
        mad = max(np.median(np.abs(h - med)) * 1.4826, 0.05 * abs(med), 1.0)
        score = (v[i] - med) / mad
        if score > z and v[i] - med > min_jump:
            out.append((series.index[i], v[i], med, score))
    return out

def anomalies(df):
    piv = usage_only(df).pivot_table(index="date", columns="ServiceName", values="EffectiveCost", aggfunc="sum", fill_value=0)
    piv = piv.reindex(pd.date_range("2024-09-01","2024-09-30").strftime("%Y-%m-%d"), fill_value=0)
    rows = [(s, d, a, e, sc) for s in piv for d, a, e, sc in flag(piv[s])]
    res = pd.DataFrame(rows, columns=["service","date","actual_cost","expected_cost","robust_z"])
    res["excess_cost"] = res.actual_cost - res.expected_cost
    res.sort_values("excess_cost", ascending=False).to_csv(OUT / "anomalies.csv", index=False)
    return piv, res

def evaluate(piv, trials=500, seed=7):
    """No labelled anomalies exist, so inject known spikes and measure detection."""
    rng = np.random.default_rng(seed)
    active = [s for s in piv if (piv[s] > 0).sum() >= 15 and piv[s].sum() >= 5]
    rows = []
    for z in (2.5, 3.5, 5.0):
        rng = np.random.default_rng(seed)
        tp = fp = fn = 0
        for _ in range(trials):
            s = active[rng.integers(len(active))]; i = int(rng.integers(7, 30))
            x = piv[s].copy(); day = x.index[i]
            base = {d for d, *_ in flag(x, z=z)}
            x.iloc[i] += max(np.median(x.iloc[i-7:i]) * rng.uniform(2, 4), rng.uniform(5, 20))
            found = {d for d, *_ in flag(x, z=z)}
            tp += day in found; fn += day not in found; fp += len(found - base - {day})
        p, r = tp/(tp+fp) if tp+fp else 0, tp/(tp+fn)
        rows.append({"z_threshold": z, "precision_on_injected": round(p,3), "recall": round(r,3),
                     "f1": round(2*p*r/(p+r),3) if p+r else 0, "trials": trials, "services_tested": len(active)})
    pd.DataFrame(rows).to_csv(OUT / "model_evaluation.csv", index=False)
    return rows

def forecast_eval(df):
    d = usage_only(df).groupby("date").EffectiveCost.sum().reindex(
        pd.date_range("2024-09-01","2024-09-30").strftime("%Y-%m-%d"), fill_value=0).to_numpy()
    train, test = d[:23], d[23:]
    m, c = np.polyfit(np.arange(23), train, 1)
    preds = {"7-day average": np.repeat(train[-7:].mean(), 7),
             "Same day last week": train[-7:],
             "Linear trend": m*np.arange(23,30)+c}
    rows = [{"method": k, "MAE_usd": round(float(np.abs(test-v).mean()),2),
             "WAPE_pct": round(float(np.abs(test-v).sum()/test.sum()*100),1)} for k,v in preds.items()]
    pd.DataFrame(rows).to_csv(OUT / "forecast_evaluation.csv", index=False)
    return rows

def charts(df, daily, res):
    df = usage_only(df)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
    def bar(s, title, name):
        fig, ax = plt.subplots(figsize=(8, 4.2))
        s = s.sort_values(); ax.barh(s.index, s.values, color="#1f6f8b")
        ax.set_title(title); ax.set_xlabel("Effective cost (USD)")
        fig.tight_layout(); fig.savefig(CHARTS / name, dpi=150); plt.close(fig)
    g = lambda c: df.groupby(c).EffectiveCost.sum()
    bar(g("ProviderName"), "Cost by provider", "provider.png")
    bar(g("ServiceName").nlargest(10), "Top 10 services", "services.png")
    bar(g("business_unit").nlargest(10), "Top 10 business units (incl. Untagged)", "business_units.png")
    bar(g("environment"), "Cost by environment", "environment.png")
    for col, title, name in [("EffectiveCost","Daily usage cost (USD, before credits)","daily_cost.png"),
                             ("cost_per_1000_tx","Cost per 1,000 transactions, USD (SIMULATED volume)","unit_cost.png")]:
        fig, ax = plt.subplots(figsize=(8, 3.8))
        ax.plot(range(1,31), daily[col], marker="o", ms=4, color="#1f6f8b")
        ax.set_title(title); ax.set_xlabel("Day of September 2024"); ax.set_ylim(bottom=min(0, daily[col].min()))
        fig.tight_layout(); fig.savefig(CHARTS / name, dpi=150); plt.close(fig)

def main():
    df, q = clean()
    star_schema(df)
    daily = unit_economics(df)
    piv, res = anomalies(df)
    ev, fc = evaluate(piv), forecast_eval(df)
    charts(df, daily, res)
    con = sqlite3.connect(PRO / "finopsflow.db")
    df.to_sql("billing", con, if_exists="replace", index=False)
    sql = (ROOT / "analysis.sql").read_text()
    (OUT / "sql_results.txt").write_text("\n\n".join(
        s.strip() + "\n\n" + pd.read_sql(s, con).to_string(index=False)
        for s in sql.split(";") if s.strip()))
    con.close()
    net = df.EffectiveCost.sum()
    u = usage_only(df)
    total = u.EffectiveCost.sum()
    g = lambda c: u.groupby(c).EffectiveCost.sum().sort_values(ascending=False).round(2)
    untag = u.loc[u.is_tagged == 0, "EffectiveCost"].sum()
    summary = {"quality": q, "usage_cost": round(total,2), "net_effective_cost": round(net,2), "billed_cost": round(df.BilledCost.sum(),2),
        "usage_list_cost": round(u.ListCost.sum(),2), "list_minus_effective": round(u.ListCost.sum()-total,2),
        "untagged_cost": round(untag,2), "untagged_pct": round(untag/total*100,1),
        "tagged_rows_pct": round(df.is_tagged.mean()*100,1),
        "providers": g("ProviderName").to_dict(), "top_services": g("ServiceName").head(5).to_dict(),
        "top_categories": g("ServiceCategory").head(5).to_dict(),
        "environments": g("environment").to_dict(), "top_business_units": g("business_unit").head(5).to_dict(),
        "charge_categories": df.groupby("ChargeCategory").EffectiveCost.sum().round(2).to_dict(),
        "credits_by_provider": df[df.ChargeCategory=="Credit"].groupby("ProviderName").EffectiveCost.sum().round(2).to_dict(),
        "anomaly_count": len(res), "top_anomalies": res.nlargest(5,"excess_cost").round(2).to_dict("records"),
        "model_eval": ev, "forecast_eval": fc,
        "daily_min": round(daily.EffectiveCost.min(),2), "daily_max": round(daily.EffectiveCost.max(),2)}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
