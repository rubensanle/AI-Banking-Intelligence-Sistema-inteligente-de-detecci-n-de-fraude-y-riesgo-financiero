# Diccionario del almacén analítico

> Generado con `uv run bankguard warehouse-report`. No editar a mano.

Tablas de la capa `marts`, la única visible para BI y los servicios.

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
