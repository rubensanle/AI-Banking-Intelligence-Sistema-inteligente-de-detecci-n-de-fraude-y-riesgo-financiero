# Dashboard de Power BI

Proyecto de Power BI en formato de texto (PBIP): el modelo está en TMDL y el informe en PBIR, así
que los cambios se pueden revisar en Git. Lo escribe `src/bankguard/dashboard/`. No lo edites a
mano: el siguiente `bankguard dashboard` sobrescribe los cambios.

Los datos no están en el repositorio. Este proyecto apunta a `C:\bankguard\data`, una ruta de
ejemplo. El comando crea también una copia lista para abrir, con sus datos y su ruta real.

## Abrirlo

Hacen falta PostgreSQL en marcha, los modelos de dbt construidos y Power BI Desktop.

```powershell
uv run bankguard dashboard
```

```powershell
Invoke-Item artifacts\dashboard\BANKGUARD.pbip
```

La primera vez las páginas salen vacías. Pulsa **Actualizar ahora** en el aviso amarillo y espera
menos de un minuto.

## Páginas

| Página | Responde a |
| --- | --- |
| Resumen ejecutivo | Cuánto fraude hay, cuánto se detecta y qué cuesta |
| Análisis del fraude | Dónde y cuándo se concentra |
| Rendimiento del modelo | Si el modelo acierta y se mantiene estable |
| Investigación | Qué operaciones revisar primero y por qué |

- [Diccionario de KPIs](../docs/kpi_dictionary.md): qué significa y cómo se calcula cada medida.
- [Informe ejecutivo](../docs/reports/executive_report.md): conclusiones y recomendaciones.

Es una demostración educativa. Los costes son supuestos, el estado de las revisiones es simulado
y los días son relativos: el dataset no publica fechas.
