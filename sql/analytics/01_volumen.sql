-- title: Volumen de operaciones
-- question: ¿Cuántas operaciones e importe hay en cada periodo y cuál es el ritmo diario?
SELECT
    split AS "Periodo",
    count(*) AS "Días",
    sum(transactions) AS "Operaciones",
    sum(amount)::numeric(15, 0) AS "Importe",
    round(avg(transactions)) AS "Operaciones por día",
    min(transactions) AS "Día de menos volumen",
    max(transactions) AS "Día de más volumen"
FROM marts.agg_daily
GROUP BY split
ORDER BY min(day_number);
