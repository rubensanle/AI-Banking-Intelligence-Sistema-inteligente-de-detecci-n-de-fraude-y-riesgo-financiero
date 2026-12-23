# Diccionario de datos: IEEE-CIS

> Generado con `uv run bankguard eda-report`. No editar a mano.

La columna **Origen** indica cuánto se puede confiar en cada descripción:

- **Dataset:** comprobada con los propios datos.
- **Atribuida:** es la descripción pública habitual, pero no se ha contrastado con la página oficial
  de Kaggle. Debe tratarse como orientativa.

Las variables V1 a V339 se resumen en el [informe de calidad](reports/data_quality.md). El detalle
de todas las columnas está en [data_dictionary.csv](data_dictionary.csv).

| Columna | Familia | Tipo | Ausentes train | Ausentes test | Distintos | Descripción | Origen |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `TransactionID` | Clave | BIGINT | 0,0 % | 0,0 % | 590.540 | Identificador único de la operación | Dataset |
| `isFraud` | Objetivo | BIGINT | 0,0 % | no existe | 2 | 1 si la operación se etiquetó como fraude | Dataset |
| `TransactionDT` | Tiempo | BIGINT | 0,0 % | 0,0 % | 573.349 | Segundos desde una fecha de referencia no publicada | Dataset |
| `TransactionAmt` | Importe | DOUBLE | 0,0 % | 0,0 % | 20.902 | Importe de la operación, en USD | Atribuida |
| `ProductCD` | Producto | VARCHAR | 0,0 % | 0,0 % | 5 | Código de producto, sin significado | Dataset |
| `card1` | Tarjeta | BIGINT | 0,0 % | 0,0 % | 13.553 | Atributos anonimizados de la tarjeta | Atribuida |
| `card2` | Tarjeta | DOUBLE | 1,5 % | 1,7 % | 500 | Atributos anonimizados de la tarjeta | Atribuida |
| `card3` | Tarjeta | DOUBLE | 0,3 % | 0,6 % | 114 | Atributos anonimizados de la tarjeta | Atribuida |
| `card4` | Tarjeta | VARCHAR | 0,3 % | 0,6 % | 4 | Atributos anonimizados de la tarjeta | Atribuida |
| `card5` | Tarjeta | DOUBLE | 0,7 % | 0,9 % | 119 | Atributos anonimizados de la tarjeta | Atribuida |
| `card6` | Tarjeta | VARCHAR | 0,3 % | 0,6 % | 4 | Atributos anonimizados de la tarjeta | Atribuida |
| `addr1` | Dirección | DOUBLE | 11,1 % | 13,0 % | 332 | Zona y país codificados | Atribuida |
| `addr2` | Dirección | DOUBLE | 11,1 % | 13,0 % | 74 | Zona y país codificados | Atribuida |
| `dist1` | Distancia | DOUBLE | 59,7 % | 57,5 % | 2.651 | Distancia entre ubicaciones | Atribuida |
| `dist2` | Distancia | DOUBLE | 93,6 % | 92,8 % | 1.751 | Distancia entre ubicaciones | Atribuida |
| `P_emaildomain` | Email | VARCHAR | 16,0 % | 13,7 % | 59 | Dominio del comprador (P) o del destinatario (R) | Atribuida |
| `R_emaildomain` | Email | VARCHAR | 76,8 % | 73,2 % | 60 | Dominio del comprador (P) o del destinatario (R) | Atribuida |
| `C1` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.657 | Recuento de elementos ligados | Atribuida |
| `C2` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.216 | Recuento de elementos ligados | Atribuida |
| `C3` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 27 | Recuento de elementos ligados | Atribuida |
| `C4` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.260 | Recuento de elementos ligados | Atribuida |
| `C5` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 319 | Recuento de elementos ligados | Atribuida |
| `C6` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.328 | Recuento de elementos ligados | Atribuida |
| `C7` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.103 | Recuento de elementos ligados | Atribuida |
| `C8` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.253 | Recuento de elementos ligados | Atribuida |
| `C9` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 205 | Recuento de elementos ligados | Atribuida |
| `C10` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.231 | Recuento de elementos ligados | Atribuida |
| `C11` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.476 | Recuento de elementos ligados | Atribuida |
| `C12` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.199 | Recuento de elementos ligados | Atribuida |
| `C13` | Recuentos (C) | DOUBLE | 0,0 % | 0,9 % | 1.597 | Recuento de elementos ligados | Atribuida |
| `C14` | Recuentos (C) | DOUBLE | 0,0 % | 0,0 % | 1.108 | Recuento de elementos ligados | Atribuida |
| `D1` | Diferencias (D) | DOUBLE | 0,2 % | 1,2 % | 641 | Días entre dos eventos | Atribuida |
| `D2` | Diferencias (D) | DOUBLE | 47,5 % | 46,3 % | 641 | Días entre dos eventos | Atribuida |
| `D3` | Diferencias (D) | DOUBLE | 44,5 % | 40,1 % | 649 | Días entre dos eventos | Atribuida |
| `D4` | Diferencias (D) | DOUBLE | 28,6 % | 15,2 % | 808 | Días entre dos eventos | Atribuida |
| `D5` | Diferencias (D) | DOUBLE | 52,5 % | 44,3 % | 688 | Días entre dos eventos | Atribuida |
| `D6` | Diferencias (D) | DOUBLE | 87,6 % | 75,4 % | 829 | Días entre dos eventos | Atribuida |
| `D7` | Diferencias (D) | DOUBLE | 93,4 % | 88,1 % | 597 | Días entre dos eventos | Atribuida |
| `D8` | Diferencias (D) | DOUBLE | 87,3 % | 85,3 % | 12.353 | Días entre dos eventos | Atribuida |
| `D9` | Diferencias (D) | DOUBLE | 87,3 % | 85,3 % | 24 | Hora del día dividida entre 24 (coincide con TransactionDT) | Dataset |
| `D10` | Diferencias (D) | DOUBLE | 12,9 % | 2,5 % | 818 | Días entre dos eventos | Atribuida |
| `D11` | Diferencias (D) | DOUBLE | 47,3 % | 34,8 % | 676 | Días entre dos eventos | Atribuida |
| `D12` | Diferencias (D) | DOUBLE | 89,0 % | 86,3 % | 635 | Días entre dos eventos | Atribuida |
| `D13` | Diferencias (D) | DOUBLE | 89,5 % | 75,6 % | 577 | Días entre dos eventos | Atribuida |
| `D14` | Diferencias (D) | DOUBLE | 89,5 % | 77,3 % | 802 | Días entre dos eventos | Atribuida |
| `D15` | Diferencias (D) | DOUBLE | 15,1 % | 2,4 % | 859 | Días entre dos eventos | Atribuida |
| `M1` | Coincidencias (M) | VARCHAR | 45,9 % | 34,9 % | 2 | Coincidencia de datos | Atribuida |
| `M2` | Coincidencias (M) | VARCHAR | 45,9 % | 34,9 % | 2 | Coincidencia de datos | Atribuida |
| `M3` | Coincidencias (M) | VARCHAR | 45,9 % | 34,9 % | 2 | Coincidencia de datos | Atribuida |
| `M4` | Coincidencias (M) | VARCHAR | 47,7 % | 46,9 % | 3 | Coincidencia de datos | Atribuida |
| `M5` | Coincidencias (M) | VARCHAR | 59,4 % | 61,1 % | 2 | Coincidencia de datos | Atribuida |
| `M6` | Coincidencias (M) | VARCHAR | 28,7 % | 31,4 % | 2 | Coincidencia de datos | Atribuida |
| `M7` | Coincidencias (M) | VARCHAR | 58,6 % | 46,4 % | 2 | Coincidencia de datos | Atribuida |
| `M8` | Coincidencias (M) | VARCHAR | 58,6 % | 46,4 % | 2 | Coincidencia de datos | Atribuida |
| `M9` | Coincidencias (M) | VARCHAR | 58,6 % | 46,4 % | 2 | Coincidencia de datos | Atribuida |
| `id_01` | Identidad | DOUBLE | 0,0 % | 0,0 % | 77 | Red, navegador o huella digital | Atribuida |
| `id_02` | Identidad | DOUBLE | 2,3 % | 3,5 % | 115.655 | Red, navegador o huella digital | Atribuida |
| `id_03` | Identidad | DOUBLE | 54,0 % | 53,1 % | 24 | Red, navegador o huella digital | Atribuida |
| `id_04` | Identidad | DOUBLE | 54,0 % | 53,1 % | 15 | Red, navegador o huella digital | Atribuida |
| `id_05` | Identidad | DOUBLE | 5,1 % | 5,0 % | 93 | Red, navegador o huella digital | Atribuida |
| `id_06` | Identidad | DOUBLE | 5,1 % | 5,0 % | 101 | Red, navegador o huella digital | Atribuida |
| `id_07` | Identidad | DOUBLE | 96,4 % | 96,4 % | 84 | Red, navegador o huella digital | Atribuida |
| `id_08` | Identidad | DOUBLE | 96,4 % | 96,4 % | 94 | Red, navegador o huella digital | Atribuida |
| `id_09` | Identidad | DOUBLE | 48,0 % | 47,6 % | 46 | Red, navegador o huella digital | Atribuida |
| `id_10` | Identidad | DOUBLE | 48,0 % | 47,6 % | 62 | Red, navegador o huella digital | Atribuida |
| `id_11` | Identidad | DOUBLE | 2,3 % | 3,6 % | 365 | Red, navegador o huella digital | Atribuida |
| `id_12` | Identidad | VARCHAR | 0,0 % | 0,0 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_13` | Identidad | DOUBLE | 11,7 % | 8,2 % | 54 | Red, navegador o huella digital | Atribuida |
| `id_14` | Identidad | DOUBLE | 44,5 % | 49,7 % | 25 | Red, navegador o huella digital | Atribuida |
| `id_15` | Identidad | VARCHAR | 2,2 % | 3,5 % | 3 | Red, navegador o huella digital | Atribuida |
| `id_16` | Identidad | VARCHAR | 10,3 % | 11,4 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_17` | Identidad | DOUBLE | 3,4 % | 4,2 % | 104 | Red, navegador o huella digital | Atribuida |
| `id_18` | Identidad | DOUBLE | 68,7 % | 64,1 % | 18 | Red, navegador o huella digital | Atribuida |
| `id_19` | Identidad | DOUBLE | 3,4 % | 4,2 % | 522 | Red, navegador o huella digital | Atribuida |
| `id_20` | Identidad | DOUBLE | 3,5 % | 4,4 % | 394 | Red, navegador o huella digital | Atribuida |
| `id_21` | Identidad | DOUBLE | 96,4 % | 96,4 % | 490 | Red, navegador o huella digital | Atribuida |
| `id_22` | Identidad | DOUBLE | 96,4 % | 96,4 % | 25 | Red, navegador o huella digital | Atribuida |
| `id_23` | Identidad | VARCHAR | 96,4 % | 96,4 % | 3 | Red, navegador o huella digital | Atribuida |
| `id_24` | Identidad | DOUBLE | 96,7 % | 96,7 % | 12 | Red, navegador o huella digital | Atribuida |
| `id_25` | Identidad | DOUBLE | 96,4 % | 96,5 % | 341 | Red, navegador o huella digital | Atribuida |
| `id_26` | Identidad | DOUBLE | 96,4 % | 96,4 % | 95 | Red, navegador o huella digital | Atribuida |
| `id_27` | Identidad | VARCHAR | 96,4 % | 96,4 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_28` | Identidad | VARCHAR | 2,3 % | 3,6 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_29` | Identidad | VARCHAR | 2,3 % | 3,6 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_30` | Identidad | VARCHAR | 46,2 % | 50,2 % | 75 | Red, navegador o huella digital | Atribuida |
| `id_31` | Identidad | VARCHAR | 2,7 % | 3,7 % | 130 | Red, navegador o huella digital | Atribuida |
| `id_32` | Identidad | DOUBLE | 46,2 % | 50,2 % | 4 | Red, navegador o huella digital | Atribuida |
| `id_33` | Identidad | VARCHAR | 49,2 % | 50,2 % | 260 | Red, navegador o huella digital | Atribuida |
| `id_34` | Identidad | VARCHAR | 46,1 % | 49,1 % | 4 | Red, navegador o huella digital | Atribuida |
| `id_35` | Identidad | VARCHAR | 2,2 % | 3,5 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_36` | Identidad | VARCHAR | 2,2 % | 3,5 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_37` | Identidad | VARCHAR | 2,2 % | 3,5 % | 2 | Red, navegador o huella digital | Atribuida |
| `id_38` | Identidad | VARCHAR | 2,2 % | 3,5 % | 2 | Red, navegador o huella digital | Atribuida |
| `DeviceType` | Dispositivo | VARCHAR | 2,4 % | 3,5 % | 2 | Tipo o modelo de dispositivo | Dataset |
| `DeviceInfo` | Dispositivo | VARCHAR | 17,7 % | 18,9 % | 1.786 | Tipo o modelo de dispositivo | Dataset |
