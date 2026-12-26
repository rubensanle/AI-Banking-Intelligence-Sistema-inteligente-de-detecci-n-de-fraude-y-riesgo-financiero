# Despliegue

Cómo poner en marcha la plataforma en otro equipo, comprobar que funciona, vigilar el modelo y volver
atrás. Es un despliegue local para una demostración, no una instalación bancaria.

## Qué se despliega

![Contenedores, puertos y permisos](../diagrams/deployment.png)

| Contenedor | Qué hace | Qué conoce | Memoria medida |
|---|---|---|---|
| `postgres` | Almacén analítico | Las contraseñas de sus tres usuarios | 200 a 250 MB |
| `api` | Consultas, explicaciones y asistente | La contraseña de solo lectura, el token y la clave de Claude, si la hay | 240 a 390 MB |
| `app` | Interfaz web | La dirección de la API y su token | 60 a 230 MB |

Los tres puertos solo se abren en `127.0.0.1`. El modelo y los datos no están dentro de las imágenes: se
montan en modo lectura al arrancar.

## Requisitos

- Git, [uv](https://docs.astral.sh/uv/) 0.14 y [Docker](https://docs.docker.com/get-started/get-docker/)
  con Compose. Docker necesita al menos 2 GB de memoria.
- Unos 10 GB de disco libres, contando los datos, las imágenes y el entorno.
- Los CSV de IEEE-CIS, que cada persona descarga con su cuenta de Kaggle: ver
  [data/README.md](../../data/README.md).

## Primera instalación

**1. Código y entorno.**

```powershell
git clone <url-del-repositorio> bankguard
cd bankguard
uv sync --locked
uv run bankguard init-env
```

Clónalo en una carpeta corta, como `bankguard`. En Windows, una ruta muy larga da el error `Filename too long`.

`init-env` crea `.env` con contraseñas y un token aleatorios. No lo subas a Git ni lo compartas.

**2. Datos y modelo.** Con los CSV en `data/raw/ieee-cis`:

```powershell
uv run bankguard ingest
uv run bankguard features
uv run bankguard feature-report
uv run bankguard train-baselines
uv run bankguard train-candidates
uv run bankguard selection-report
uv run bankguard train-final
uv run bankguard explain-report
uv run bankguard register-model
```

Los ajustes ya elegidos están en `configs/`, así que no hace falta repetir la búsqueda.

**3. Almacén.**

```powershell
docker compose up --detach --build --wait
uv run bankguard load
uv run bankguard publish
uv run bankguard transform
```

**4. API e interfaz.**

```powershell
docker compose --profile app up --detach --build --wait
uv run python scripts/check_deployment.py
```

La última orden debe mostrar seis líneas que empiezan por `OK`. La interfaz queda en
<http://127.0.0.1:8501> y la documentación de la API, en <http://127.0.0.1:8000/docs>. Allí, el botón
«Authorize» pide el token: es el valor de `BANKGUARD_API__TOKEN` en `.env`.

El asistente necesita una clave de Claude en `BANKGUARD_ASSISTANT__API_KEY`. Dentro del contenedor no sirve
la sesión de `ant auth login`. Sin clave, todo lo demás funciona.

## Uso diario

| Objetivo | Comando |
|---|---|
| Ver el estado | `docker compose --profile app ps` |
| Ver los registros de la API | `docker compose --profile app logs --follow api` |
| Parar sin perder datos | `docker compose --profile app stop` |
| Actualizar tras cambiar el código | `docker compose --profile app up --detach --build --wait` |

La API escribe una línea JSON por petición: método, ruta, estado, duración e identificador. No guarda los
parámetros ni las preguntas. El mismo identificador se devuelve en la cabecera `X-Request-ID`, para
encontrar una petición concreta.

## Cambiar de modelo y volver atrás

`artifacts/final` contiene el modelo en uso. El registro de MLflow guarda todas las versiones.

```powershell
uv run bankguard train-final
uv run bankguard register-model
uv run bankguard models
```

`register-model` guarda la versión nueva. `models` muestra todas y cuál está activada. Para activar una, o
para volver a la anterior:

```powershell
uv run bankguard activate-model 1
uv run bankguard explain-report
uv run bankguard publish
uv run bankguard transform
docker compose --profile app restart api
```

Una versión se rechaza si su archivo ha cambiado o si se entrenó con otras variables. Tampoco se sustituye
un modelo que no esté registrado, porque se perdería.

`activate-model` rehace además el informe del modelo, para que la documentación describa el que está en uso.
Los pasos siguientes también son necesarios: el almacén guarda las predicciones y las razones del modelo
activo. Hasta que terminan, la API muestra las del anterior.

## Vigilancia periódica

```powershell
uv run bankguard monitor --fail-on warning
```

Tarda cerca de un minuto. Escribe el [informe de vigilancia](../reports/monitoring.md), añade una línea a
`artifacts/monitoring/history.jsonl` y lo registra en MLflow. El código de salida dice qué hacer:

| Código | Significado |
|---|---|
| 0 | Nada que revisar |
| 1 | No se ha podido evaluar |
| 2 | El último periodo llega al nivel indicado |

Para ejecutarla cada lunes a las 7:00 en Windows, desde la carpeta del proyecto:

```powershell
$action = New-ScheduledTaskAction -Execute "uv" -Argument "run bankguard monitor --fail-on warning" -WorkingDirectory $PWD
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 7am
Register-ScheduledTask -TaskName "BANKGUARD monitor" -Action $action -Trigger $trigger
```

En Linux, con `cron`:

```text
0 7 * * 1 cd /ruta/a/bankguard && uv run bankguard monitor --fail-on warning
```

Con este dataset, repetirla da siempre el mismo resultado, porque no llegan operaciones nuevas.

## Experimentos

```powershell
uv run mlflow ui --backend-store-uri sqlite:///artifacts/mlflow/mlflow.db
```

## Integración continua

`.github/workflows/ci.yml` se ejecuta en GitHub con cada cambio de `main` y en cada *pull request*:

| Trabajo | Qué comprueba |
|---|---|
| `quality` | Estilo, tipos y que `uv.lock` corresponde a `pyproject.toml` |
| `tests` | Todos los tests en Linux, con PostgreSQL |
| `windows` | Tests unitarios en Windows |
| `deployment` | Que las imágenes se construyen, arrancan y rechazan a quien no tiene token |

No usa secretos ni datos reales: los tests crean operaciones artificiales y los que necesitan los datasets se
omiten.

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `required variable BANKGUARD_API__TOKEN is missing` | `uv run bankguard init-env` añade lo que falte a `.env` |
| El puerto 5433, 8000 u 8501 está ocupado | Los dos primeros se cambian en `.env`; el último, en `docker-compose.yml` |
| Git responde `Filename too long` | `git config --global core.longpaths true` y repetir el `clone` |
| La API responde 401 | Falta el token en la petición |
| La API responde 503 | El almacén está vacío o parado: revisa sus registros |
| `password authentication failed` | El volumen se creó con otras contraseñas: ver [configuración](configuration.md) |
| Una explicación falla tras cambiar de modelo | Falta `publish`, `transform` o reiniciar la API |

## Qué faltaría en un entorno real

- Certificados TLS, usuarios con nombre y permisos por persona. Ahora hay un solo token.
- Un gestor de secretos en lugar de `.env`.
- Copias de seguridad. Aquí todo se reconstruye desde los CSV.
- Alta disponibilidad y puntuación en tiempo real. Aquí las operaciones se puntúan por lotes.
- Alertas que lleguen a una persona, no solo un código de salida.
