# BANKGUARD AI

**Plataforma end-to-end de análisis de transacciones, detección de fraude y apoyo a la decisión.**

> Proyecto educativo y de portfolio basado en datasets públicos. No es una solución bancaria
> certificada y no debe utilizarse para tomar decisiones sobre clientes reales.

## Estado

El proyecto se desarrolla por fases. Esta tabla refleja lo que existe hoy, no lo que está previsto.

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Inicialización y arquitectura | Completada |
| 1 | Adquisición de datos y EDA | Completada |
| 2 | Ingeniería de datos y SQL | Completada |
| 3 | Feature engineering | Completada |
| 4 | Modelos baseline | Completada |
| 5 | Optimización, umbrales y análisis económico | Completada |
| 6 | Explicabilidad y gobernanza | Completada |
| 7 | Dashboard de Power BI | Completada |
| 8 | Asistente LLM | Completada, a falta de evaluar respuestas reales del LLM |
| 9 | MLOps, testing y despliegue | Completada, a falta de la primera ejecución en GitHub |
| 10 | Presentación final | Pendiente |

## Arquitectura

![Flujo de datos entre los componentes](docs/diagrams/architecture.png)

Las decisiones están razonadas en los [ADR](docs/adr/) y explicadas a fondo en la documentación
técnica: [PDF](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.pdf) ·
[Markdown](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md).

## Qué dicen los datos

![Tasa de fraude por importe y reparto del importe defraudado](docs/figures/eda/amount_deciles.png)

- El 3,5 % de las 590.540 operaciones de entrenamiento es fraude.
- El 10 % de operaciones de mayor importe concentra el 54,4 % del dinero defraudado.
- Tras un fraude etiquetado, las operaciones siguientes del mismo cliente aproximado son fraude con mucha
  más frecuencia. Es una fuente potencial de *leakage* que condiciona todo el diseño posterior.

Detalle en el [notebook](notebooks/01_ieee_cis_eda.ipynb), el
[informe de calidad](docs/reports/data_quality.md) y el
[diccionario de datos](docs/data_dictionary.md).

## Qué dice el almacén analítico

Cuatro reglas de alerta sencillas detectan el 56,80 % de los fraudes, pero obligan a revisar el 24,26 % de
las operaciones: solo el 8,19 % de las alertas es fraude. Esa es la referencia que deberá superar el modelo.

Detalle en las [consultas analíticas](docs/reports/sql_analytics.md), el
[diccionario de tablas](docs/warehouse_dictionary.md) y las
[mediciones de rendimiento](docs/reports/query_performance.md).

## Qué aportan las variables

![PR-AUC de cada conjunto de variables](docs/figures/features/contribution.png)

- Con los datos que tiene cualquier entidad, las variables de comportamiento suben la PR-AUC de 0,224 a 0,311.
- Si además se usan las columnas ya calculadas por el proveedor, su aportación no se distingue del azar.
- Se conservan 280 de 464 variables sin pérdida apreciable de PR-AUC.

Es una comparación entre variables, no el rendimiento de un modelo. Detalle en el
[análisis de variables](docs/reports/feature_analysis.md) y en su [diccionario](docs/feature_dictionary.md).

## Qué consiguen los primeros modelos

![Precisión y fraudes detectados por cada modelo](docs/figures/models/precision_recall.png)

- Sin optimizar, LightGBM detecta el 50,0 % de los fraudes revisando 100 operaciones al día.
- Con las mismas alertas que las reglas, detecta el 84,1 % de los fraudes en lugar del 53,0 %.
- Equilibrar las clases no mejora el orden y distorsiona las probabilidades.
- Su punto débil son las operaciones sin datos del dispositivo.

Se mide con semanas posteriores al entrenamiento. Detalle en la [evaluación de los modelos](docs/reports/baseline_models.md).

## Qué consigue el modelo final

![Fraudes de cada día y detectados con 100 revisiones](docs/figures/models/final_days.png)

Examinado una sola vez, con cuatro semanas que no influyeron en ninguna decisión:

- XGBoost alcanza una PR-AUC de 0,575 (al azar sería 0,037).
- Con 100 revisiones al día detecta el 53,6 % de los fraudes; el 55,5 % de las alertas es fraude.
- Sus probabilidades son fiables: predice de media un 4,0 % y ocurre un 3,7 %.
- El 74,4 % del peso de sus decisiones procede de variables sin significado publicado. Es su mayor límite.

Detalle en el [informe del modelo](docs/reports/final_model.md), la [Model Card](docs/MODEL_CARD.md), las
[explicaciones y errores](docs/reports/explainability.md) y la [gobernanza](docs/governance.md).

## Dashboard

![Resumen ejecutivo del dashboard de Power BI](docs/figures/dashboard/resumen.jpg)

Cuatro páginas de Power BI para negocio. Los costes son supuestos y el estado de las revisiones es simulado.
Ver [cómo abrirlo](dashboard/README.md), el [diccionario de KPIs](docs/kpi_dictionary.md) y el
[informe ejecutivo](docs/reports/executive_report.md).

## Asistente

Responde en español con ocho consultas predefinidas. El modelo de lenguaje no accede a la base de datos, no
ejecuta SQL y no puede bloquear operaciones. Cada cifra de la respuesta se comprueba con los resultados.

La API, las consultas y los controles están probados. **Falta evaluar las respuestas de un modelo de
lenguaje real,** porque requiere credenciales: ver la [evaluación](docs/reports/assistant_evaluation.md).

## Vigilancia

![PSI y probabilidad media de cada semana](docs/figures/monitoring/predictions.png)

El modelo se vigila con 506.691 operaciones posteriores, que no tienen etiqueta:

- **Los datos han cambiado.** Al final del año se venden otros productos y una parte de los datos del
  proveedor deja de llegar vacía.
- **Las predicciones apenas se han movido.**
- **No se puede saber si el modelo acierta menos,** porque nadie ha confirmado qué operaciones son fraude.

Detalle en el [informe de vigilancia](docs/reports/monitoring.md).

## Puesta en marcha

Para instalarlo todo en otro equipo, con contenedores, sigue la [guía de despliegue](docs/guides/deployment.md).
Lo que sigue es la instalación para desarrollar.

Requisitos: Git y [uv](https://docs.astral.sh/uv/) 0.14 o posterior. uv instala Python 3.12 si hace
falta.

```powershell
git clone <url-del-repositorio> bankguard
cd bankguard
uv sync --locked
uv run bankguard check
```

El último comando debe terminar con `Configuration OK`. Para trabajar con los datos, coloca los CSV
como explica [data/README.md](data/README.md) y ejecuta:

```powershell
uv run bankguard ingest
uv run bankguard eda-report
uv run bankguard features
uv run bankguard feature-report
uv run bankguard train-baselines
uv run bankguard baseline-report
uv run bankguard tune
uv run bankguard train-candidates
uv run bankguard selection-report
uv run bankguard train-final
uv run bankguard explain-report
```

`tune` tarda más de una hora y es opcional: sus resultados están en `configs/tuned_parameters.json`.

Para el almacén analítico hace falta [Docker](https://docs.docker.com/get-started/get-docker/):

```powershell
uv run bankguard init-env
docker compose up --detach --build --wait
uv run bankguard load
uv run bankguard publish
uv run bankguard transform
uv run bankguard warehouse-report
uv run bankguard dashboard
```

PostgreSQL queda en `127.0.0.1:5433`, accesible solo desde este equipo. Para detenerlo sin perder los
datos: `docker compose stop`.

Para la API y la interfaz, cada orden en su terminal. También pueden ir en contenedores:
`docker compose --profile app up --detach --build --wait`.

```powershell
uv run bankguard serve
```

```powershell
uv run bankguard app
```

La API queda en <http://127.0.0.1:8000/docs> y la interfaz, en <http://127.0.0.1:8501>. Para preguntar al
asistente hacen falta credenciales de la API de Claude, y cada pregunta tiene un coste:

```powershell
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

**Windows y rutas largas.** Si el repositorio está en una ruta larga y Windows no tiene activadas
las rutas largas, coloca el entorno virtual fuera del proyecto antes de `uv sync`:

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\bankguard"
```

La variable dura lo que dure la terminal. Para no repetirla en cada sesión:

```powershell
[Environment]::SetEnvironmentVariable('UV_PROJECT_ENVIRONMENT', "$HOME\.venvs\bankguard", 'User')
```

Este valor afecta a todos los proyectos de uv de tu usuario; si tienes varios, usa la primera opción.

## Comandos habituales

| Objetivo | Comando |
|---|---|
| Tests con cobertura | `uv run pytest --cov` |
| Solo tests unitarios | `uv run pytest tests/unit` |
| Lint y formato | `uv run ruff check` y `uv run ruff format` |
| Tipos | `uv run mypy` |
| Validar los CSV y convertirlos a Parquet | `uv run bankguard ingest` |
| Regenerar figuras e informes del EDA | `uv run bankguard eda-report` |
| Calcular las variables de los modelos | `uv run bankguard features` |
| Medir, seleccionar y documentar las variables | `uv run bankguard feature-report` |
| Entrenar los modelos de referencia (unos 15 minutos) | `uv run bankguard train-baselines` |
| Evaluarlos y documentarlos | `uv run bankguard baseline-report` |
| Buscar los ajustes de los modelos (más de una hora) | `uv run bankguard tune` |
| Entrenar los candidatos | `uv run bankguard train-candidates` |
| Documentar la elección | `uv run bankguard selection-report` |
| Entrenar y examinar el modelo final | `uv run bankguard train-final` |
| Explicar el modelo y generar la Model Card | `uv run bankguard explain-report` |
| Guardar el modelo como una versión nueva | `uv run bankguard register-model` |
| Ver las versiones y activar una | `uv run bankguard models` y `uv run bankguard activate-model 1` |
| Vigilar el modelo | `uv run bankguard monitor` |
| Comprobar los contenedores | `uv run python scripts/check_deployment.py` |
| Crear `.env` con contraseñas aleatorias | `uv run bankguard init-env` |
| Cargar los datos en PostgreSQL | `uv run bankguard load` |
| Publicar el modelo en PostgreSQL | `uv run bankguard publish` |
| Construir y comprobar los modelos dbt | `uv run bankguard transform` |
| Ejecutar las consultas documentadas | `uv run bankguard warehouse-report` |
| Generar el proyecto de Power BI | `uv run bankguard dashboard` |
| Arrancar la API | `uv run bankguard serve` |
| Arrancar la interfaz web | `uv run bankguard app` |
| Evaluar el asistente (`--live` usa la API de Claude) | `uv run bankguard evaluate-assistant` |
| Generar el PDF | `uv run python scripts/build_docs.py` |

## Estructura

```text
src/bankguard/    paquete de la plataforma: datos, variables, modelos, explicaciones, almacén,
                  dashboard, servicios, asistente, API, interfaz, vigilancia y CLI
warehouse/        proyecto dbt: modelos y tests SQL
dashboard/        proyecto de Power BI, sin datos
sql/              esquema inicial y consultas analíticas
docker/           imágenes de PostgreSQL, de la API y de la interfaz
.github/          integración continua
notebooks/        análisis razonados que importan del paquete
configs/          configuración versionada, sin secretos
tests/            tests unitarios y de integración
scripts/          generación de la documentación y comprobación del despliegue
docs/             documentación técnica, guías, ADR y diagramas
data/             datasets locales, nunca versionados
```

Más información: [cómo contribuir](CONTRIBUTING.md) ·
[configuración](docs/guides/configuration.md) · [testing](docs/guides/testing.md) ·
[despliegue](docs/guides/deployment.md) ·
[datos](data/README.md)
