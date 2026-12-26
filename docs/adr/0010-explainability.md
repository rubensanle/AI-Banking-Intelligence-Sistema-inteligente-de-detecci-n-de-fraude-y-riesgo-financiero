# ADR 0010: explicabilidad y gobernanza

- **Estado:** aceptada
- **Fecha:** 2026-12-25

## Contexto

Un analista necesita saber por qué se marca una operación, y quien aprueba el modelo, cuándo no debe fiarse.
Muchas variables son del proveedor y no tienen significado público.

## Decisión

- **SHAP con el algoritmo para árboles,** en log-odds y ajustado a la calibración. La suma de las
  contribuciones es la probabilidad que se muestra, y un test lo comprueba.
- **Se publica también la suma por grupo de variables.** Las variables parecidas se reparten el mérito y su
  orden individual es menos estable.
- **Los ejemplos se eligen con una regla,** no por lo bien que quedan.
- **Fairlearn solo para comparar grupos de operaciones.** No se corrige nada: sin atributos protegidos no se
  puede afirmar que el modelo sea justo o injusto.
- **La Model Card se genera** con las mismas cifras que los informes. El documento de gobernanza se escribe
  a mano, porque contiene decisiones.

## Alternativas

- **LIME:** aproxima el modelo alrededor de cada caso y varía entre ejecuciones. SHAP es exacto para árboles.
- **Importancia de XGBoost:** es inmediata, pero no explica casos concretos ni da dirección.
- **Un modelo interpretable en su lugar:** la regresión logística de la FASE 4 detecta bastante menos fraude.
- **Ajustar umbrales por grupo:** igualaría cifras entre productos sin una razón de negocio o legal.

## Consecuencias

- Una explicación describe el modelo, no la causa del fraude.
- Explicar todas las operaciones tarda minutos; una sola, alrededor de un segundo.
- Una calibración isotónica no se puede explicar así, y el código la rechaza.
