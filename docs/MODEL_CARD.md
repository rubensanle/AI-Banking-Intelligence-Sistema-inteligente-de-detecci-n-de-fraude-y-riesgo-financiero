# Model Card: BANKGUARD, probabilidad de fraude

> Generada con `uv run bankguard explain-report`. No editar a mano.

## Resumen

| | |
| --- | --- |
| Tipo | XGBoost, calibración sigmoide |
| Salida | Probabilidad de que una operación sea fraude, de 0 a 1 |
| Entrada | 280 variables de la operación y del historial anterior a ella |
| Entrenado con | 508.215 operaciones, semanas 0 a 21 de IEEE-CIS |
| Huella del modelo | `a3436c0d22df23dd` |
| Huella de los datos | `1772453667729133` |
| Estado | Demostración educativa. No validado para uso real |

## Uso previsto

- **Para qué:** ordenar operaciones para que un analista revise primero las de mayor riesgo.
- **Quién decide:** siempre una persona. El modelo no bloquea operaciones.
- **Para qué no:** denegar servicios, evaluar la solvencia, juzgar a un cliente o actuar sin
  revisión. Tampoco para datos distintos de los de entrenamiento sin volver a validarlo.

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
