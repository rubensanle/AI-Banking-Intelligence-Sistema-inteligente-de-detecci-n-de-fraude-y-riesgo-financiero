# Selección del modelo final

> Generado con `uv run bankguard selection-report`. No editar a mano.

Todo lo que sigue usa los periodos anteriores a la prueba. La partición de prueba se abre después,
con la decisión ya tomada: ver [Modelo final](final_model.md).

## Búsqueda de ajustes

Optuna prueba combinaciones y las puntúa con la PR-AUC media de los tres periodos anteriores a
validación. La primera prueba son los ajustes de la FASE 4. *Rápida* es el mejor resultado con pasos
grandes; *Final*, con los mismos ajustes y pasos más pequeños, si mejora.

| Modelo | Pruebas | Interrumpidas | Minutos | Primera | Rápida | Final |
| --- | --- | --- | --- | --- | --- | --- |
| LightGBM | 30 | 10 | 29 | 0,5631 | 0,5888 | 0,5983 |
| XGBoost | 30 | 11 | 48 | 0,5831 | 0,5925 | 0,5981 |

![Resultado de cada prueba](../figures/models/search.png)

| Modelo | Ajuste | Valor |
| --- | --- | --- |
| LightGBM | `num_leaves` | 117 |
| LightGBM | `min_child_samples` | 120 |
| LightGBM | `colsample_bytree` | 0,7055 |
| LightGBM | `subsample` | 0,8358 |
| LightGBM | `reg_lambda` | 0,0046 |
| LightGBM | `learning_rate` | 0,0300 |
| LightGBM | `n_estimators` | 292 |
| XGBoost | `max_depth` | 10 |
| XGBoost | `min_child_weight` | 1,4889 |
| XGBoost | `colsample_bytree` | 0,4470 |
| XGBoost | `subsample` | 0,9902 |
| XGBoost | `reg_lambda` | 1,7864 |
| XGBoost | `learning_rate` | 0,0300 |
| XGBoost | `n_estimators` | 479 |

## Comparación de modelos

PR-AUC en cada periodo. La diferencia es la de validación respecto al LightGBM de la FASE 4.

| Modelo | 1 | 2 | 3 | Validación | Diferencia (95 %) | Fraudes con 100 |
| --- | --- | --- | --- | --- | --- | --- |
| LightGBM de la FASE 4 | 0,603 | 0,523 | 0,621 | 0,522 |  | 50,0 % |
| LightGBM optimizado | 0,618 | 0,541 | 0,635 | 0,550 | 0,020 a 0,037 | 52,6 % |
| XGBoost optimizado | 0,619 | 0,540 | 0,636 | 0,559 | 0,026 a 0,048 | 53,8 % |
| Media de los dos | 0,623 | 0,545 | 0,640 | 0,559 | 0,027 a 0,046 | 53,4 % |

## Estrategias de entrenamiento

XGBoost optimizado, cambiando solo de qué aprende. La diferencia es respecto a la
primera fila. Las otras semillas miden cuánto cambia el resultado por azar.

| Modelo | 1 | 2 | 3 | Validación | Diferencia (95 %) | Fraudes con 100 |
| --- | --- | --- | --- | --- | --- | --- |
| Todo el pasado | 0,619 | 0,540 | 0,636 | 0,559 | 0,000 a 0,000 | 53,8 % |
| Últimas 8 semanas |  | 0,538 | 0,617 | 0,557 | -0,010 a 0,006 | 53,0 % |
| Peso a la mitad cada 6 semanas |  | 0,544 | 0,639 | 0,566 | 0,000 a 0,014 | 54,0 % |
| Más peso al fraude (raíz) |  | 0,519 | 0,620 | 0,543 | -0,022 a -0,010 | 52,2 % |
| Submuestreo (5 a 1) |  | 0,523 | 0,619 | 0,530 | -0,038 a -0,020 | 52,0 % |
| Otra semilla (1) | 0,609 | 0,540 | 0,640 | 0,556 | -0,009 a 0,002 | 53,3 % |
| Otra semilla (2) | 0,613 | 0,535 | 0,636 | 0,554 | -0,011 a -0,000 | 53,1 % |

## Calibración

La corrección se aprende en un periodo y se mide en el siguiente. En Brier, pérdida logarítmica y
error, menos es mejor. *Error* es la distancia media entre la probabilidad predicha y la tasa real.

| Método | Se mide en | Brier | Pérdida log. | Error | Media predicha | Media real |
| --- | --- | --- | --- | --- | --- | --- |
| Sin calibrar | Periodo 2 | 0,0225 | 0,0945 | 1,0 % | 2,5 % | 3,5 % |
| Sigmoide | Periodo 2 | 0,0221 | 0,0920 | 0,3 % | 3,8 % | 3,5 % |
| Isotónica | Periodo 2 | 0,0221 | 0,0926 | 0,4 % | 3,9 % | 3,5 % |
| Sin calibrar | Periodo 3 | 0,0242 | 0,0966 | 1,1 % | 3,3 % | 4,3 % |
| Sigmoide | Periodo 3 | 0,0234 | 0,0937 | 0,5 % | 4,3 % | 4,3 % |
| Isotónica | Periodo 3 | 0,0234 | 0,0939 | 0,4 % | 4,3 % | 4,3 % |
| Sin calibrar | Validación | 0,0214 | 0,0869 | 0,9 % | 2,7 % | 3,4 % |
| Sigmoide | Validación | 0,0210 | 0,0853 | 0,4 % | 3,6 % | 3,4 % |
| Isotónica | Validación | 0,0211 | 0,0852 | 0,3 % | 3,7 % | 3,4 % |

![Probabilidad predicha y fraude observado en validación](../figures/models/reliability.png)

## Umbrales

XGBoost con calibración sigmoide, en validación. El
umbral es una probabilidad.

| Umbral | Alertas al día | Precisión | Fraudes | Importe | Falsos positivos |
| --- | --- | --- | --- | --- | --- |
| 2,0 % | 726 | 11,5 % | 89,9 % | 91,3 % | 24,3 % |
| 5,0 % | 320 | 22,2 % | 76,4 % | 78,3 % | 9,4 % |
| 10,0 % | 174 | 34,6 % | 64,6 % | 64,8 % | 4,3 % |
| 20,0 % | 91 | 53,3 % | 52,5 % | 50,7 % | 1,6 % |
| 30,0 % | 66 | 64,1 % | 45,4 % | 43,1 % | 0,9 % |
| 50,0 % | 43 | 79,3 % | 37,0 % | 32,7 % | 0,3 % |
| 70,0 % | 32 | 86,6 % | 30,1 % | 23,3 % | 0,2 % |
| 90,0 % | 21 | 91,5 % | 20,5 % | 14,1 % | 0,1 % |

## Capacidad y coste

**Los costes son supuestos** de `configs/economics.yaml`, no datos. Sirven para comparar políticas,
no para estimar ahorros reales.

| Escenario | Revisar una alerta | Falsa alarma | Gestión de un fraude | Pérdida evitada al revisar |
| --- | --- | --- | --- | --- |
| Base | 5 USD | 10 USD | 20 USD | 90,0 % |
| Revisión cara | 15 USD | 10 USD | 20 USD | 90,0 % |
| Fricción alta | 5 USD | 40 USD | 20 USD | 90,0 % |
| Recuperación parcial | 5 USD | 10 USD | 20 USD | 50,0 % |

Coste simulado en validación según las alertas revisadas cada día, respecto a no revisar nada:

| Alertas al día | Precisión | Fraudes | Importe | Base | Revisión cara | Fricción alta | Recuperación parcial |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 | 86,5 % | 23,3 % | 17,9 % | 84,3 % | 85,9 % | 85,0 % | 91,7 % |
| 50 | 70,9 % | 38,1 % | 34,9 % | 70,7 % | 73,9 % | 73,5 % | 84,8 % |
| 75 | 58,3 % | 47,0 % | 44,5 % | 64,0 % | 68,6 % | 69,8 % | 81,9 % |
| 100 | 50,0 % | 53,8 % | 52,3 % | 59,0 % | 65,2 % | 68,3 % | 80,0 % |
| 150 | 38,2 % | 61,6 % | 61,2 % | 55,3 % | 64,7 % | 72,7 % | 79,8 % |
| 200 | 31,3 % | 67,4 % | 67,1 % | 54,3 % | 66,8 % | 80,0 % | 81,2 % |
| 300 | 23,4 % | 75,5 % | 77,1 % | 54,4 % | 73,1 % | 97,3 % | 85,2 % |
| 400 | 18,7 % | 80,5 % | 82,3 % | 58,8 % | 83,7 % | 119,6 % | 91,7 % |
| 600 | 13,5 % | 87,3 % | 87,6 % | 72,2 % | 109,5 % | 169,1 % | 107,2 % |
| 800 | 10,6 % | 91,1 % | 92,7 % | 86,2 % | 136,0 % | 219,8 % | 123,2 % |

![Fraude detectado y coste según la capacidad](../figures/models/capacity.png)

## Políticas de alerta

Escenario base, en miles de USD simulados durante las tres semanas de validación. El umbral se
aprende en el periodo 3.

| Política | Alertas al día | Precisión | Fraudes | Importe | Revisión | Falsas alarmas | Fraude no evitado | Total | Frente a no revisar |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No revisar nada | 0 |  | 0,0 % | 0,0 % | 0,0 | 0,0 | 337,3 | 337,3 | 100,0 % |
| Reglas de la FASE 2 | 592 | 8,3 % | 53,0 % | 66,2 % | 62,2 | 114,0 | 140,9 | 317,1 | 94,0 % |
| Umbral de menor coste | 274 | 24,8 % | 73,0 % | 74,5 % | 28,7 | 43,2 | 111,6 | 183,6 | 54,4 % |
| Beneficio esperado positivo | 205 | 28,4 % | 62,5 % | 78,5 % | 21,5 | 30,8 | 104,5 | 156,8 | 46,5 % |
| 100 al día por probabilidad | 100 | 50,0 % | 53,8 % | 52,3 % | 10,5 | 10,5 | 178,0 | 199,0 | 59,0 % |
| 100 al día por beneficio esperado | 100 | 40,3 % | 43,3 % | 64,0 % | 10,5 | 12,5 | 150,1 | 173,2 | 51,3 % |

Coste respecto a no revisar nada en cada escenario:

| Política | Base | Revisión cara | Fricción alta | Recuperación parcial |
| --- | --- | --- | --- | --- |
| Reglas de la FASE 2 | 94,0 % | 130,9 % | 195,4 % | 119,9 % |
| Umbral de menor coste | 54,4 % | 65,9 % | 73,2 % | 80,3 % |
| Beneficio esperado positivo | 46,5 % | 57,6 % | 61,0 % | 75,7 % |
| 100 al día por probabilidad | 59,0 % | 65,2 % | 68,3 % | 80,0 % |
| 100 al día por beneficio esperado | 51,3 % | 57,8 % | 62,3 % | 75,9 % |
