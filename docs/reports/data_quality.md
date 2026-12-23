# Informe de calidad de datos: IEEE-CIS

> Generado con `uv run bankguard eda-report`. No editar a mano.

## Tablas

| Tabla | Filas | Columnas |
| --- | --- | --- |
| train_transaction | 590.540 | 394 |
| train_identity | 144.233 | 41 |
| test_transaction | 506.691 | 393 |
| test_identity | 141.907 | 41 |

Train cubre 182 días y test 183, con
30 días de separación entre ambos.

## Controles superados en la ingesta

- Nombres, orden y tipo de todas las columnas, y número de filas esperado.
- `TransactionID` es único en cada tabla.
- Toda fila de identidad tiene su operación.
- Ninguna operación aparece en train y en test, y todo test es posterior a train.
- Importes y fechas positivos, y categorías dentro de su dominio.

## Hallazgos

| Hallazgo | Medida | Tratamiento propuesto |
| --- | --- | --- |
| `test_identity` nombra sus columnas `id-01` en lugar de `id_01` | 38 columnas | Corregido en la ingesta |
| Columnas de operaciones con más de la mitad de valores ausentes | 174 de 394 | Conservar la ausencia como información; decidir en la FASE 3 |
| Filas idénticas salvo el identificador | 3 | Conservar: pueden ser operaciones reales repetidas |
| Grupos de operaciones iguales salvo fecha y etiqueta | 1.215 grupos, 2.718 filas | Conservar; vigilar que no se repartan al azar entre particiones |
| De ellos, grupos con etiquetas contradictorias | 17 | Aceptar como ruido de etiquetado |
| Diferencias de días (D) negativas | 27 filas | Tratar como anómalas en la FASE 3 |
| Importe máximo | 31.937 | Usar transformación logarítmica; no eliminar |
| Importes con más de dos decimales en el producto C | 90,4 % | Compatible con cambio de divisa; usar como hipótesis |
| Operaciones de test con una tarjeta (`card1`) no vista en train | 1,8 % | No depender del identificador de tarjeta |

## Bloques de ausencia de las variables V

Las columnas de cada bloque faltan exactamente en las mismas filas. Los nombres muestran la primera
y la última columna; un bloque puede no incluir todas las intermedias.

| Columnas | Cantidad | Ausentes |
| --- | --- | --- |
| V279 a V321 | 32 | < 0,1 % |
| V95 a V137 | 43 | 0,1 % |
| V281 a V315 | 11 | 0,2 % |
| V12 a V34 | 23 | 12,9 % |
| V53 a V74 | 22 | 13,1 % |
| V75 a V94 | 20 | 15,1 % |
| V35 a V52 | 18 | 28,6 % |
| V1 a V11 | 11 | 47,3 % |
| V220 a V272 | 16 | 76,1 % |
| V169 a V210 | 19 | 76,3 % |
| V167 a V216 | 31 | 76,4 % |
| V217 a V278 | 46 | 77,9 % |
| V322 a V339 | 18 | 86,1 % |
| V143 a V166 | 11 | 86,1 % |
| V138 a V163 | 18 | 86,1 % |

![Valores ausentes en train y test](../figures/eda/missing_train_test.png)
