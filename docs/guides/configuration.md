# Estrategia de configuración

Toda la configuración entra por `bankguard.core.config`. Ningún otro módulo lee variables de entorno
ni archivos YAML de configuración.

Hay una excepción: la interfaz web lee `BANKGUARD_API_URL` y `BANKGUARD_API__TOKEN` del entorno, porque solo conoce la
API. `bankguard app` se los pasa.

| Prioridad | Fuente | Contenido | ¿Versionada? |
|---|---|---|---|
| 1 | Variables de entorno `BANKGUARD_*` | Despliegue, CI y secretos | No |
| 2 | `.env` | Secretos y ajustes locales | No |
| 3 | `configs/base.yaml` | Valores comunes, sin secretos | Sí |
| 4 | Valores por defecto de `Settings` | Respaldo | Sí |

## Reglas

- **Los secretos** se declaran como `SecretStr` y solo entran por las fuentes 1 y 2.
- **`.env` solo admite variables `BANKGUARD_*`.** Una clave desconocida detiene el arranque, para que
  una errata no pase inadvertida. Los secretos de terceros llevarán también el prefijo.
- **Limitación:** una errata en una variable de entorno real no se detecta, porque el proceso no puede
  distinguirla de una variable ajena.
- **Las rutas relativas** se resuelven desde la raíz del proyecto, no desde el directorio de trabajo.
- **Los mensajes de error** indican qué ajuste falla, pero nunca su valor.

## API y asistente

| Variable | Por defecto | Para qué |
|---|---|---|
| `BANKGUARD_API__HOST` | `127.0.0.1` | Dónde escucha. Otra dirección exige un token |
| `BANKGUARD_API__PORT` | `8000` | Puerto |
| `BANKGUARD_API__TOKEN` | Lo genera `init-env` | Al menos 20 caracteres. Sin él, la API solo escucha en este equipo |
| `BANKGUARD_API__QUESTIONS_PER_MINUTE` | `10` | Límite de preguntas por equipo |
| `BANKGUARD_ASSISTANT__API_KEY` | Vacía | Clave de Claude. Sin ella se usan las credenciales habituales de Anthropic |
| `BANKGUARD_ASSISTANT__MODEL` | `claude-opus-5-6` | Modelo de lenguaje |
| `BANKGUARD_ASSISTANT__EFFORT` | `medium` | Cuánto razona: `low`, `medium` o `high` |

Los contenedores reciben estas variables desde `docker-compose.yml`, y solo las que cada uno necesita.

## Contraseñas locales

`uv run bankguard init-env` crea `.env` a partir de `.env.example` y genera las contraseñas y el token de la API.
Si el archivo ya existe, solo añade lo que falte. Docker Compose lee ese mismo archivo.

PostgreSQL fija las contraseñas al crear el volumen. Para cambiarlas hay que recrearlo, y los datos se
recuperan desde Parquet:

```powershell
docker compose down --volumes
docker compose up -d --wait
uv run bankguard load
uv run bankguard transform
```

## Límites de la vigilancia

`configs/monitoring.yaml` contiene los límites que separan lo normal del aviso y de la parada. Es un archivo
propio porque no son ajustes del programa, sino decisiones sobre el modelo: cambiarlos se revisa como un
cambio de criterio. Un límite de aviso mayor que el de parada se rechaza.

## Añadir un ajuste

1. Declara el campo con su tipo y límites en `Settings`.
2. Si no es secreto, añade su valor a `configs/base.yaml`. Si lo es, documéntalo en `.env.example`.
3. Los valores anidados usan doble guion bajo: `BANKGUARD_DATABASE__PASSWORD`.

`BANKGUARD_PROJECT_ROOT` es un caso especial: indica dónde está la configuración, así que debe ser una
variable de entorno real y no puede ir en `.env`.
