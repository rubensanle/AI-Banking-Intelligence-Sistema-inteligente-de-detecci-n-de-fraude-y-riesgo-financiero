# Instalación para desarrollar

Para ponerlo todo en marcha con contenedores, sigue la [guía de despliegue](deployment.md). Esta explica cómo
trabajar con el código y para qué sirve cada comando.

Requisitos: Git y [uv](https://docs.astral.sh/uv/) 0.14 o posterior. uv instala Python 3.12 si hace
falta.

```powershell
git clone <url-del-repositorio> bankguard
cd bankguard
uv sync --locked
uv run bankguard check
```

El último comando debe terminar con `Configuration OK`. Para trabajar con los datos, coloca los CSV
como explica [data/README.md](../../data/README.md) y ejecuta:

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

`benchmark` es opcional y necesita otros dos datasets.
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

El nombre del repositorio es largo: clónalo en una carpeta corta, como `bankguard` en el ejemplo. Si Git
responde `Filename too long`, ejecuta `git config --global core.longpaths true` y repite.

## Comandos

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
| Contrastar el método con otros dos datasets (unos 7 minutos) | `uv run bankguard benchmark` |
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
