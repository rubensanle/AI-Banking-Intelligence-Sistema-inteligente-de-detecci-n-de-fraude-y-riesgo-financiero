# ADR 0011: dashboard de Power BI

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

Negocio necesita ver el fraude, el rendimiento del modelo y las operaciones que hay que revisar sin
conocer Python. Las cifras deben ser las mismas que en los informes técnicos.

## Decisión

- **Proyecto PBIP generado con código.** El modelo (TMDL) y el informe (PBIR) son texto: se revisan en Git
  y se comprueban con tests. Un `.pbix` es un archivo binario.
- **Las predicciones se publican en PostgreSQL** y dbt las combina con las operaciones. El panel no carga el
  modelo ni calcula predicciones.
- **Datos exportados a Parquet, no conexión directa.** Así Power BI no necesita la contraseña de la base ni que
  esté en marcha.
- **Modelo en estrella y medidas DAX.** Los porcentajes se calculan con los filtros activos. PR-AUC no se
  puede calcular en DAX de forma razonable: se publica ya calculado, por periodo y semana.
- **Los costes son un filtro,** con cuatro escenarios supuestos. Ninguna cifra se presenta como ahorro.
- **El estado de la revisión es simulado** y lo dice en la propia página.

## Alternativas

- **Diseñarlo a mano en Power BI Desktop:** es más rápido al principio, pero no se puede revisar ni repetir.
- **DirectQuery o importar desde PostgreSQL:** datos siempre al día, a cambio de credenciales y servidor en
  cada equipo. Sería lo adecuado en una empresa, con una puerta de enlace.
- **Otra herramienta (Streamlit, Metabase):** el puesto objetivo pide Power BI. Streamlit se usa solo para
  el asistente.

## Consecuencias

- Tras abrirlo hay que actualizar los datos una vez.
- Los cambios hechos a mano se pierden al regenerarlo.
- El formato PBIR es reciente y puede cambiar con versiones de Power BI Desktop.
