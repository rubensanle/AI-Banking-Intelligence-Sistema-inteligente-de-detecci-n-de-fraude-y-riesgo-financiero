# Modelos de referencia

> Generado con `uv run bankguard baseline-report`. No editar a mano.

Cuatro modelos con ajustes fijos, sin optimizar. La partición de prueba no se ha abierto: se reserva
para evaluar una sola vez el modelo final.

## Cómo se valida

Cada modelo aprende con el pasado y se juzga con las tres semanas siguientes, dejando una de
separación.

| Periodo | Aprende (semanas) | Se juzga | Operaciones | Fraude |
| --- | --- | --- | --- | --- |
| Periodo 1 | 0-7 | 9-11 | 64.287 | 4,0 % |
| Periodo 2 | 0-10 | 12-14 | 71.405 | 3,5 % |
| Periodo 3 | 0-13 | 15-17 | 65.527 | 4,3 % |
| Validación | 0-17 | 19-21 | 57.468 | 3,4 % |

La selección de variables usó las semanas 5 a 17, así que los tres primeros periodos pueden ser algo
optimistas. Validación no intervino en ella.

## Comparación

PR-AUC en cada periodo. El intervalo y el ROC-AUC son de validación. Un orden al azar tendría una
PR-AUC igual a la tasa de fraude.

| Modelo | 1 | 2 | 3 | Validación | Intervalo 95 % | ROC-AUC |
| --- | --- | --- | --- | --- | --- | --- |
| Regresión logística | 0,518 | 0,427 | 0,558 | 0,439 | 0,392 a 0,485 | 0,856 |
| Random Forest | 0,576 | 0,484 | 0,585 | 0,471 | 0,420 a 0,521 | 0,896 |
| LightGBM | 0,603 | 0,523 | 0,621 | 0,522 | 0,473 a 0,566 | 0,904 |
| XGBoost | 0,590 | 0,516 | 0,609 | 0,514 | 0,469 a 0,559 | 0,900 |

![Precisión y fraudes detectados](../figures/models/precision_recall.png)

Diferencia de PR-AUC en validación. Si el intervalo incluye el cero, no se distingue del azar:

| Comparación | Intervalo 95 % |
| --- | --- |
| Random Forest frente a Regresión logística | 0,010 a 0,055 |
| LightGBM frente a Random Forest | 0,036 a 0,064 |
| XGBoost frente a LightGBM | -0,014 a -0,001 |

Los intervalos remuestrean días completos. No recogen la variación entre entrenamientos.

## Capacidad de revisión

Precision@K y Recall@K: el equipo revisa cada día las K operaciones con mayor puntuación. La
capacidad es un supuesto.

| Modelo | K | Precision@K | Recall@K | Importe detectado |
| --- | --- | --- | --- | --- |
| Regresión logística | 50 | 60,8 % | 32,7 % | 26,4 % |
| Regresión logística | 100 | 42,1 % | 45,3 % | 39,8 % |
| Regresión logística | 200 | 27,0 % | 58,1 % | 55,1 % |
| Random Forest | 50 | 63,9 % | 34,4 % | 29,2 % |
| Random Forest | 100 | 43,3 % | 46,6 % | 42,9 % |
| Random Forest | 200 | 27,6 % | 59,4 % | 58,5 % |
| LightGBM | 50 | 67,9 % | 36,5 % | 31,6 % |
| LightGBM | 100 | 46,5 % | 50,0 % | 47,1 % |
| LightGBM | 200 | 30,1 % | 64,8 % | 65,9 % |
| XGBoost | 50 | 68,9 % | 37,0 % | 32,6 % |
| XGBoost | 100 | 46,7 % | 50,2 % | 47,5 % |
| XGBoost | 200 | 29,3 % | 63,0 % | 64,2 % |

![Matrices de confusión con 100 alertas diarias](../figures/models/confusion.png)

## Con un umbral fijo

El umbral es el de mejor F1 en el periodo 3 y se aplica sin cambios a validación.

| Modelo | Umbral | Alertas | Precisión | Fraudes | Importe | Falsos positivos | F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Regresión logística | 0,221 | 1.474 | 51,7 % | 39,0 % | 32,1 % | 1,3 % | 0,445 |
| Random Forest | 0,189 | 1.527 | 52,3 % | 40,9 % | 35,6 % | 1,3 % | 0,459 |
| LightGBM | 0,198 | 1.446 | 58,8 % | 43,5 % | 39,6 % | 1,1 % | 0,500 |
| XGBoost | 0,179 | 1.599 | 55,9 % | 45,8 % | 42,0 % | 1,3 % | 0,503 |

## Frente a las reglas

Cada modelo genera tantas alertas como las reglas en el mismo periodo.

| Sistema | Alertas | Precisión | Fraudes | Importe | Falsos positivos |
| --- | --- | --- | --- | --- | --- |
| Reglas de la FASE 2 | 12.434 | 8,3 % | 53,0 % | 66,2 % | 20,5 % |
| Regresión logística | 12.434 | 11,8 % | 75,4 % | 76,2 % | 19,8 % |
| Random Forest | 12.434 | 13,0 % | 82,9 % | 83,0 % | 19,5 % |
| LightGBM | 12.434 | 13,2 % | 84,1 % | 84,8 % | 19,4 % |
| XGBoost | 12.434 | 13,1 % | 83,2 % | 84,1 % | 19,5 % |

## Efecto del desbalanceo

*Pesos*: los fraudes pesan en conjunto lo mismo que las operaciones legítimas. *Submuestreo*: cinco
legítimas por cada fraude. La diferencia es de PR-AUC respecto al mismo modelo sin tratar. La tasa
real de fraude en validación es del 3,4 %.

| Modelo | Tratamiento | PR-AUC | Diferencia | Puntuación media | Alertas con umbral 0,5 | Precisión | Fraudes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Regresión logística | Sin tratar | 0,439 |  | 3,3 % | 654 | 77,2 % | 25,9 % |
| Regresión logística | Pesos | 0,424 | -0,023 a -0,009 | 26,8 % | 9.172 | 15,1 % | 71,1 % |
| Regresión logística | Submuestreo | 0,432 | -0,012 a -0,003 | 10,2 % | 2.148 | 41,0 % | 45,1 % |
| Random Forest | Sin tratar | 0,471 |  | 3,3 % | 524 | 83,8 % | 22,5 % |
| Random Forest | Pesos | 0,465 | -0,015 a 0,003 | 12,5 % | 1.720 | 47,3 % | 41,7 % |
| Random Forest | Submuestreo | 0,454 | -0,027 a -0,010 | 10,4 % | 1.283 | 56,1 % | 36,9 % |
| LightGBM | Sin tratar | 0,522 |  | 3,0 % | 711 | 84,5 % | 30,8 % |
| LightGBM | Pesos | 0,491 | -0,042 a -0,019 | 21,6 % | 6.248 | 21,7 % | 69,5 % |
| LightGBM | Submuestreo | 0,504 | -0,025 a -0,009 | 8,8 % | 1.691 | 52,2 % | 45,2 % |
| XGBoost | Sin tratar | 0,514 |  | 3,0 % | 680 | 84,6 % | 29,5 % |
| XGBoost | Pesos | 0,477 | -0,051 a -0,022 | 22,2 % | 5.956 | 22,4 % | 68,5 % |
| XGBoost | Submuestreo | 0,491 | -0,034 a -0,012 | 9,0 % | 1.663 | 51,8 % | 44,1 % |

## Primeros 30 días

PR-AUC con todas las operaciones y sin las que tienen el historial incompleto. La diferencia es la
de validación.

| Modelo | Periodo 2 | Periodo 3 | Validación | Diferencia |
| --- | --- | --- | --- | --- |
| Regresión logística | 0,427 → 0,441 | 0,558 → 0,547 | 0,439 → 0,435 | -0,013 a 0,004 |
| LightGBM | 0,523 → 0,509 | 0,621 → 0,598 | 0,522 → 0,520 | -0,011 a 0,009 |

## Errores

Modelo estudiado: LightGBM, el mejor en los periodos anteriores a validación,
con 100 alertas diarias.

| Grupo | Valor | Operaciones | Fraudes | Alertas | Precisión | Detectados |
| --- | --- | --- | --- | --- | --- | --- |
| Producto | C | 5.674 | 709 | 963 | 57,2 % | 77,7 % |
| Producto | H | 1.492 | 80 | 110 | 50,9 % | 70,0 % |
| Producto | R | 2.363 | 102 | 134 | 60,5 % | 79,4 % |
| Producto | S | 1.036 | 86 | 72 | 45,8 % | 38,4 % |
| Producto | W | 46.903 | 975 | 821 | 31,2 % | 26,3 % |
| Importe | Menos de 50 | 18.809 | 711 | 824 | 51,8 % | 60,1 % |
| Importe | 50 a 200 | 28.965 | 834 | 805 | 45,6 % | 44,0 % |
| Importe | 200 a 500 | 7.222 | 284 | 309 | 39,2 % | 42,6 % |
| Importe | 500 o más | 2.472 | 123 | 162 | 38,3 % | 50,4 % |
| Cliente en el entrenamiento | Conocido, con fraude | 1.074 | 557 | 244 | 84,0 % | 36,8 % |
| Cliente en el entrenamiento | Conocido, sin fraude | 25.107 | 15 | 162 | 1,2 % | 13,3 % |
| Cliente en el entrenamiento | Nuevo | 30.657 | 1.354 | 1.683 | 45,6 % | 56,7 % |
| Cliente en el entrenamiento | Sin identificar | 630 | 26 | 11 | 18,2 % | 7,7 % |
| Datos del dispositivo | No | 47.321 | 1.002 | 857 | 31,6 % | 27,1 % |
| Datos del dispositivo | Sí | 10.147 | 950 | 1.243 | 56,8 % | 74,3 % |

![Fraudes detectados en cada grupo](../figures/models/errors.png)

- Fraudes no detectados: 975. De ellos,
  96 tienen una puntuación inferior a la mediana.
- Hay días con más fraudes que revisiones: ni un orden perfecto pasaría del
  93,1 % de los fraudes.
- Falsas alarmas: 1.123. De ellas,
  117 son de clientes aproximados con algún
  fraude etiquetado.

Fraudes según cuántos de los cuatro modelos los detectan:

| Modelos | Fraudes |
| --- | --- |
| 0 | 804 |
| 1 | 144 |
| 2 | 136 |
| 3 | 138 |
| 4 | 730 |
