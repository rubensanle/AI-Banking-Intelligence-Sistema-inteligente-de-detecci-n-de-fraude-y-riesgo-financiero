-- title: Distribución horaria
-- question: ¿A qué horas se concentran las operaciones y a cuáles el riesgo?
-- note: Hora según el reloj del dataset. La zona horaria no se conoce.
SELECT
    category::integer AS "Hora",
    transactions AS "Operaciones",
    round(100.0 * transactions / sum(transactions) OVER (), 2) AS "Parte del volumen (%)",
    round(100 * fraud_rate, 2) AS "Tasa (%)",
    round(100.0 * frauds / sum(frauds) OVER (), 2) AS "Parte del fraude (%)"
FROM marts.agg_segments
WHERE segment = 'hour of day'
ORDER BY category;
