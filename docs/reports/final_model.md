# Modelo final

> Generado con `uv run bankguard train-final`. No editar a mano.

La elección está en `configs/final_model.json` y se tomó con los datos de
[Selección del modelo final](model_selection.md), antes de abrir la partición de prueba.

## Qué se ha entrenado

- **Modelo:** XGBoost con los ajustes de `configs/tuned_parameters.json`.
- **Aprende de:** todo el pasado, semanas 0 a
  21: 508.215 operaciones y 17.795
  fraudes. Queda una semana de separación.
- **Calibración:** sigmoide, aprendida con las predicciones de
  validación de un modelo que no había visto ese periodo.
- **Se prueba con:** semanas 23 a 26
  (22 días).

## Resultado

| Periodo | Operaciones | Fraude | PR-AUC | Intervalo 95 % | ROC-AUC |
| --- | --- | --- | --- | --- | --- |
| Validación | 57.468 | 3,4 % | 0,559 | 0,509 a 0,604 | 0,921 |
| Prueba | 61.585 | 3,7 % | 0,575 | 0,528 a 0,612 | 0,922 |

En validación, el modelo aprende de las semanas 0 a 17. El periodo de prueba no
influyó en ninguna decisión.

## Probabilidades

| Periodo | Brier | Pérdida log. | Error | Media predicha | Media real |
| --- | --- | --- | --- | --- | --- |
| Validación | 0,0210 | 0,0853 | 0,4 % | 3,6 % | 3,4 % |
| Prueba | 0,0222 | 0,0903 | 0,4 % | 4,0 % | 3,7 % |

![Probabilidad predicha y fraude observado](../figures/models/final_reliability.png)

## Alertas en el periodo de prueba

Con 100 revisiones diarias se detecta el 53,6 % de los fraudes y el
48,8 % de su importe, con una precisión del
55,5 %.

![Fraudes de cada día y detectados con 100 revisiones](../figures/models/final_days.png)

Las reglas de la FASE 2 generan 15.729 alertas y detectan el
60,6 % de los fraudes. Con las mismas alertas, el modelo detecta el
89,1 %.

| Umbral | Alertas al día | Precisión | Fraudes | Importe | Falsos positivos |
| --- | --- | --- | --- | --- | --- |
| 2,0 % | 729 | 12,7 % | 89,3 % | 90,1 % | 23,6 % |
| 5,0 % | 337 | 24,1 % | 78,5 % | 79,0 % | 9,5 % |
| 10,0 % | 193 | 36,4 % | 67,9 % | 68,4 % | 4,6 % |
| 20,0 % | 111 | 52,7 % | 56,5 % | 51,5 % | 1,9 % |
| 30,0 % | 82 | 63,1 % | 49,8 % | 43,4 % | 1,1 % |
| 50,0 % | 56 | 77,1 % | 41,9 % | 34,2 % | 0,5 % |
| 70,0 % | 44 | 83,1 % | 35,2 % | 27,7 % | 0,3 % |
| 90,0 % | 29 | 87,2 % | 24,5 % | 15,4 % | 0,1 % |

## Coste simulado

**Los costes son supuestos** de `configs/economics.yaml`. Porcentajes respecto a no revisar nada.

| Alertas al día | Precisión | Fraudes | Importe | Base | Revisión cara | Fricción alta | Recuperación parcial |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 | 86,4 % | 20,9 % | 13,8 % | 87,7 % | 89,1 % | 88,3 % | 93,6 % |
| 50 | 77,2 % | 37,3 % | 28,9 % | 75,1 % | 77,9 % | 77,0 % | 87,1 % |
| 75 | 65,5 % | 47,4 % | 40,4 % | 66,4 % | 70,6 % | 70,7 % | 82,9 % |
| 100 | 55,5 % | 53,6 % | 48,8 % | 60,9 % | 66,4 % | 68,3 % | 80,6 % |
| 150 | 43,2 % | 62,7 % | 60,6 % | 54,2 % | 62,5 % | 68,4 % | 78,5 % |
| 200 | 35,2 % | 67,9 % | 68,4 % | 51,2 % | 62,3 % | 72,8 % | 78,6 % |
| 300 | 26,2 % | 76,0 % | 77,4 % | 51,1 % | 67,8 % | 88,0 % | 82,0 % |
| 400 | 20,8 % | 80,5 % | 81,5 % | 55,5 % | 77,7 % | 108,2 % | 88,0 % |
| 600 | 14,9 % | 86,2 % | 86,7 % | 67,1 % | 100,4 % | 152,2 % | 101,7 % |
| 800 | 11,7 % | 90,3 % | 91,9 % | 78,9 % | 123,3 % | 196,6 % | 115,6 % |

Políticas en el escenario base, en miles de USD simulados durante el periodo de prueba. El umbral se
aprende en validación.

| Política | Alertas al día | Precisión | Fraudes | Importe | Revisión | Falsas alarmas | Fraude no evitado | Total | Frente a no revisar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No revisar nada | 0 |  | 0,0 % | 0,0 % | 0,0 | 0,0 | 396,2 | 396,2 | 100,0 % |
| Reglas de la FASE 2 | 715 | 8,8 % | 60,6 % | 73,3 % | 78,6 | 143,5 | 140,0 | 362,2 | 91,4 % |
| Umbral de menor coste | 246 | 30,6 % | 72,7 % | 73,7 % | 27,1 | 37,6 | 133,8 | 198,4 | 50,1 % |
| Beneficio esperado positivo | 215 | 31,1 % | 64,7 % | 82,2 % | 23,7 | 32,6 | 110,1 | 166,4 | 42,0 % |
| 100 al día por probabilidad | 100 | 55,5 % | 53,6 % | 48,8 % | 11,0 | 9,8 | 220,3 | 241,1 | 60,9 % |
| 100 al día por beneficio esperado | 100 | 44,5 % | 43,0 % | 66,4 % | 11,0 | 12,2 | 169,1 | 192,3 | 48,5 % |

| Política | Base | Revisión cara | Fricción alta | Recuperación parcial |
| --- | --- | --- | --- | --- |
| Reglas de la FASE 2 | 91,4 % | 131,1 % | 200,1 % | 120,1 % |
| Umbral de menor coste | 50,1 % | 61,5 % | 66,8 % | 78,0 % |
| Beneficio esperado positivo | 42,0 % | 51,5 % | 58,2 % | 72,4 % |
| 100 al día por probabilidad | 60,9 % | 66,4 % | 68,3 % | 80,6 % |
| 100 al día por beneficio esperado | 48,5 % | 54,2 % | 58,6 % | 74,6 % |
