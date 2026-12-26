# Vigilancia del modelo

> Generado con `uv run bankguard monitor`. No editar a mano.

**Conclusión, semanas 54 a 56.** Hay avisos en los datos. Sin etiquetas suficientes, **no se puede afirmar que el modelo haya empeorado ni que siga igual**.

## Tres preguntas distintas

| Pregunta | Nombre | ¿Necesita etiquetas? |
| --- | --- | --- |
| ¿Han cambiado los datos que recibe el modelo? | *Data drift* | No |
| ¿Han cambiado sus predicciones? | *Prediction drift* | No |
| ¿Acierta menos que antes? | Degradación del rendimiento | **Sí** |

Las dos primeras avisan pronto, pero no demuestran la tercera. En estos datos hay 506.691
operaciones posteriores a la prueba sin etiqueta. Es lo habitual en un banco: el fraude se confirma
semanas después.

## Resumen

| Semanas | Operaciones | Datos | Predicciones | Rendimiento |
| --- | --- | --- | --- | --- |
| 23 a 26 | 61.585 | Normal | Normal | Normal |
| 30 a 33 | 63.665 | Aviso | Normal | No se puede saber |
| 34 a 37 | 69.634 | Aviso | Normal | No se puede saber |
| 38 a 41 | 67.787 | Aviso | Normal | No se puede saber |
| 42 a 45 | 71.025 | Aviso | Normal | No se puede saber |
| 46 a 49 | 73.270 | Aviso | Normal | No se puede saber |
| 50 a 53 | 85.614 | Aviso | Normal | No se puede saber |
| 54 a 56 | 75.696 | Aviso | Normal | No se puede saber |

Las semanas 23 a 26 son la prueba de la FASE 5 y se comparan con validación. Las siguientes
se comparan con la prueba, el último periodo en el que se sabe cómo funciona el modelo.

## Datos

El PSI mide cuánto cambia el reparto de una variable. Los ausentes cuentan como un grupo más. Hay
aviso si alguna de las 20 variables con más peso llega a 0,10. Es
solo un aviso: que cambien los datos no obliga a parar un modelo cuyas predicciones no se mueven.

| Semanas | PSI desde 0,10 | PSI desde 0,25 | Desde 0,25 con la misma mezcla | Entre las de más peso |
| --- | --- | --- | --- | --- |
| 23 a 26 | 0 | 0 | 0 | Ninguna |
| 30 a 33 | 7 | 0 | 0 | Ninguna |
| 34 a 37 | 0 | 0 | 0 | Ninguna |
| 38 a 41 | 12 | 0 | 0 | `D15` |
| 42 a 45 | 40 | 35 | 3 | `V70`, `D15` |
| 46 a 49 | 44 | 36 | 35 | `V70`, `D15` |
| 50 a 53 | 73 | 39 | 37 | `V70`, `D15` |
| 54 a 56 | 205 | 165 | 53 | `C13`, `amount`, `V70`, `C1` y 7 más |

El modelo usa 280 variables. En las semanas 54 a 56, las que más
cambian son:

![Variables que más han cambiado](../figures/monitoring/features.png)

| Variable | Qué es | PSI | Con la misma mezcla | Ausentes en la prueba y ahora |
| --- | --- | --- | --- | --- |
| `V72` | Variable derivada por Vesta | 1,10 | 2,22 | 9,1 % y 0,1 % |
| `D6` | Días entre eventos; atribuido | 0,95 | 0,56 | 85,6 % y 46,4 % |
| `D13` | Días entre eventos; atribuido | 0,90 | 0,53 | 87,0 % y 48,7 % |
| `V18` | Variable derivada por Vesta | 0,89 | 1,68 | 8,5 % y 0,3 % |
| `V50` | Variable derivada por Vesta | 0,86 | 0,76 | 24,9 % y 8,9 % |
| `V40` | Variable derivada por Vesta | 0,86 | 0,78 | 24,9 % y 8,9 % |
| `D14` | Días entre eventos; atribuido | 0,82 | 0,40 | 87,8 % y 51,9 % |
| `V76` | Variable derivada por Vesta | 0,81 | 2,11 | 10,5 % y 0,1 % |
| `D15` | Días entre eventos; atribuido | 0,78 | 2,20 | 10,5 % y 0,1 % |
| `V75` | Variable derivada por Vesta | 0,77 | 2,10 | 10,5 % y 0,1 % |
| `V54` | Variable derivada por Vesta | 0,73 | 2,12 | 9,1 % y 0,1 % |
| `V53` | Variable derivada por Vesta | 0,69 | 2,11 | 9,1 % y 0,1 % |

### Por qué cambian

Vender otros productos mueve casi todas las variables. Esta es la parte de cada código de producto:

| Semanas | `C` | `H` | `R` | `S` | `W` |
| --- | --- | --- | --- | --- | --- |
| 23 a 26 (prueba) | 11,1 % | 3,0 % | 5,1 % | 4,0 % | 76,9 % |
| 54 a 56 | 19,0 % | 13,8 % | 20,0 % | 2,1 % | 45,0 % |
| 52 semanas antes | 13,5 % | 14,3 % | 17,9 % | 1,7 % | 52,5 % |

- **Temporada.** Si la mezcla de hace 52 semanas se parece a la actual, el cambio puede repetirse
  cada año. Con un solo año de datos no se puede confirmar.
- **Otra causa.** «Con la misma mezcla» repite la comparación como si en la prueba se hubieran
  vendido los productos en la proporción actual. Lo que sigue siendo alto no se debe a la mezcla. La
  última columna de la tabla anterior dice si el dato ha empezado o dejado de llegar vacío.

### Columnas ausentes de golpe

Una media de cuatro semanas escondería un fallo de un día. Esta regla busca columnas que casi
siempre llegan completas y que un día faltan en más del 10 % de las operaciones.

| Día | Operaciones sin el dato | Columnas | Nivel de ese día |
| --- | --- | --- | --- |
| 90 | 25,0 % | `card2`, `card3`, `card5`, `card_type` | Parada y revisión |
| 130 | 11,5 % | `client_count_1h`, `client_count_24h`, `client_count_7d`, `client_count_30d` y 8 más | Aviso |
| 160 | 17,2 % | `card2`, `card3`, `card5`, `card_type` | Parada y revisión |
| 236 | 25,9 % | `card2`, `card3`, `card5`, `card_type` | Parada y revisión |
| 245 | 14,7 % | `card2`, `card3`, `card5`, `card_type` | Parada y revisión |
| 267 | 20,3 % | `C13` | Aviso |
| 274 | 35,6 % | `C13` | Aviso |
| 334 | 26,0 % | `C13` | Aviso |
| 387 | 36,7 % | `card2`, `card3`, `card5`, `C13` y 1 más | Parada y revisión |

## Predicciones

Hay aviso desde un PSI de 0,10 y parada desde 0,25.

| Semanas | PSI | PSI de la peor semana | Probabilidad media |
| --- | --- | --- | --- |
| 23 a 26 | 0,009 | 0,026 | 4,0 % |
| 30 a 33 | 0,004 | 0,026 | 4,3 % |
| 34 a 37 | 0,007 | 0,014 | 4,5 % |
| 38 a 41 | 0,013 | 0,032 | 4,2 % |
| 42 a 45 | 0,006 | 0,011 | 3,6 % |
| 46 a 49 | 0,008 | 0,023 | 3,6 % |
| 50 a 53 | 0,046 | 0,075 | 3,2 % |
| 54 a 56 | 0,019 | 0,034 | 2,9 % |

![PSI y probabilidad media de cada semana](../figures/monitoring/predictions.png)

La probabilidad media en la prueba fue del 4,0 %. Un valor
distinto puede deberse a que haya más o menos fraude, o a que el modelo se equivoque: sin etiquetas
no se distingue.

## Rendimiento

| Semanas | PR-AUC (intervalo del 95 %) | Precisión | Fraude previsto y real | Nivel |
| --- | --- | --- | --- | --- |
| 23 a 26 | 0,575 (0,528 a 0,612) | 55,5 % | 4,0 % y 3,7 % | Normal |

Para opinar se exige la etiqueta del 95 % de las operaciones y al menos
100 fraudes. Las primeras etiquetas en llegar no representan al resto, porque
se investigan antes las operaciones más sospechosas.

| Señal | Aviso | Parada |
| --- | --- | --- |
| PR-AUC | Menos de 0,528 | Menos de 0,439, la de una regresión logística |
| Precisión con 100 revisiones al día | Cae 10 puntos | Cae 20 puntos |
| Fraude previsto y real | Se separan un 25 % | Se separan un 50 % |

## Qué hacer

| Situación | Acción |
| --- | --- |
| Columnas ausentes | Avisar a quien suministra los datos y revisar las operaciones de ese día |
| Aviso en los datos | Buscar la causa y etiquetar cuanto antes una muestra al azar |
| Aviso en las predicciones | Lo anterior, y revisar el umbral y la capacidad de revisión |
| Rendimiento peor, demostrado | Entrenar otra versión y compararla en el mismo periodo |
| Parada | Volver a la versión anterior, o a las reglas, mientras se investiga |

## Límites de este análisis

- Los umbrales son una propuesta. El de las columnas ausentes se ajustó mirando estos mismos datos.
- El PSI mira cada variable por separado: no ve cambios en sus combinaciones.
- La prueba no es vigilancia real, porque ese periodo ya se conocía.
- Entre la prueba y los datos nuevos hay un mes sin operaciones, que altera las variables
  de historial.
