# ADR 0009: modelo final

- **Estado:** aceptada
- **Fecha:** 2026-12-25

## Contexto

LightGBM y XGBoost quedan muy cerca después de optimizarlos. Hay que elegir uno, decidir de qué datos
aprende, cómo se calibran sus probabilidades y cuántas alertas se revisan. Todo ello sin mirar la partición
de prueba.

## Decisión

- **Regla de elección, fijada antes de comparar.** Se elige con los periodos anteriores a validación, que
  confirma. Una opción más compleja debe mejorar al menos 0,005 de PR-AUC y su intervalo no puede incluir
  el cero.
- **XGBoost, uno solo, con todo el pasado.** La media de los dos modelos y dar más peso a lo reciente mejoran
  menos de 0,005 antes de validación. Cambiar solo la semilla mueve el resultado casi lo mismo.
- **Calibración sigmoide.** Es la de menor pérdida logarítmica en los periodos anteriores a validación.
  Además es una recta en log-odds, y permite que SHAP explique exactamente la probabilidad mostrada.
- **Revisión por capacidad diaria,** 100 operaciones por defecto. El umbral y el beneficio esperado se
  ofrecen como alternativas.
- **Costes supuestos y versionados** en `configs/economics.yaml`, con cuatro escenarios.
- **MLflow en local,** con SQLite, solo como registro de experimentos.

## Alternativas

- **CatBoost:** otra implementación de la misma familia. LightGBM y XGBoost ya empatan, así que no se espera
  que cambie la decisión.
- **Mezclar modelos:** gana muy poco y duplica el coste de explicar, vigilar y reentrenar.
- **Pesos o submuestreo:** empeoran el orden y distorsionan las probabilidades.
- **Calibración isotónica:** resultado casi idéntico, con escalones que crean empates.
- **Alertas por beneficio esperado:** cuesta menos en la simulación y recupera más importe, pero encuentra
  menos fraudes y depende de costes supuestos. Es una decisión de negocio.

## Consecuencias

- La prueba ya está abierta: no se puede volver a elegir con ella. Un modelo nuevo necesita datos nuevos.
- La profundidad elegida está en el límite de la búsqueda. Ampliarlo podría mejorar algo.
- El modelo aprende hasta la semana 21 y su calibración procede de otro que aprendió hasta la 17. Es el
  precio de no calibrar con datos ya vistos.
