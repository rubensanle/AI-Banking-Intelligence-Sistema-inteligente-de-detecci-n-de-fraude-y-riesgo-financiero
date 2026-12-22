# Estrategia de configuración

Toda la configuración entra por `bankguard.core.config`. Ningún otro módulo lee variables de entorno
ni archivos YAML.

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

## Añadir un ajuste

1. Declara el campo con su tipo y límites en `Settings`.
2. Si no es secreto, añade su valor a `configs/base.yaml`. Si lo es, documéntalo en `.env.example`.
3. Los valores anidados usan doble guion bajo: `BANKGUARD_DATABASE__PASSWORD`.

`BANKGUARD_PROJECT_ROOT` es un caso especial: indica dónde está la configuración, así que debe ser una
variable de entorno real y no puede ir en `.env`.
