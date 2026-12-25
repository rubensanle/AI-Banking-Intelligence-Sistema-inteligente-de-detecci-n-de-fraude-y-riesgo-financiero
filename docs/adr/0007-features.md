# ADR 0007: variables, particiones y selección

- **Estado:** aceptada
- **Fecha:** 2026-12-23

## Contexto

Las variables deben ser reproducibles, usar solo el pasado y significar lo mismo a lo largo del tiempo. El
dataset aporta además cientos de columnas ya calculadas, sin fórmula publicada.

## Decisión

- **Una sola implementación en SQL**, ejecutada con DuckDB. La FASE 8 usará la misma para puntuar.
- **Ventanas de 30 días como máximo**, que terminan un segundo antes de la operación.
- **Particiones por semanas completas:** entrenamiento (0-17), validación (19-21) y prueba (23-26), con una
  semana de separación entre ellas.
- **La selección solo mira el entrenamiento** y se versiona en `configs/selected_features.json`.
- **Se descarta** lo que casi siempre falta, cambia mucho, no ordena el periodo siguiente o equivale a otra.
- **Las transformaciones se ajustan con el entrenamiento**, mediante `ColumnTransformer` de scikit-learn.

## Alternativas

- **Historial desde el inicio del dataset:** los recuentos crecerían con el tiempo, y un valor del primer
  mes no significaría lo mismo que uno del sexto.
- **pandas con `groupby` y `rolling`:** más código y más lento con un millón de filas.
- **Un feature store:** útil con varios equipos y modelos; aquí sería una pieza más que mantener.
- **Codificar categorías con su tasa de fraude:** potente, pero introduce la etiqueta en las variables.
- **Correlación lineal para detectar variables repetidas:** unos pocos valores extremos bastan para que dos
  recuentos distintos parezcan iguales. Se comparan los órdenes.

## Consecuencias

- Las operaciones de los primeros 30 días tienen un historial incompleto. `history_days` permite excluirlas,
  y la FASE 4 decidirá si conviene.
- Puntuar una operación nueva exige disponer de los 30 días anteriores.
- El 7 % de las operaciones etiquetadas queda en las semanas de separación, sin usarse para entrenar ni
  evaluar. Sí cuentan como historial.
