# Contraste con otros datos

> Generado con `uv run bankguard benchmark`. No editar a mano.

Dos datasets que no se mezclan con IEEE-CIS ni cambian el modelo final. Sirven para saber si las
conclusiones sobre el método se repiten con otros datos.

## Credit Card Fraud Detection

Pagos reales de tarjetas europeas durante dos días. Las variables V1 a V28 están transformadas y no
se pueden interpretar.

- **Contenido:** 284.807 operaciones. Se apartan 1.081
  copias exactas y quedan 473 fraudes, el 0,17 %.
- **Cómo se valida:** se aprende del primer día (272 fraudes) y se
  juzga el segundo (201 fraudes).
- **Modelos:** los cuatro de referencia, con el mismo código y los mismos ajustes que en IEEE-CIS.

### Comparación de modelos

PR-AUC de cada modelo sin tratar el desbalanceo. Las cifras de un dataset no se comparan con las del
otro: cambian el problema y la tasa de fraude.

| Modelo | IEEE-CIS | Tarjetas | Intervalo 95 % | Fraudes en las 100 primeras |
| --- | --- | --- | --- | --- |
| Regresión logística | 0,439 | 0,785 | 0,687 a 0,852 | 98 |
| Random Forest | 0,471 | 0,779 | 0,685 a 0,853 | 94 |
| LightGBM | 0,522 | 0,527 | 0,406 a 0,641 | 76 |
| XGBoost | 0,514 | 0,735 | 0,649 a 0,808 | 91 |

### ¿Ayuda equilibrar las clases?

Diferencia de PR-AUC respecto al mismo modelo sin tratar, con su intervalo del 95 %.

| Modelo | Tratamiento | IEEE-CIS | Tarjetas |
| --- | --- | --- | --- |
| Regresión logística | Pesos | Empeora (-0,023 a -0,009) | Empeora (-0,120 a -0,025) |
| Regresión logística | Submuestreo | Empeora (-0,012 a -0,003) | No se distingue (-0,018 a 0,029) |
| Random Forest | Pesos | No se distingue (-0,015 a 0,003) | No se distingue (-0,011 a 0,043) |
| Random Forest | Submuestreo | Empeora (-0,027 a -0,010) | No se distingue (-0,002 a 0,045) |
| LightGBM | Pesos | Empeora (-0,042 a -0,019) | Mejora (0,166 a 0,330) |
| LightGBM | Submuestreo | Empeora (-0,025 a -0,009) | Mejora (0,175 a 0,329) |
| XGBoost | Pesos | Empeora (-0,051 a -0,022) | No se distingue (-0,003 a 0,052) |
| XGBoost | Submuestreo | Empeora (-0,034 a -0,012) | No se distingue (-0,012 a 0,045) |

**Por qué LightGBM es distinto.** Sus ajustes de partida permiten hojas con un peso casi nulo. Con
tan poco fraude, eso lo desestabiliza. Con el límite que XGBoost usa de serie, y sin equilibrar, su
PR-AUC pasa de 0,527 a
0,773. Frente a esa versión:

| Tratamiento | Diferencia de PR-AUC |
| --- | --- |
| Pesos | No se distingue (-0,021 a 0,014) |
| Submuestreo | No se distingue (-0,026 a 0,031) |

Esta prueba se decidió después de ver el resultado anterior. Lo explica, pero no lo confirma con
datos nuevos.

### ¿Cuánto engaña una partición al azar?

Los mismos modelos con las operaciones repartidas al azar en dos grupos del mismo tamaño que los dos
días. Se repite 5 veces.

| Modelo | Orden temporal | Al azar, media | Al azar, rango |
| --- | --- | --- | --- |
| Regresión logística | 0,785 | 0,789 | 0,760 a 0,803 |
| Random Forest | 0,779 | 0,830 | 0,815 a 0,844 |
| LightGBM | 0,527 | 0,365 | 0,220 a 0,734 |
| XGBoost | 0,735 | 0,856 | 0,846 a 0,862 |

## PaySim

**Datos sintéticos:** los escribió un simulador de dinero móvil. No se entrena ningún modelo con
ellos, y este es el motivo:

- Son 6.362.620 operaciones y 8.213 fraudes.
- Una sola condición, vaciar la cuenta de origen en una transferencia o una retirada, marca
  8.034 operaciones. **El 100,0 % son fraude**, y
  así se detecta el 97,8 % de los fraudes.
- Los fraudes de cada día van de 216 a
  320, haya la actividad que haya: 271 de
  574.255 operaciones el día más activo y 272 de
  272 el más tranquilo.

Un modelo obtendría cifras casi perfectas por aprender cómo está escrito el simulador, no por
detectar fraude.

## Límites

- Dos días no permiten separar una semana entre aprender y juzgar, como en IEEE-CIS.
- Con 201 fraudes para juzgar, los intervalos son anchos. Además,
  remuestrean horas y no recogen la variación entre entrenamientos.
- Los ajustes son los de partida. No se concluye que un algoritmo sea mejor que otro.
