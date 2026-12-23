# Estrategia de testing

| Nivel | Carpeta | Qué comprueba | Desde |
|---|---|---|---|
| Unitario | `tests/unit` | Lógica aislada, sin red ni servicios | FASE 0 |
| Integración | `tests/integration` | Varios componentes reales juntos | FASE 0 |
| Datos | Pandera en la ingesta; dbt en la FASE 2 | Esquema, unicidad, rangos y relaciones | FASE 1-2 |
| Coherencia | `tests/integration` | Que la documentación cite las cifras vigentes | FASE 1 |
| Leakage | `tests/unit` | Que una feature no cambia si se altera el futuro | FASE 3 |
| Modelo | `tests/integration` | Reproducibilidad y contrato de entrada | FASE 4-5 |
| API y asistente | `tests/integration` | Contratos, errores y uso de herramientas | FASE 8 |

## Reglas

- Un test comprueba un comportamiento observable y su nombre lo describe.
- Los datos de prueba son pequeños y artificiales, y se identifican como tales. Nunca se copian filas
  de los datasets.
- Los avisos se tratan como errores (`filterwarnings = error`), para descubrir pronto las API en desuso.
- La cobertura mínima es del 90 % con ramas. Es un suelo, no un objetivo: no demuestra que los tests
  sean buenos.
- `integration` marca los tests que usan un servicio o motor real; `data`, los que necesitan los
  datasets descargados; si no están, se omiten.

## Test contra leakage previsto

Se calculan las features de una operación, se modifican todas las operaciones posteriores y se vuelve a
calcular. Si el resultado cambia, la feature utiliza información del futuro.
