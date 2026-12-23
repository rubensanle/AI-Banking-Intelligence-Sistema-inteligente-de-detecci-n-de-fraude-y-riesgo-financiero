-- title: Tasa de fraude por producto
-- question: ¿Qué parte de las operaciones y del dinero es fraude, en total y por producto?
-- note: Solo operaciones etiquetadas. El total sale de la misma consulta, con ROLLUP.
SELECT
    coalesce(product_code, 'Total') AS "Producto",
    count(*) AS "Operaciones",
    count(*) FILTER (WHERE is_fraud) AS "Fraudes",
    round(100 * avg(is_fraud::integer), 2) AS "Tasa (%)",
    round(100 * sum(amount) FILTER (WHERE is_fraud) / sum(amount), 2) AS "Tasa por importe (%)",
    (sum(amount) FILTER (WHERE is_fraud))::numeric(15, 0) AS "Importe defraudado"
FROM marts.fct_transactions
WHERE is_fraud IS NOT NULL
GROUP BY ROLLUP (product_code)
ORDER BY grouping(product_code) DESC, count(*) DESC;
