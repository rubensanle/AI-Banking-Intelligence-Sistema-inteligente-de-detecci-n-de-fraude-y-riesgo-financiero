# ADR 0006: almacén analítico en estrella con dbt

- **Estado:** aceptada
- **Fecha:** 2026-12-23

## Contexto

Power BI, la API y el asistente necesitan tablas pequeñas, documentadas y con una única definición de cada
métrica. Todavía no hay modelo, pero la fase exige estudiar las operaciones sospechosas.

## Decisión

- **Capas:** `raw`, `staging`, `intermediate` y `marts`. Solo `marts` es visible para los consumidores.
- **Modelo en estrella:** un hecho con una fila por operación, cuatro dimensiones y tres agregados.
- **Train y test se cargan juntos.** Sin etiqueta, el fraude vale nulo, nunca cero.
- **El tiempo es relativo.** Las fechas reales no se publican y no se inventan.
- **Una operación es sospechosa** si cumple alguna de cuatro reglas fijas, que solo miran al pasado. Es la
  referencia que deberá superar el modelo.
- **Dos roles:** `bankguard_etl` carga y transforma; `bankguard_reader` solo lee `marts`.

## Alternativas

- **SQL propio sin dbt:** una dependencia menos, pero habría que programar el orden, los tests y la
  documentación.
- **Una única tabla ancha:** más simple de consultar, pero repite textos y Power BI funciona mejor con una
  estrella.
- **Inventar una fecha de inicio:** daría calendarios vistosos basados en un dato falso.
- **Esperar al modelo para hablar de sospechosas:** dejaría sin referencia a la FASE 4.

## Consecuencias

- Las tablas se reconstruyen enteras. Con un millón de filas tarda segundos; un volumen mayor exigiría
  cargas incrementales.
- Las relaciones se comprueban con tests, no con claves foráneas, porque dbt recrea las tablas.
- Se usa dbt Core 1.12. La versión 2 ya existe y se valorará cuando su migración aporte algo.
- Cambiar una contraseña obliga a recrear el volumen, que se vuelve a llenar con dos comandos.
