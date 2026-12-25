# Análisis de variables

> Generado con `uv run bankguard feature-report`. No editar a mano.

Las decisiones usan solo la partición de entrenamiento: se aprende en las semanas 5 a
11 y se juzga en las 13 a 17. Validación y prueba no intervienen.

## Particiones

| Partición | Días | Operaciones | Fraudes |
| --- | --- | --- | --- |
| Entrenamiento | 1-125 | 431.125 | 15.150 |
| Separación | 126-160 | 40.362 | 1.284 |
| Validación | 133-153 | 57.468 | 1.952 |
| Prueba | 161-182 | 61.585 | 2.277 |
| Sin etiqueta | 213-395 | 506.691 | desconocido |

La separación reúne dos semanas sueltas, una antes de validación y otra antes de prueba.

## Cliente aproximado

`D3` se comporta como los días desde la operación anterior del cliente. La tabla muestra en cuántas
operaciones coincide con los días calculados según cada aproximación. No interviene la etiqueta.

| Aproximación | Coincide con D3 |
| --- | --- |
| `card1` | 29,5 % |
| `card1` a `card6` y `addr1` | 35,8 % |
| `card1`, `addr1` y día de inicio (la elegida) | 74,0 % |
| La anterior y el dominio de email | 74,0 % |

## Qué aporta cada origen

El mismo algoritmo, con ajustes fijos, aprende con cada conjunto. Sirve para comparar variables; no
es un modelo candidato ni una estimación de su rendimiento.

| Conjunto | Variables | PR-AUC | Intervalo 95 % | Diferencia | ROC-AUC |
| --- | --- | --- | --- | --- | --- |
| Básicas | 16 | 0,224 | 0,203 a 0,252 |  | 0,806 |
| Básicas y propias | 44 | 0,311 | 0,276 a 0,348 | 0,067 a 0,104 sobre «Básicas» | 0,853 |
| Básicas y del proveedor | 252 | 0,566 | 0,533 a 0,604 | 0,319 a 0,364 sobre «Básicas» | 0,898 |
| Todas las seleccionadas | 280 | 0,570 | 0,538 a 0,606 | -0,002 a 0,009 sobre «Básicas y del proveedor» | 0,899 |
| Todas las candidatas | 464 | 0,569 | 0,536 a 0,604 | -0,006 a 0,004 sobre «Todas las seleccionadas» | 0,904 |

![PR-AUC de cada conjunto](../figures/features/contribution.png)

Los intervalos y las diferencias son de PR-AUC y remuestrean días completos. Una diferencia cuyo
intervalo incluye el cero no se distingue del azar. La selección se hizo con este mismo periodo, lo
que puede favorecerla un poco.

## Variables más informativas

![AUC posterior de las variables no anónimas](../figures/features/relevance.png)

La ausencia también cuenta: las variables que dependen del dispositivo tienen dato en menos de una
de cada cinco operaciones, y buena parte de su AUC se debe a que tener ese dato ya es informativo.

## Patrones de comportamiento

![Tasa de fraude según el comportamiento](../figures/features/behaviour.png)

Operaciones de entrenamiento con 30 días completos de historial. Son asociaciones, no
causas.

## Variables descartadas

| Motivo | Variables |
| --- | --- |
| cambia demasiado dentro de train | 23 |
| casi siempre ausente | 9 |
| equivale a otra | 146 |
| no ordena el periodo siguiente | 6 |

Quedan 280 de 464. La lista está en
[selected_features.json](../../configs/selected_features.json).

## Cambio en el periodo sin etiqueta

Las cinco variables seleccionadas que más cambian entre entrenamiento y el periodo sin etiqueta. No
influye en la selección; sirve para saber qué vigilar.

| Variable | Cambio |
| --- | --- |
| `D15` | 0,209 |
| `missing_deltas` | 0,197 |
| `id_34` | 0,177 |
| `V18` | 0,154 |
| `V72` | 0,152 |
