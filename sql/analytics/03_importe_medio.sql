-- title: Importe medio y mediano
-- question: ¿Son distintos los importes de las operaciones fraudulentas?
-- note: La mediana y el percentil 95 resisten mejor que la media los importes extremos.
SELECT
    product_code AS "Producto",
    CASE WHEN is_fraud THEN 'Fraude' ELSE 'Legítima' END AS "Clase",
    count(*) AS "Operaciones",
    round(avg(amount), 2) AS "Media",
    round((percentile_cont(0.5) WITHIN GROUP (ORDER BY amount))::numeric, 2) AS "Mediana",
    round((percentile_cont(0.95) WITHIN GROUP (ORDER BY amount))::numeric, 2) AS "Percentil 95"
FROM marts.fct_transactions
WHERE is_fraud IS NOT NULL
GROUP BY product_code, is_fraud
ORDER BY product_code, is_fraud;
