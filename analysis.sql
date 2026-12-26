-- 1. Spend by provider
SELECT ProviderName, ROUND(SUM(EffectiveCost),2) AS cost, ROUND(SUM(ListCost),2) AS list_cost
FROM billing WHERE ChargeCategory='Usage' GROUP BY ProviderName ORDER BY cost DESC;
-- 2. Top 10 services
SELECT ProviderName, ServiceName, ROUND(SUM(EffectiveCost),2) AS cost
FROM billing WHERE ChargeCategory='Usage' GROUP BY ProviderName, ServiceName ORDER BY cost DESC LIMIT 10;
-- 3. Allocation: business unit share
SELECT business_unit, ROUND(SUM(EffectiveCost),2) AS cost,
 ROUND(100.0*SUM(EffectiveCost)/(SELECT SUM(EffectiveCost) FROM billing WHERE ChargeCategory='Usage'),1) AS pct
FROM billing WHERE ChargeCategory='Usage' GROUP BY business_unit ORDER BY cost DESC LIMIT 10;
-- 4. Tagging gap by provider
SELECT ProviderName,
 ROUND(SUM(CASE WHEN is_tagged=0 THEN EffectiveCost ELSE 0 END),2) AS untagged_cost,
 ROUND(100.0*SUM(is_tagged)/COUNT(*),1) AS tagged_rows_pct
FROM billing WHERE ChargeCategory='Usage' GROUP BY ProviderName;
-- 5. Daily cost with 7-day moving average
WITH d AS (SELECT date, SUM(EffectiveCost) AS cost FROM billing WHERE ChargeCategory='Usage' GROUP BY date)
SELECT date, ROUND(cost,2) AS cost,
 ROUND(AVG(cost) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),2) AS moving_avg_7d
FROM d ORDER BY date;
-- 6. Charge category mix (usage, credits, adjustments, tax)
SELECT ChargeCategory, COUNT(*) AS line_items, ROUND(SUM(EffectiveCost),2) AS cost
FROM billing GROUP BY ChargeCategory ORDER BY cost DESC;
