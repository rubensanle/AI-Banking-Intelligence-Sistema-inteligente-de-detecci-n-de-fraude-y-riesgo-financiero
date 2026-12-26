# Diccionario del almacén analítico

> Generado con `uv run bankguard warehouse-report`. No editar a mano.

Tablas de la capa `marts`, la única visible para BI y los servicios.

## agg_capacities

Resultado de revisar un número fijo de operaciones al día.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `period` | text | Periodo: period_2, period_3, validation o test. |
| `daily_capacity` | integer | Revisiones al día. |
| `transactions` | integer | Operaciones evaluadas. |
| `alerts` | integer | Operaciones con alerta. |
| `true_positives` | integer | Alertas que son fraude. |
| `false_positives` | integer | Alertas que no lo son. |
| `false_negatives` | integer | Fraudes sin alerta. |
| `true_negatives` | integer | Operaciones legítimas sin alerta. |
| `alerts_per_day` | numeric(8,1) | Media de alertas al día. |
| `precision` | numeric(7,6) | Alertas que son fraude. Vacía si no hay alertas. |
| `recall` | numeric(7,6) | Fraudes con alerta. |
| `false_positive_rate` | numeric(7,6) | Operaciones legítimas con alerta. |
| `amount_recall` | numeric(7,6) | Parte del importe defraudado que tiene alerta. |

## agg_daily

Actividad y fraude por día.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `day_number` | integer | Día relativo. |
| `week_number` | integer | Semana relativa. |
| `split` | text | Periodo del dataset. |
| `transactions` | integer | Número de operaciones. |
| `amount` | numeric(15,3) | Importe total. |
| `frauds` | integer | Operaciones etiquetadas como fraude. Vacío si no hay etiquetas. |
| `fraud_amount` | numeric(15,3) | Importe de las operaciones fraudulentas. Vacío si no hay etiquetas. |
| `fraud_rate` | numeric(7,6) | Fraudes entre operaciones etiquetadas. Vacía si no hay etiquetas. |
| `suspicious` | integer | Operaciones que cumplen al menos una regla. |

## agg_model_weeks

Evolución semanal del modelo con 100 revisiones diarias.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `week_number` | integer | Semana relativa. |
| `period` | text | Periodo: period_2, period_3, validation o test. |
| `transactions` | integer | Operaciones evaluadas. |
| `alerts` | integer | Operaciones con alerta. |
| `true_positives` | integer | Alertas que son fraude. |
| `false_positives` | integer | Alertas que no lo son. |
| `false_negatives` | integer | Fraudes sin alerta. |
| `true_negatives` | integer | Operaciones legítimas sin alerta. |
| `alerts_per_day` | numeric(8,1) | Media de alertas al día. |
| `precision` | numeric(7,6) | Alertas que son fraude. Vacía si no hay alertas. |
| `recall` | numeric(7,6) | Fraudes con alerta. |
| `false_positive_rate` | numeric(7,6) | Operaciones legítimas con alerta. |
| `amount_recall` | numeric(7,6) | Parte del importe defraudado que tiene alerta. |
| `mean_probability` | numeric(7,6) | Probabilidad media predicha. |
| `fraud_rate` | numeric(7,6) | Tasa real de fraude. |
| `pr_auc` | numeric(7,6) | Calidad del orden en la semana. |
| `psi` | numeric(8,6) | Cambio de la distribución de la probabilidad respecto a validación. |

## agg_rules

Rendimiento de las reglas de alerta, solo con operaciones etiquetadas. Referencia para el futuro modelo.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `rule` | text | Regla de alerta. |
| `alerts` | integer | Operaciones que cumplen la regla. |
| `frauds_caught` | integer | Alertas que eran fraude. |
| `fraud_amount_caught` | numeric(15,3) | Importe de esos fraudes. |
| `alert_rate` | numeric(7,6) | Alertas entre operaciones. |
| `precision` | numeric(7,6) | Fraudes detectados entre alertas. |
| `recall` | numeric(7,6) | Fraudes detectados entre todos los fraudes. |
| `amount_recall` | numeric(7,6) | Importe de fraude detectado entre el total defraudado. |

## agg_segments

Fraude por categoría, solo con operaciones etiquetadas. Cada segmento las cubre todas.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `segment` | text | Criterio del desglose. |
| `category` | text | Valor del segmento. |
| `transactions` | integer | Número de operaciones. |
| `amount` | numeric(15,3) | Importe total. |
| `frauds` | integer | Operaciones etiquetadas como fraude. Vacío si no hay etiquetas. |
| `fraud_amount` | numeric(15,3) | Importe de las operaciones fraudulentas. Vacío si no hay etiquetas. |
| `fraud_rate` | numeric(7,6) | Fraudes entre operaciones etiquetadas. Vacía si no hay etiquetas. |
| `lift` | numeric(8,3) | Tasa de fraude dividida entre la tasa global. |

## agg_thresholds

Resultado de cada umbral de probabilidad, del 1 % al 99 %.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `period` | text | Periodo: period_2, period_3, validation o test. |
| `threshold` | numeric(4,2) | Probabilidad desde la que hay alerta. |
| `transactions` | integer | Operaciones evaluadas. |
| `alerts` | integer | Operaciones con alerta. |
| `true_positives` | integer | Alertas que son fraude. |
| `false_positives` | integer | Alertas que no lo son. |
| `false_negatives` | integer | Fraudes sin alerta. |
| `true_negatives` | integer | Operaciones legítimas sin alerta. |
| `alerts_per_day` | numeric(8,1) | Media de alertas al día. |
| `precision` | numeric(7,6) | Alertas que son fraude. Vacía si no hay alertas. |
| `recall` | numeric(7,6) | Fraudes con alerta. |
| `false_positive_rate` | numeric(7,6) | Operaciones legítimas con alerta. |
| `amount_recall` | numeric(7,6) | Parte del importe defraudado que tiene alerta. |

## dim_card

Red y tipo de la tarjeta.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `card_key` | text | Red y tipo. |
| `card_network` | text | Red de la tarjeta. |
| `card_type` | text | Débito, crédito, charge card o desconocido. |

## dim_day

Calendario relativo. Las fechas reales no se publican y no se inventan.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `day_number` | integer | Días desde la fecha de referencia, desconocida. |
| `week_number` | integer | Bloques de siete días desde la misma referencia. |
| `day_of_week` | integer | Posición dentro del bloque, de 0 a 6. No se sabe cuál es el lunes. |
| `split` | text | Periodo: train (con etiqueta), test (sin etiqueta) o gap (sin datos). |

## dim_device

Dispositivo, sistema operativo y navegador. Desconocido si no hay datos de identidad.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `device_key` | text | Tipo, sistema y navegador. |
| `device_type` | text | Ordenador, móvil o desconocido. |
| `os_family` | text | Sistema operativo, sin versión. |
| `browser_family` | text | Navegador, sin versión. |

## dim_email_domain

Dominios de email y empresa a la que pertenecen.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `email_domain` | text | Dominio. Desconocido si falta. |
| `provider` | text | Empresa. Other si no es un gran proveedor. |

## dim_feature

Variables que usa el modelo.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `feature` | text | Nombre técnico. |
| `label` | text | Nombre para mostrar. |
| `description` | text | Qué mide. |
| `feature_group` | text | Grupo. |
| `interpretable` | boolean | Falso si su significado no es público. |
| `weight` | numeric(7,6) | Parte del tamaño medio de las contribuciones en el periodo de prueba. |

## dim_period

Periodos en los que se ha evaluado el modelo y calidad en cada uno.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `period` | text | Periodo: period_2, period_3, validation o test. |
| `period_order` | integer | Orden cronológico. |
| `period_name` | text | Nombre para mostrar. |
| `use` | text | Para qué se usó. |
| `first_day` | integer | Primer día. |
| `last_day` | integer | Último día. |
| `pr_auc` | numeric(7,6) | Calidad del orden: 1 es perfecto y el azar equivale a la tasa de fraude. |
| `pr_auc_low` | numeric(7,6) | Límite inferior del intervalo del 95 %. |
| `pr_auc_high` | numeric(7,6) | Límite superior del intervalo del 95 %. |
| `roc_auc` | numeric(7,6) | Probabilidad de que un fraude puntúe más que una operación legítima. |
| `brier` | numeric(7,6) | Error cuadrático medio de la probabilidad. |

## dim_risk

Niveles de riesgo y qué se hace en cada uno.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `risk_level` | text | Nivel de riesgo. |
| `risk_order` | integer | Orden, de mayor a menor riesgo. |
| `minimum_probability` | numeric(4,3) | Probabilidad desde la que se aplica. |
| `action` | text | Actuación propuesta. |

## dim_scenario

Costes supuestos. No proceden de los datos.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `scenario` | text | Escenario. |
| `scenario_name` | text | Nombre para mostrar. |
| `review_cost` | numeric(10,2) | Coste de revisar una alerta, en USD. |
| `false_alarm_cost` | numeric(10,2) | Coste de una falsa alarma, en USD. |
| `fraud_fee` | numeric(10,2) | Coste fijo de cada fraude, en USD. |
| `recovered_share` | numeric(4,3) | Parte de la pérdida que evita la revisión. |

## fct_reasons

Las cinco variables que más pesan en las 400 operaciones diarias de mayor riesgo del periodo de prueba.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `transaction_id` | integer | Operación. |
| `position` | integer | Orden de importancia. |
| `feature` | text | Variable. |
| `label` | text | Nombre para mostrar. |
| `feature_group` | text | Grupo de la variable. |
| `interpretable` | boolean | Falso si su significado no es público. |
| `value` | text | Valor en la operación. Vacío si falta. |
| `contribution` | numeric(8,4) | Cuánto sube (positivo) o baja el riesgo, en log-odds. |

## fct_scores

Una fila por operación evaluada con un modelo que no la había visto.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `transaction_id` | integer | Operación. |
| `period` | text | Periodo: period_2, period_3, validation o test. |
| `day_number` | integer | Día relativo. |
| `amount` | numeric(12,3) | Importe. |
| `is_fraud` | boolean | Etiqueta del dataset. |
| `probability` | double precision | Probabilidad calibrada de fraude. |
| `risk_level` | text | Nivel de riesgo. |
| `daily_rank` | integer | Puesto por riesgo dentro del día. El 1 es el mayor. |
| `is_alert` | boolean | Entra en las 100 revisiones diarias. |
| `simulated_status` | text | Estado de revisión simulado: nadie ha revisado estas operaciones. |
| `main_reasons` | text | Las tres razones principales. Vacío fuera de las explicadas. |

## fct_transactions

Una fila por operación. Es la única fuente de todos los agregados.

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `transaction_id` | integer | Identificador en el dataset. |
| `split` | text | Periodo: train (con etiqueta) o test (sin etiqueta). |
| `day_number` | integer | Día relativo. |
| `hour_of_day` | integer | Hora según el reloj del dataset. Zona horaria desconocida. |
| `event_second` | integer | Segundos desde la referencia. Da el orden de las operaciones. |
| `entity_key` | text | Cliente aproximado: una hipótesis, no un identificador real. Vacío si no se puede deducir. |
| `card_id` | integer | Código anónimo de tarjeta (card1). Varios clientes pueden compartirlo. |
| `product_code` | text | Código de producto, sin significado publicado. |
| `card_key` | text | Red y tipo de la tarjeta. |
| `device_key` | text | Dispositivo utilizado. |
| `purchaser_email_domain` | text | Dominio del comprador. |
| `recipient_email_domain` | text | Dominio del destinatario. |
| `has_identity` | boolean | Indica si hay datos del dispositivo. |
| `amount` | numeric(12,3) | Importe de la operación. |
| `is_fraud` | boolean | Etiqueta del dataset. Vacía en el periodo de test. |
| `rule_high_amount` | boolean | Importe de 500 o más. |
| `rule_velocity` | boolean | Al menos dos operaciones de la misma entidad en la hora anterior. |
| `rule_new_client` | boolean | Primer día del cliente e importe de 200 o más. |
| `rule_missing_address` | boolean | Operación sin código de dirección. |
| `is_suspicious` | boolean | Cumple al menos una regla. No es la predicción de un modelo. |
