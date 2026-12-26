# ADR 0014: vigilancia del modelo

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

El fraude se confirma semanas después. Mientras tanto hay que saber si algo va mal, sin afirmar que el
modelo ha empeorado cuando nadie puede saberlo.

## Decisión

- **Tres señales separadas:** cambio de los datos, cambio de las predicciones y pérdida de rendimiento. Cada
  una tiene su nivel y nunca se mezclan en una nota única.
- **Cuatro niveles.** Además de normal, aviso y parada existe «no se puede saber».
- **El rendimiento exige pruebas:** etiqueta del 95 % de las operaciones y 100 fraudes. Solo se dice que el
  modelo ha empeorado si su intervalo queda entero por debajo del de referencia.
- **El cambio de los datos avisa, pero no para.** Solo cuentan las 20 variables con más peso.
- **Se descuenta la mezcla de productos.** La comparación se repite como si se hubieran vendido los mismos
  productos, para distinguir la temporada de un cambio en los datos.
- **Los días con columnas ausentes se buscan uno a uno.** Una media de cuatro semanas los oculta.
- **Los límites están en `configs/monitoring.yaml`,** versionados y con su motivo.
- **Un comando, no un servicio.** Lo lanza el programador de tareas del sistema.

## Alternativas

- **Evidently:** era la opción prevista. Su última versión, la 0.7.23, no funciona con pandas 3 y exige una
  versión antigua de Plotly. Usarlo obligaría a rebajar pandas en todo el proyecto. Las medidas
  ocupan unas doscientas líneas, y las reglas anteriores habría que escribirlas igualmente.
- **Prueba de Kolmogorov-Smirnov:** con 60.000 operaciones, cualquier diferencia mínima resulta significativa.
- **Volver a entrenar de forma automática ante una deriva:** aprendería de datos sin etiquetas o con un
  fallo del proveedor.

## Consecuencias

- El PSI mira las variables de una en una y depende de cómo se agrupan los valores.
- Un grupo con menos del 0,1 % de las operaciones cuenta como si tuviera ese valor. Sin ese suelo,
  que en cuatro semanas faltara un 2,7 % de `C13` bastaba para superar el límite de 0,25.
- Los límites se han ajustado con los mismos datos que se vigilan. En producción se revisarían.
