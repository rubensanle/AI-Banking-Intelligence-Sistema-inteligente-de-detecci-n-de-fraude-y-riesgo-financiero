# ADR 0002: Parquet y DuckDB para analítica, PostgreSQL para servicio

- **Estado:** aceptada; validada con los datos reales en la FASE 2
- **Fecha:** 2026-12-22

## Contexto

Hay dos patrones de acceso distintos. El análisis recorre tablas muy anchas leyendo pocas columnas. BI,
la API y el asistente hacen consultas concurrentes sobre tablas pequeñas y bien definidas.

## Decisión

- El **Parquet validado** es la fuente de verdad.
- **DuckDB** lo consulta para EDA y features, sin servidor.
- **PostgreSQL** recibe las columnas de negocio y las predicciones. **dbt** construye en él las capas
  `staging`, `intermediate` y `marts`.

## Alternativas

- **Solo PostgreSQL:** un motor menos, pero su almacenamiento por filas encaja peor con recorridos
  analíticos de tablas anchas.
- **Solo DuckDB:** más simple, pero no está pensado para servir a varios procesos con usuarios y permisos.

## Consecuencias

- Hay dos motores que mantener y diferencias de dialecto SQL.
- Las tablas de PostgreSQL deben poder reconstruirse siempre desde Parquet.
- Un test de conciliación comparará recuentos e importes entre ambos.
