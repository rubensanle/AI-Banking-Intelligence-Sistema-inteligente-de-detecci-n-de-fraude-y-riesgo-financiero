-- title: Categorías con más riesgo
-- question: ¿Qué categorías tienen más fraude que la media, y cuánto fraude reúnen?
-- note: Se excluyen las categorías con menos de 1.000 operaciones, por su incertidumbre, y las desconocidas. Los segmentos se solapan, así que sus partes no se suman.
WITH ranked AS (
    SELECT
        *,
        100.0 * frauds / sum(frauds) OVER (PARTITION BY segment) AS fraud_share
    FROM marts.agg_segments
    WHERE segment <> 'hour of day'
)

SELECT
    segment AS "Segmento",
    category AS "Categoría",
    transactions AS "Operaciones",
    round(100 * fraud_rate, 2) AS "Tasa (%)",
    round(lift, 2) AS "Veces la media",
    round(fraud_share, 1) AS "Parte del fraude (%)"
FROM ranked
WHERE transactions >= 1000 AND category <> 'unknown' AND lift > 1
ORDER BY lift DESC;
