-- title: Evolución semanal del fraude
-- question: ¿Cómo cambia la tasa de una semana a otra?
-- note: La media móvil pondera por operaciones. Se excluye la última semana, que está incompleta.
WITH weekly AS (
    SELECT
        week_number,
        sum(transactions) AS transactions,
        sum(frauds) AS frauds,
        sum(fraud_amount) AS fraud_amount
    FROM marts.agg_daily
    WHERE split = 'train'
    GROUP BY week_number
    HAVING count(*) >= 6 -- The first week starts on day 1 and has six days.
)

SELECT
    week_number AS "Semana",
    transactions AS "Operaciones",
    round(100.0 * frauds / transactions, 2) AS "Tasa (%)",
    round(100.0 * frauds / transactions - lag(100.0 * frauds / transactions) OVER ordered, 2)
        AS "Cambio (puntos)",
    round(100.0 * sum(frauds) OVER last_four / sum(transactions) OVER last_four, 2)
        AS "Media móvil de 4 semanas (%)",
    fraud_amount::numeric(15, 0) AS "Importe defraudado"
FROM weekly
WINDOW
    ordered AS (ORDER BY week_number),
    last_four AS (ORDER BY week_number ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
ORDER BY week_number;
