-- title: Reglas de alerta y producto
-- question: ¿Mide cada regla algo propio o coincide con un producto?
-- note: Parte de las operaciones de cada producto que cumple cada regla. Si una regla marca casi todo un producto y casi nada del resto, equivale a ese producto.
SELECT
    product_code AS "Producto",
    count(*) AS "Operaciones",
    round(100 * avg(rule_missing_address::integer), 1) AS "Sin dirección (%)",
    round(100 * avg(rule_velocity::integer), 1) AS "Velocidad (%)",
    round(100 * avg(rule_new_client::integer), 1) AS "Cliente nuevo (%)",
    round(100 * avg(rule_high_amount::integer), 1) AS "Importe alto (%)"
FROM marts.fct_transactions
WHERE is_fraud IS NOT NULL
GROUP BY product_code
ORDER BY count(*) DESC;
