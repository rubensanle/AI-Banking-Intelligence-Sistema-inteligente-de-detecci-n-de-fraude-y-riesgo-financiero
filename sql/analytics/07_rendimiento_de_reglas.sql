-- title: Rendimiento de las reglas de alerta
-- question: ¿Cuánto fraude detecta cada regla y cuántas alertas exige?
-- note: Es la referencia que deberá superar el modelo de la FASE 4. Una operación puede cumplir varias reglas.
SELECT
    rule AS "Regla",
    alerts AS "Alertas",
    round(100 * alert_rate, 2) AS "Operaciones alertadas (%)",
    round(100 * "precision", 2) AS "Precisión (%)",
    round(100 * recall, 2) AS "Fraudes detectados (%)",
    round(100 * amount_recall, 2) AS "Importe detectado (%)"
FROM marts.agg_rules
ORDER BY rule = 'any rule', "precision" DESC;
