# BANKGUARD AI

**Plataforma end-to-end de análisis de transacciones, detección de fraude y apoyo a la decisión.**

> Proyecto educativo y de portfolio basado en datasets públicos. No es una solución bancaria
> certificada y no debe utilizarse para tomar decisiones sobre clientes reales.

## Estado

El proyecto se desarrolla por fases. Esta tabla refleja lo que existe hoy, no lo que está previsto.

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Inicialización y arquitectura | Completada |
| 1 | Adquisición de datos y EDA | Pendiente |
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

## Puesta en marcha

Requisitos: Git y [uv](https://docs.astral.sh/uv/) 0.14 o posterior. uv instala Python 3.12 si hace
falta.

```powershell
git clone <url-del-repositorio> bankguard
cd bankguard
uv sync --locked
uv run bankguard check
```

El último comando debe terminar con `Configuration OK`.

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
| Generar el PDF | `uv run python scripts/build_docs.py` |
| Añadir las dependencias de una fase | `uv sync --group data` |

## Estructura

```text
src/bankguard/    paquete de la plataforma (hoy: core y CLI)
configs/          configuración versionada, sin secretos
tests/            tests unitarios y de integración
scripts/          generación de la documentación
docs/             documentación técnica, guías, ADR y diagramas
data/             datasets locales, nunca versionados
```

Más información: [cómo contribuir](CONTRIBUTING.md) ·
[configuración](docs/guides/configuration.md) · [testing](docs/guides/testing.md) ·
[datos](data/README.md)
