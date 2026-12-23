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
| 2 | Ingeniería de datos y SQL | Pendiente |
| 3 | Feature engineering | Pendiente |
| 4 | Modelos baseline | Pendiente |
| 5 | Optimización, umbrales y análisis económico | Pendiente |
| 6 | Explicabilidad y gobernanza | Pendiente |
| 7 | Dashboard de Power BI | Pendiente |
| 8 | Asistente LLM | Pendiente |
| 9 | MLOps, testing y despliegue | Pendiente |
| 10 | Presentación final | Pendiente |

## Arquitectura objetivo

![Flujo de datos entre los componentes previstos](docs/diagrams/architecture.png)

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

## Puesta en marcha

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
| Generar el PDF | `uv run python scripts/build_docs.py` |
| Añadir las dependencias de una fase | `uv sync --group ml` |

## Estructura

```text
src/bankguard/    paquete de la plataforma (hoy: core, data, eda y CLI)
notebooks/        análisis razonados que importan del paquete
configs/          configuración versionada, sin secretos
tests/            tests unitarios y de integración
scripts/          generación de la documentación
docs/             documentación técnica, guías, ADR y diagramas
data/             datasets locales, nunca versionados
```

Más información: [cómo contribuir](CONTRIBUTING.md) ·
[configuración](docs/guides/configuration.md) · [testing](docs/guides/testing.md) ·
[datos](data/README.md)
