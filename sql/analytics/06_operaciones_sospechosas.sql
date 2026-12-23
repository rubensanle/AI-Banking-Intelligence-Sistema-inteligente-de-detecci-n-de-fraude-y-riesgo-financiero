-- title: Distribución de las operaciones sospechosas
-- question: ¿Aumenta el fraude cuando una operación cumple más reglas a la vez?
-- note: Una operación es sospechosa si cumple al menos una regla de alerta.
WITH scored AS (
    SELECT
        amount,
        is_fraud,
        rule_high_amount::integer + rule_velocity::integer + rule_new_client::integer
        + rule_missing_address::integer AS rules_met
    FROM marts.fct_transactions
    WHERE is_fraud IS NOT NULL
)

SELECT
    rules_met AS "Reglas cumplidas",
    count(*) AS "Operaciones",
    round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS "Parte del total (%)",
    count(*) FILTER (WHERE is_fraud) AS "Fraudes",
    round(100 * avg(is_fraud::integer), 2) AS "Tasa (%)",
    round(avg(amount), 2) AS "Importe medio"
FROM scored
GROUP BY rules_met
ORDER BY rules_met;
