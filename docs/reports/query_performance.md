# Rendimiento de las consultas

> Generado con `uv run python scripts/benchmark_queries.py`. No editar a mano.

Mediana de 15 ejecuciones con los datos en memoria, en milisegundos. Los tiempos dependen del equipo; lo relevante es la comparación.

## Índices sobre la tabla de hechos

| Consulta | Índice | Sin (ms) | Con (ms) | Mejora (veces) | Acceso | MB |
| --- | --- | --- | --- | --- | --- | ---: |
| Últimas 20 operaciones de un cliente | `(entity_key, event_second)` | 64,35 | 0,13 | 502,8 | Index Scan + Seq Scan → Index Scan | 40,0 |
| 50 operaciones de mayor importe de un día | `(day_number, amount)` | 48,53 | 0,12 | 422,0 | Seq Scan → Index Scan | 33,1 |
| 50 fraudes de mayor importe | `(amount) WHERE is_fraud` | 71,65 | 0,15 | 487,4 | Seq Scan → Index Scan | 0,5 |
| Importe medio de un producto | `(product_code)` | 130,48 | 127,30 | 1,0 | Seq Scan → Seq Scan | 7,3 |

## Volumen semanal: tabla de hechos o tabla agregada

| Origen | Tiempo (ms) |
| --- | --- |
| `marts.fct_transactions` | 177,37 |
| `marts.agg_daily` | 0,24 |
