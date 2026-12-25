# ADR 0008: validación y modelos de referencia

- **Estado:** aceptada
- **Fecha:** 2026-12-25

## Contexto

Hay que comparar modelos sin engañarse. Las operaciones de un cliente se parecen entre sí, el fraude
cambia con el tiempo y solo el 3,5 % de las operaciones lo es. Además, la FASE 5 optimizará modelos, y
necesita datos que ningún modelo haya visto para medir el resultado final.

## Decisión

- **Cuatro periodos sucesivos.** Cada modelo aprende con todo lo anterior y se juzga con las tres semanas
  siguientes, dejando una de separación. El último es la partición de validación.
- **La partición de prueba no se abre.** El código de esta fase no puede leerla. Se usará una vez, con el
  modelo final.
- **PR-AUC como métrica principal**, junto a la precisión y los fraudes detectados con una capacidad de
  revisión diaria. No se publica la exactitud (*accuracy*): aprobar todo superaría el 96 %.
- **Los umbrales se aprenden en un periodo y se aplican al siguiente.**
- **Ajustes fijos, sin optimizar.** Son valores habituales; el tamaño del bosque se limita por tiempo.
- **Resultados versionados en JSON.** MLflow se incorporará en la FASE 5, cuando haya muchos experimentos
  que comparar.

## Alternativas

- **Validación cruzada aleatoria:** operaciones del mismo cliente y día quedarían a ambos lados y el
  resultado sería demasiado optimista.
- **Un único periodo de validación:** más rápido, pero no muestra si la ventaja de un modelo se mantiene.
- **Ventana de aprendizaje de tamaño fijo:** útil si el pasado lejano estorba. Con seis meses de datos,
  se perdería demasiado fraude.
- **SMOTE:** inventa fraudes mezclando otros. Con categorías, ausencias y recuentos, crearía operaciones
  imposibles. Se comparan pesos y submuestreo, que solo usan datos reales.

## Consecuencias

- La comparación completa tarda varios minutos y es repetible: mismos datos, mismas puntuaciones.
- Los tres primeros periodos coinciden en parte con el que se usó para seleccionar variables. Validación,
  no.
- Tras comparar aquí varios modelos, validación deja de ser del todo independiente. Por eso se reserva la
  de prueba.
