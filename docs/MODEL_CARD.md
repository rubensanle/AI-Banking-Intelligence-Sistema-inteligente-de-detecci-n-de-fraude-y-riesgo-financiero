# Model Card: BANKGUARD, probabilidad de fraude

> Generada con `uv run bankguard explain-report`. No editar a mano.

## Resumen

| | |
| --- | --- |
| Tipo | XGBoost, calibración sigmoide |
| Salida | Probabilidad de que una operación sea fraude, de 0 a 1 |
| Entrada | 280 variables de la operación y del historial anterior a ella |
| Entrenado con | 508.215 operaciones, semanas 0 a 21 de IEEE-CIS |
| Quién la mantiene | El autor del repositorio, sin un equipo de validación independiente |
| Huella del modelo | `a3436c0d22df23dd` |
| Huella de los datos | `1772453667729133` |
| Estado | Demostración educativa. No validado para uso real |

## Uso previsto

- **Para qué:** ordenar operaciones para que un analista revise primero las de mayor riesgo.
- **Quién decide:** siempre una persona. El modelo no bloquea operaciones.
- **Para qué no:** denegar servicios, evaluar la solvencia, juzgar a un cliente o actuar sin
  revisión. Tampoco para datos distintos de los de entrenamiento sin volver a validarlo.

## Datos

- **Origen:** IEEE-CIS Fraud Detection, público y anónimo. No contiene nombres ni direcciones
  completas.
- **Orden temporal:** el modelo aprende del pasado y se prueba con semanas posteriores, con una de
  separación. Ninguna variable usa operaciones futuras ni etiquetas de fraude anteriores.
- **Selección:** se conservan 280 de 464 variables, con reglas fijadas
  antes de la prueba. Ver el [análisis de variables](reports/feature_analysis.md).

## Rendimiento

Partición de prueba: semanas 23 a 26,
61.585 operaciones y 2.277 fraudes que no influyeron en
ninguna decisión.

| Métrica | Valor |
| --- | --- |
| PR-AUC (intervalo 95 %) | 0,575 (0,528 a 0,612) |
| PR-AUC de un orden al azar | 0,037 |
| ROC-AUC | 0,922 |
| Precisión con 100 revisiones al día | 55,5 % |
| Fraudes detectados con 100 revisiones al día | 53,6 % |
| Importe detectado con 100 revisiones al día | 48,8 % |
| Falsos positivos con 100 revisiones al día | 1,7 % |
| Probabilidad media predicha y tasa real | 4,0 % y 3,7 % |

## Qué significa la probabilidad

Operaciones de la prueba, ordenadas por la probabilidad que da el modelo:

| Operaciones | Predicho | Fraude real |
| --- | --- | --- |
| 41.423 | 0,6 % | 0,4 % |
| 10.688 | 2,3 % | 2,1 % |
| 4.538 | 5,5 % | 5,8 % |
| 2.121 | 11,7 % | 11,6 % |
| 1.090 | 22,7 % | 22,5 % |
| 594 | 41,7 % | 36,5 % |
| 351 | 70,4 % | 67,2 % |
| 276 | 89,6 % | 80,8 % |
| 255 | 97,3 % | 85,5 % |
| 249 | 99,6 % | 90,4 % |

La media es correcta, pero **las probabilidades más altas están infladas**: donde el modelo dice
de media un 99,6 %, el fraude real es del 90,4 %. Un
«100 %» en pantalla es un redondeo, no una certeza. No afecta al orden de las revisiones, pero sí a
un cálculo de dinero en ese tramo. No se ha corregido porque se vio en la prueba, y ajustarlo con
ella la invalidaría.

## Diferencias entre grupos

Distancia entre el grupo mejor y el peor, solo entre los que tienen fraudes suficientes. No hay
atributos protegidos en los datos: **la equidad entre personas no se puede evaluar.**

| Comparación | Fraudes detectados | Falsos positivos |
| --- | --- | --- |
| Producto | 53,8 puntos | 5,6 puntos |
| Tipo de tarjeta | 23,1 puntos | 3,2 puntos |
| Dispositivo | 49,7 puntos | 4,8 puntos |
| Email del comprador | 48,8 puntos | 3,1 puntos |

## Limitaciones

- El 74,4 % del peso de las decisiones procede de variables cuyo significado
  no publica el proveedor. Se pueden medir, pero no auditar.
- Los datos son de una sola empresa de pagos en línea, de unos seis meses, y no indican país ni año.
- Con 100 revisiones diarias se escapa el 46,4 % de los fraudes. El modelo no
  sustituye a otros controles.
- Detecta peor el fraude sin datos del dispositivo y el del producto W.
- Las etiquetas pueden tener errores y no se sabe cuándo se confirmó cada fraude.
- El cliente es una aproximación: el dataset no lo identifica.
- El fraude cambia. El rendimiento debe vigilarse y el modelo, reentrenarse.

## Vigilancia y vuelta atrás

- `bankguard monitor` compara los datos y las predicciones nuevas con los de un periodo de
  referencia. Ver la [vigilancia](reports/monitoring.md).
- El rendimiento solo se juzga con etiquetas suficientes. Sin ellas, la respuesta es «no se puede
  saber».
- `bankguard models` muestra las versiones guardadas y `bankguard activate-model` activa otra.
- Si el modelo se para, quedan las reglas del almacén, que no dependen de él.

## Ajustes

| Ajuste | Valor |
| --- | --- |
| `max_depth` | 10 |
| `min_child_weight` | 1,4889 |
| `colsample_bytree` | 0,4470 |
| `subsample` | 0,9902 |
| `reg_lambda` | 1,7864 |
| `learning_rate` | 0,0300 |
| `n_estimators` | 479 |

Más detalle en [Explicabilidad y errores](reports/explainability.md), [Modelo
final](reports/final_model.md) y [Gobernanza](governance.md).
