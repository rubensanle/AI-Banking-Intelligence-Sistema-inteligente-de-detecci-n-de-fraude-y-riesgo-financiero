# Explicabilidad y errores

> Generado con `uv run bankguard explain-report`. No editar a mano.

Todo se mide en la partición de prueba, con 100 revisiones diarias. Las contribuciones son
valores SHAP: indican cuánto sube o baja el riesgo cada variable. **Explican qué hace el modelo, no
la causa del fraude.**

## Qué variables pesan más

Peso: parte del tamaño medio de las contribuciones.

![Resumen de las contribuciones](../figures/explain/summary.png)

|  | Variable | Significado | Grupo | Peso |
| --- | --- | --- | --- | --- |
| 1 | `C13` | Recuento del proveedor; atribuido | Recuentos C | 5,5 % |
| 2 | `amount` | Importe de la operación | Operación | 3,9 % |
| 3 | `card_type` | Débito, crédito o cargo; vacío si es ambiguo | Operación | 3,7 % |
| 4 | `V70` | Variable derivada por Vesta | Vesta V | 3,2 % |
| 5 | `C1` | Recuento del proveedor; atribuido | Recuentos C | 2,8 % |
| 6 | `card_share_30d` | Parte de las operaciones de 30 días que son de esa tarjeta | Frecuencia | 2,5 % |
| 7 | `C11` | Recuento del proveedor; atribuido | Recuentos C | 2,5 % |
| 8 | `C14` | Recuento del proveedor; atribuido | Recuentos C | 2,3 % |
| 9 | `V317` | Variable derivada por Vesta | Vesta V | 2,1 % |
| 10 | `V258` | Variable derivada por Vesta | Vesta V | 1,9 % |
| 11 | `D15` | Días entre eventos; atribuido | Diferencias D | 1,8 % |
| 12 | `C2` | Recuento del proveedor; atribuido | Recuentos C | 1,8 % |
| 13 | `card2` | Atributo anonimizado | Operación | 1,8 % |
| 14 | `M5` | 1 si coinciden los datos | Coincidencias M | 1,7 % |
| 15 | `M6` | 1 si coinciden los datos | Coincidencias M | 1,7 % |

Variables parecidas se reparten el mérito entre ellas, así que la suma por grupo es más fiable:

| Grupo | Origen | Variables | Peso |
| --- | --- | --- | --- |
| Vesta V | Proveedor | 183 | 31,3 % |
| Recuentos C | Proveedor | 13 | 21,2 % |
| Operación | Básica | 9 | 14,3 % |
| Diferencias D | Proveedor | 12 | 9,8 % |
| Coincidencias M | Proveedor | 3 | 4,4 % |
| Identidad anónima | Proveedor | 25 | 3,6 % |
| Frecuencia | Propia | 2 | 3,0 % |
| Email | Básica | 3 | 3,0 % |
| Cliente | Propia | 13 | 2,9 % |
| Tiempo | Propia | 3 | 1,9 % |
| Tarjeta | Propia | 5 | 1,6 % |
| Importe | Propia | 2 | 1,2 % |
| Dispositivo | Básica | 4 | 0,9 % |
| Uso del dispositivo | Propia | 1 | 0,7 % |
| Ausencia | Propia | 2 | 0,2 % |

Las variables sin significado publicado, del proveedor o anónimas, suman el
74,4 % del peso.

## Por qué se marca una operación concreta

Los ejemplos se eligen con una regla fija, no a mano. Se parte de la predicción media del modelo; en
naranja, lo que aumenta el riesgo y, en azul, lo que lo reduce.

### Fraude detectado con la probabilidad más alta

Operación 3571633, de
82,63 USD. Probabilidad:
100,0 %.

![Cómo se llega a la predicción](../figures/explain/waterfall_found.png)

### Falsa alarma con la probabilidad más alta

Operación 3569699, de
130,65 USD. Probabilidad:
99,8 %.

![Cómo se llega a la predicción](../figures/explain/waterfall_false_alarm.png)

### Fraude no detectado con probabilidad mediana entre los no detectados

Operación 3571377, de
100,00 USD. Probabilidad:
5,8 %.

![Cómo se llega a la predicción](../figures/explain/waterfall_missed.png)

## Errores

| Resultado | Operaciones | Importe mediano | Probabilidad mediana |
| --- | --- | --- | --- |
| Fraude detectado | 1.220 | 60 USD | 86,7 % |
| Fraude no detectado | 1.057 | 72 USD | 5,8 % |
| Falsa alarma | 980 | 87 USD | 35,4 % |
| Legítima sin alerta | 58.328 | 68 USD | 0,8 % |

- De los fraudes no detectados, 91 tienen un riesgo
  inferior al de la mitad de las operaciones: el modelo no ve nada raro en ellos.
- Otros 327 se habrían encontrado con el doble
  de revisiones: solo faltó capacidad.

Contribución media de cada grupo de variables según el resultado:

![Contribuciones según el resultado](../figures/explain/errors.png)

| Importe | Operaciones | Fraudes | Detectados | Precisión |
| --- | --- | --- | --- | --- |
| Menos de 50 | 19.846 | 897 | 59,2 % | 61,1 % |
| 50 a 200 | 31.687 | 924 | 50,5 % | 56,1 % |
| 200 a 500 | 7.471 | 286 | 48,6 % | 44,1 % |
| 500 o más | 2.581 | 170 | 48,8 % | 45,1 % |

## Diferencias entre grupos

El dataset **no tiene atributos protegidos**, así que esto no demuestra que el modelo sea justo con
las personas. Compara tipos de operación. Se agrupan los valores con menos de
500 operaciones, y la detección solo se compara con 30 fraudes o
más.

![Fraudes detectados en cada grupo](../figures/explain/groups.png)

### Producto

| Grupo | Operaciones | Fraude | Prob. media | Con alerta | Falsos positivos | Fraudes detectados (95 %) |
| --- | --- | --- | --- | --- | --- | --- |
| W | 47.332 | 2,0 % | 2,3 % | 1,5 % | 1,0 % | 25,8 % (23,0 % a 28,7 %) |
| C | 6.818 | 14,3 % | 14,6 % | 16,0 % | 6,2 % | 74,6 % (71,8 % a 77,3 %) |
| R | 3.107 | 4,7 % | 5,8 % | 5,7 % | 2,1 % | 79,6 % (72,4 % a 85,3 %) |
| S | 2.478 | 4,6 % | 4,1 % | 3,3 % | 0,6 % | 60,2 % (51,0 % a 68,7 %) |
| H | 1.850 | 6,2 % | 6,7 % | 7,6 % | 4,2 % | 60,0 % (50,9 % a 68,5 %) |

### Tipo de tarjeta

| Grupo | Operaciones | Fraude | Prob. media | Con alerta | Falsos positivos | Fraudes detectados (95 %) |
| --- | --- | --- | --- | --- | --- | --- |
| debit | 46.086 | 2,7 % | 2,8 % | 2,0 % | 0,9 % | 43,3 % (40,6 % a 46,0 %) |
| credit | 15.497 | 6,6 % | 7,6 % | 8,2 % | 4,1 % | 66,4 % (63,4 % a 69,2 %) |
| Sin dato | 2 | 0,0 % | 1,7 % | 0,0 % | 0,0 % | pocos fraudes |

### Dispositivo

| Grupo | Operaciones | Fraude | Prob. media | Con alerta | Falsos positivos | Fraudes detectados (95 %) |
| --- | --- | --- | --- | --- | --- | --- |
| Sin dato | 47.934 | 2,0 % | 2,3 % | 1,6 % | 1,0 % | 27,9 % (25,1 % a 30,8 %) |
| desktop | 7.792 | 7,3 % | 8,1 % | 8,2 % | 2,7 % | 77,6 % (74,0 % a 80,8 %) |
| mobile | 5.859 | 12,5 % | 12,4 % | 13,7 % | 5,8 % | 69,0 % (65,6 % a 72,3 %) |

### Email del comprador

| Grupo | Operaciones | Fraude | Prob. media | Con alerta | Falsos positivos | Fraudes detectados (95 %) |
| --- | --- | --- | --- | --- | --- | --- |
| gmail.com | 23.728 | 4,5 % | 5,0 % | 4,8 % | 2,3 % | 56,2 % (53,2 % a 59,1 %) |
| Sin dato | 10.998 | 2,9 % | 2,9 % | 2,3 % | 1,1 % | 42,8 % (37,5 % a 48,3 %) |
| yahoo.com | 10.251 | 2,2 % | 2,2 % | 1,3 % | 0,6 % | 32,5 % (26,7 % a 38,8 %) |
| hotmail.com | 4.437 | 6,9 % | 7,9 % | 8,1 % | 3,4 % | 71,7 % (66,4 % a 76,5 %) |
| anonymous.com | 3.702 | 3,0 % | 3,6 % | 3,2 % | 1,5 % | 60,9 % (51,6 % a 69,5 %) |
| Otros | 3.616 | 2,7 % | 2,6 % | 2,2 % | 1,2 % | 36,4 % (27,6 % a 46,2 %) |
| aol.com | 2.955 | 1,9 % | 1,9 % | 1,1 % | 0,3 % | 42,9 % (30,8 % a 55,9 %) |
| comcast.net | 729 | 4,4 % | 5,0 % | 5,1 % | 1,6 % | 81,2 % (64,7 % a 91,1 %) |
| icloud.com | 660 | 2,7 % | 2,6 % | 2,3 % | 1,6 % | pocos fraudes |
| outlook.com | 509 | 7,7 % | 9,1 % | 8,8 % | 3,0 % | 79,5 % (64,5 % a 89,2 %) |

## Estabilidad de las explicaciones

El mismo modelo se entrena otra vez, con otra semilla y con cuatro semanas menos de datos. Las tres
primeras columnas comparan la importancia global y las cinco razones principales de cada alerta; las
dos siguientes, los grupos.

| Modelo | Correlación de importancias | 20 principales en común | 5 razones en común | 3 grupos en común | Mismo grupo principal | Cambio mediano de probabilidad |
| --- | --- | --- | --- | --- | --- | --- |
| Otra semilla | 0,97 | 90,0 % | 79,3 % | 90,1 % | 93,5 % | 3,6 % |
| Cuatro semanas menos | 0,98 | 90,0 % | 82,6 % | 88,5 % | 93,2 % | 4,4 % |

Correlación entre la importancia de cada semana de prueba y la del periodo completo: 1,00, 1,00, 1,00, 1,00.
