# Estrategia de testing

| Nivel | Carpeta | Qué comprueba | Desde |
|---|---|---|---|
| Unitario | `tests/unit` | Lógica aislada, sin red ni servicios | FASE 0 |
| Integración | `tests/integration` | Varios componentes reales juntos | FASE 0 |
| Datos | Pandera en la ingesta; `warehouse/` con dbt | Esquema, unicidad, rangos y relaciones | FASE 1-2 |
| Coherencia | `tests/integration` | Que la documentación cite las cifras vigentes | FASE 1 |
| Leakage | `tests/unit` y `tests/integration` | Que una feature no cambia si se altera el futuro | FASE 3 |
| Modelo | `tests/unit` y `tests/integration` | Validación temporal, métricas y reproducibilidad | FASE 4 |
| Dashboard | `tests/unit` y `tests/integration` | Medidas, campos y datos que coinciden con el modelo | FASE 7 |
| API, asistente e interfaz | `tests/unit` | Contratos, límites, errores y uso de herramientas | FASE 8 |
| Consultas del asistente | `tests/integration` | Cada herramienta devuelve la cifra que calcula Python | FASE 8 |
| Vigilancia y versiones | `tests/unit` y `tests/integration` | Cada señal, qué puede afirmar y la vuelta atrás | FASE 9 |
| Presentación | `tests/integration` | Que README, caso de estudio, demo y guion citen las cifras vigentes, y que el README diga lo mismo en los dos idiomas | FASE 10 |
| Despliegue | `tests/unit` y `scripts/check_deployment.py` | Puertos, permisos e imágenes; y que lo desplegado responde | FASE 9 |

## Reglas

- Ningún test depende del orden. Antes de dar un cambio por bueno se ejecutan todos en un solo proceso, con
  `uv run pytest`, como hace GitHub.
- Un test comprueba un comportamiento observable y su nombre lo describe.
- Los datos de prueba son pequeños y artificiales, y se identifican como tales. Nunca se copian filas
  de los datasets.
- Los avisos se tratan como errores (`filterwarnings = error`), para descubrir pronto las API en desuso.
- La cobertura mínima es del 90 % con ramas. Es un suelo, no un objetivo: no demuestra que los tests
  sean buenos.
- `integration` marca los tests que usan un servicio o motor real; `data`, los que necesitan los
  datasets descargados; si no están, se omiten.
- Un test no puede depender de un archivo sin versionar: en GitHub no existe. La única excepción es
  `docs/guides/interview.md`, que puede ser privado: sus cifras se comprueban donde esté y, si no, se omite.

## Tests con PostgreSQL

Los tests del almacén usan la base `bankguard_test` con datos artificiales; la real solo se lee. Si el
contenedor no está en marcha se omiten, y pytest lo indica en el resumen.

```powershell
docker compose up -d --wait
uv run pytest tests/integration/test_warehouse.py
```

Los tests de dbt viven junto a los modelos y se ejecutan con `uv run bankguard transform`:

| Tipo | Ejemplo |
|---|---|
| Unitario | La regla de velocidad no cuenta operaciones del mismo segundo |
| Genérico | Claves únicas, relaciones, rangos y valores admitidos |
| Conciliación | Los hechos coinciden con `raw` y los agregados, con los hechos |

## Tests contra leakage

| Prueba | Qué demuestra |
|---|---|
| Borrar o alterar todas las operaciones posteriores | Ninguna variable anterior cambia |
| Calcular sin la columna `isFraud` | Ninguna variable lee la etiqueta |
| Operaciones en el mismo segundo | No se ven entre sí |
| Comparar con un cálculo literal en Python | Las ventanas hacen lo que dicen |
| Leer una selección con la clave, el cliente o la etiqueta | Se rechaza |

Con los datos reales se repite la primera, con los primeros 60 días, y se compara el historial del cliente
con el que calcula dbt.

```powershell
uv run pytest tests/unit/test_features.py tests/integration/test_features.py
```

## Tests de los modelos

| Prueba | Qué demuestra |
|---|---|
| Alterar las variables y etiquetas posteriores | El modelo entrenado no cambia |
| Cambiar las etiquetas de validación | Los umbrales no cambian |
| Comparar con scikit-learn | Las métricas están bien calculadas |
| Entrenar dos veces y cargar el modelo guardado | Las puntuaciones son idénticas |
| Impedir que un modelo converja | El entrenamiento falla en lugar de publicarse |
| Un día con un dato ausente en bloque | No domina el modelo lineal |

Entrenan con datos artificiales, así que no hace falta ejecutar antes el entrenamiento real.

```powershell
uv run pytest tests/unit/test_models.py tests/integration/test_baselines.py
```

## Tests de la vigilancia y del despliegue

| Prueba | Qué demuestra |
|---|---|
| Un modelo inútil con pocas etiquetas | La respuesta es «no se puede saber», no «funciona» ni «falla» |
| Un modelo inútil con todas las etiquetas | Se afirma que ha empeorado |
| Vender otros productos | El cambio se atribuye a la mezcla |
| Un 1,5 % de ausentes nuevos | No es una alarma |
| Activar otra versión y volver | Los archivos quedan idénticos a los originales |
| Una versión alterada o de otras variables | Se rechaza y el modelo en uso no cambia |
| Leer `docker-compose.yml` | Ningún puerto sale del equipo y cada contenedor solo conoce sus contraseñas |

```powershell
uv run pytest tests/unit/test_monitoring.py tests/unit/test_deployment.py tests/integration/test_monitoring.py
```

Los contenedores reales se comprueban con `uv run python scripts/check_deployment.py`, con todo en marcha.

En GitHub, los tests que necesitan PostgreSQL **fallan** si no está disponible. En el equipo se omiten.

## Tests del asistente

No llaman a la API de Claude ni necesitan credenciales. Un modelo simulado devuelve respuestas preparadas:
usa herramientas que no existen, inventa cifras, se corta o falla.

```powershell
uv run pytest tests/unit/test_assistant.py tests/unit/test_api.py tests/unit/test_app.py
```

Las respuestas reales se evalúan aparte, con `uv run bankguard evaluate-assistant --live`. No forman parte de los
tests porque cuestan dinero y cambian entre ejecuciones.
