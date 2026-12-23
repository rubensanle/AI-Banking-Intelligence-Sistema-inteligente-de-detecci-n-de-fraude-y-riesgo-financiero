# Consultas analíticas

> Generado con `uv run bankguard warehouse-report`. No editar a mano.

## Volumen de operaciones

**¿Cuántas operaciones e importe hay en cada periodo y cuál es el ritmo diario?**

| Periodo | Días | Operaciones | Importe | Operaciones por día | Día de menos volumen | Día de más volumen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 182 | 590.540 | 79.738.949 | 3.245 | 2.048 | 6.852 |
| test | 183 | 506.691 | 68.264.233 | 2.769 | 1.699 | 6.784 |

Consulta: [01_volumen.sql](../../sql/analytics/01_volumen.sql)

## Tasa de fraude por producto

**¿Qué parte de las operaciones y del dinero es fraude, en total y por producto?**

Solo operaciones etiquetadas. El total sale de la misma consulta, con ROLLUP.

| Producto | Operaciones | Fraudes | Tasa (%) | Tasa por importe (%) | Importe defraudado |
| --- | ---: | ---: | ---: | ---: | ---: |
| Total | 590.540 | 20.663 | 3,50 | 3,87 | 3.083.845 |
| W | 439.670 | 8.969 | 2,04 | 3,05 | 2.054.325 |
| C | 68.519 | 8.008 | 11,69 | 13,32 | 391.421 |
| R | 37.699 | 1.426 | 3,78 | 5,49 | 348.050 |
| H | 33.024 | 1.574 | 4,77 | 10,21 | 246.632 |
| S | 11.628 | 686 | 5,90 | 6,20 | 43.416 |

Consulta: [02_tasa_de_fraude.sql](../../sql/analytics/02_tasa_de_fraude.sql)

## Importe medio y mediano

**¿Son distintos los importes de las operaciones fraudulentas?**

La mediana y el percentil 95 resisten mejor que la media los importes extremos.

| Producto | Clase | Operaciones | Media | Mediana | Percentil 95 |
| --- | --- | ---: | ---: | ---: | ---: |
| C | Legítima | 60.511 | 42,08 | 30,78 | 116,13 |
| C | Fraude | 8.008 | 48,88 | 34,80 | 135,50 |
| H | Legítima | 31.450 | 68,99 | 50,00 | 150,00 |
| H | Fraude | 1.574 | 156,69 | 150,00 | 450,00 |
| R | Legítima | 36.273 | 165,33 | 125,00 | 400,00 |
| R | Fraude | 1.426 | 244,07 | 200,00 | 500,00 |
| S | Legítima | 10.942 | 60,08 | 35,00 | 150,00 |
| S | Fraude | 686 | 63,29 | 35,00 | 200,00 |
| W | Legítima | 430.701 | 151,58 | 77,95 | 499,95 |
| W | Fraude | 8.969 | 229,05 | 117,00 | 884,00 |

Consulta: [03_importe_medio.sql](../../sql/analytics/03_importe_medio.sql)

## Distribución horaria

**¿A qué horas se concentran las operaciones y a cuáles el riesgo?**

Hora según el reloj del dataset. La zona horaria no se conoce.

| Hora | Operaciones | Parte del volumen (%) | Tasa (%) | Parte del fraude (%) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 37.795 | 6,40 | 3,14 | 5,74 |
| 1 | 32.797 | 5,55 | 3,13 | 4,97 |
| 2 | 26.732 | 4,53 | 3,75 | 4,85 |
| 3 | 20.802 | 3,52 | 3,83 | 3,86 |
| 4 | 14.839 | 2,51 | 5,19 | 3,73 |
| 5 | 9.701 | 1,64 | 7,03 | 3,30 |
| 6 | 6.007 | 1,02 | 7,77 | 2,26 |
| 7 | 3.704 | 0,63 | 10,61 | 1,90 |
| 8 | 2.591 | 0,44 | 9,30 | 1,17 |
| 9 | 2.479 | 0,42 | 9,00 | 1,08 |
| 10 | 3.627 | 0,61 | 5,32 | 0,93 |
| 11 | 6.827 | 1,16 | 3,88 | 1,28 |
| 12 | 12.451 | 2,11 | 3,04 | 1,83 |
| 13 | 20.315 | 3,44 | 2,29 | 2,25 |
| 14 | 28.328 | 4,80 | 2,42 | 3,32 |
| 15 | 33.859 | 5,73 | 2,54 | 4,16 |
| 16 | 38.698 | 6,55 | 2,95 | 5,53 |
| 17 | 40.723 | 6,90 | 3,15 | 6,21 |
| 18 | 41.639 | 7,05 | 3,52 | 7,10 |
| 19 | 42.115 | 7,13 | 3,47 | 7,08 |
| 20 | 41.782 | 7,08 | 3,43 | 6,93 |
| 21 | 41.641 | 7,05 | 3,40 | 6,85 |
| 22 | 41.139 | 6,97 | 3,27 | 6,51 |
| 23 | 39.949 | 6,76 | 3,70 | 7,15 |

Consulta: [04_distribucion_horaria.sql](../../sql/analytics/04_distribucion_horaria.sql)

## Categorías con más riesgo

**¿Qué categorías tienen más fraude que la media, y cuánto fraude reúnen?**

Se excluyen las categorías con menos de 1.000 operaciones, por su incertidumbre, y las desconocidas. Los segmentos se solapan, así que sus partes no se suman.

| Segmento | Categoría | Operaciones | Tasa (%) | Veces la media | Parte del fraude (%) |
| --- | --- | ---: | ---: | ---: | ---: |
| product | C | 68.519 | 11,69 | 3,34 | 38,8 |
| device type | mobile | 55.645 | 10,17 | 2,91 | 27,4 |
| operating system | android | 6.303 | 8,60 | 2,46 | 2,6 |
| card network | discover | 6.651 | 7,73 | 2,21 | 2,5 |
| operating system | linux | 1.136 | 7,48 | 2,14 | 0,4 |
| card type | credit | 148.986 | 6,68 | 1,91 | 48,2 |
| device type | desktop | 85.165 | 6,52 | 1,86 | 26,9 |
| operating system | ios | 19.782 | 6,27 | 1,79 | 6,0 |
| product | S | 11.628 | 5,90 | 1,69 | 3,3 |
| purchaser email provider | microsoft | 59.477 | 5,33 | 1,52 | 15,3 |
| product | H | 33.024 | 4,77 | 1,36 | 7,6 |
| purchaser email provider | google | 228.851 | 4,35 | 1,24 | 48,2 |
| product | R | 37.699 | 3,78 | 1,08 | 6,9 |

Consulta: [05_segmentos_de_riesgo.sql](../../sql/analytics/05_segmentos_de_riesgo.sql)

## Distribución de las operaciones sospechosas

**¿Aumenta el fraude cuando una operación cumple más reglas a la vez?**

Una operación es sospechosa si cumple al menos una regla de alerta.

| Reglas cumplidas | Operaciones | Parte del total (%) | Fraudes | Tasa (%) | Importe medio |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 447.247 | 75,74 | 8.926 | 2,00 | 91,30 |
| 1 | 111.380 | 18,86 | 9.504 | 8,53 | 189,04 |
| 2 | 30.804 | 5,22 | 2.170 | 7,04 | 545,41 |
| 3 | 1.107 | 0,19 | 63 | 5,69 | 944,00 |
| 4 | 2 | 0,00 | 0 | 0,00 | 2.121,00 |

Consulta: [06_operaciones_sospechosas.sql](../../sql/analytics/06_operaciones_sospechosas.sql)

## Rendimiento de las reglas de alerta

**¿Cuánto fraude detecta cada regla y cuántas alertas exige?**

Es la referencia que deberá superar el modelo de la FASE 4. Una operación puede cumplir varias reglas.

| Regla | Alertas | Operaciones alertadas (%) | Precisión (%) | Fraudes detectados (%) | Importe detectado (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| missing address | 65.706 | 11,13 | 11,78 | 37,46 | 12,34 |
| velocity | 32.874 | 5,57 | 7,51 | 11,94 | 8,41 |
| new client | 53.413 | 9,04 | 5,01 | 12,95 | 35,00 |
| high amount | 24.324 | 4,12 | 4,72 | 5,56 | 32,71 |
| any rule | 143.293 | 24,26 | 8,19 | 56,80 | 67,27 |

Consulta: [07_rendimiento_de_reglas.sql](../../sql/analytics/07_rendimiento_de_reglas.sql)

## Evolución semanal del fraude

**¿Cómo cambia la tasa de una semana a otra?**

La media móvil pondera por operaciones. Se excluye la última semana, que está incompleta.

| Semana | Operaciones | Tasa (%) | Cambio (puntos) | Media móvil de 4 semanas (%) | Importe defraudado |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 23.810 | 2,81 |  | 2,81 | 93.633 |
| 1 | 27.803 | 2,61 | -0,19 | 2,70 | 108.406 |
| 2 | 34.470 | 2,55 | -0,06 | 2,64 | 108.110 |
| 3 | 37.251 | 1,85 | -0,70 | 2,40 | 90.119 |
| 4 | 24.041 | 3,82 | 1,97 | 2,60 | 128.119 |
| 5 | 21.868 | 3,83 | 0,01 | 2,83 | 125.444 |
| 6 | 20.392 | 3,86 | 0,03 | 3,12 | 102.879 |
| 7 | 20.025 | 4,12 | 0,26 | 3,90 | 115.487 |
| 8 | 20.246 | 4,55 | 0,43 | 4,09 | 119.584 |
| 9 | 23.596 | 4,30 | -0,26 | 4,21 | 138.485 |
| 10 | 20.860 | 4,31 | 0,02 | 4,32 | 116.686 |
| 11 | 19.831 | 3,45 | -0,86 | 4,17 | 91.097 |
| 12 | 21.734 | 3,90 | 0,45 | 4,01 | 136.845 |
| 13 | 27.770 | 3,37 | -0,53 | 3,73 | 146.183 |
| 14 | 21.901 | 3,26 | -0,10 | 3,49 | 124.693 |
| 15 | 20.700 | 4,15 | 0,89 | 3,64 | 162.858 |
| 16 | 21.003 | 5,06 | 0,91 | 3,91 | 163.102 |
| 17 | 23.824 | 3,68 | -1,38 | 4,02 | 167.635 |
| 18 | 19.622 | 3,53 | -0,15 | 4,10 | 104.922 |
| 19 | 18.630 | 3,46 | -0,07 | 3,94 | 113.613 |
| 20 | 18.460 | 3,59 | 0,13 | 3,57 | 97.925 |
| 21 | 20.378 | 3,17 | -0,43 | 3,43 | 86.721 |
| 22 | 20.740 | 2,85 | -0,32 | 3,25 | 90.644 |
| 23 | 20.944 | 3,25 | 0,40 | 3,20 | 96.090 |
| 24 | 20.206 | 3,67 | 0,42 | 3,23 | 106.412 |
| 25 | 17.681 | 4,16 | 0,50 | 3,45 | 126.140 |

Consulta: [08_evolucion_del_fraude.sql](../../sql/analytics/08_evolucion_del_fraude.sql)

## Reglas de alerta y producto

**¿Mide cada regla algo propio o coincide con un producto?**

Parte de las operaciones de cada producto que cumple cada regla. Si una regla marca casi todo un producto y casi nada del resto, equivale a ese producto.

| Producto | Operaciones | Sin dirección (%) | Velocidad (%) | Cliente nuevo (%) | Importe alto (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| W | 439.670 | 0,1 | 2,8 | 9,2 | 5,1 |
| C | 68.519 | 95,0 | 20,0 | 0,8 | 0,0 |
| R | 37.699 | 0,1 | 7,2 | 28,1 | 4,4 |
| H | 33.024 | 0,3 | 6,5 | 4,7 | 0,1 |
| S | 11.628 | 1,8 | 15,6 | 2,3 | 0,9 |

Consulta: [09_reglas_y_producto.sql](../../sql/analytics/09_reglas_y_producto.sql)
