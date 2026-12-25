# Diccionario de variables

> Generado con `uv run bankguard feature-report`. No editar a mano.

- **Origen.** *Básica*: la tiene cualquier entidad. *Propia*: calculada en este proyecto.
  *Proveedor*: llega ya calculada y sin fórmula publicada.
- **AUC posterior.** Capacidad para ordenar el fraude en un periodo posterior con lo aprendido en
  uno anterior. 0,5 equivale al azar.
- **Cambio.** Índice de estabilidad de población entre ambos periodos. Más de 0,25 es un cambio
  importante.

Todas las ventanas terminan un segundo antes de la operación y abarcan 30 días como
máximo.

| Variable | Origen | Grupo | Descripción | Con dato | AUC posterior | Cambio | Se usa |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `amount` | Básica | Operación | Importe de la operación | 100,0 % | 0,590 | 0,007 | Sí |
| `amount_cents` | Propia | Importe | Parte decimal del importe | 100,0 % | 0,674 | 0,003 | Sí |
| `amount_sub_cent` | Propia | Importe | 1 si tiene más de dos decimales, compatible con cambio de divisa | 100,0 % | 0,636 | 0,001 | Sí |
| `amount_product_ratio_30d` | Propia | Importe | Importe entre la media del mismo producto en 30 días | 100,0 % | 0,643 | 0,468 | No: cambia demasiado dentro de train |
| `hour` | Propia | Tiempo | Hora del día, según el reloj del dataset | 100,0 % | 0,565 | 0,008 | Sí |
| `hour_sin` | Propia | Tiempo | Hora como posición en un círculo (seno) | 100,0 % | 0,551 | 0,002 | Sí |
| `hour_cos` | Propia | Tiempo | Hora como posición en un círculo (coseno) | 100,0 % | 0,522 | 0,010 | Sí |
| `weekday` | Propia | Tiempo | Día dentro de un ciclo de siete; no se sabe cuál es lunes | 100,0 % | 0,499 | 0,001 | No: no ordena el periodo siguiente |
| `client_count_1h` | Propia | Cliente | Operaciones del cliente en la hora anterior | 99,9 % | 0,584 | 0,008 | Sí |
| `client_count_24h` | Propia | Cliente | Operaciones del cliente en las 24 horas anteriores | 99,9 % | 0,630 | 0,009 | Sí |
| `client_count_7d` | Propia | Cliente | Operaciones del cliente en los 7 días anteriores | 99,9 % | 0,651 | 0,008 | Sí |
| `client_count_30d` | Propia | Cliente | Operaciones del cliente en los 30 días anteriores | 99,9 % | 0,602 | 0,008 | Sí |
| `client_amount_24h` | Propia | Cliente | Importe gastado por el cliente en las 24 horas anteriores | 99,9 % | 0,625 | 0,011 | No: equivale a client_count_24h |
| `client_hours_since_previous` | Propia | Cliente | Horas desde su operación anterior, hasta 30 días | 59,7 % | 0,661 | 0,005 | Sí |
| `client_amount_mean_30d` | Propia | Cliente | Importe medio del cliente en 30 días | 59,7 % | 0,610 | 0,005 | Sí |
| `client_amount_max_30d` | Propia | Cliente | Importe máximo del cliente en 30 días | 59,7 % | 0,589 | 0,005 | Sí |
| `client_amount_ratio_30d` | Propia | Cliente | Importe entre el importe medio del cliente | 59,7 % | 0,559 | 0,002 | Sí |
| `client_amount_deviation_30d` | Propia | Cliente | Desviaciones típicas respecto a su media, con dos o más | 40,3 % | 0,585 | 0,001 | Sí |
| `client_same_amount_30d` | Propia | Cliente | Operaciones anteriores del cliente con el mismo importe | 99,9 % | 0,552 | 0,008 | Sí |
| `client_new_product` | Propia | Cliente | 1 si el cliente no había usado ese producto en 30 días | 59,7 % | 0,556 | 0,001 | Sí |
| `client_new_device` | Propia | Cliente | 1 si el cliente no había usado ese dispositivo en 30 días | 9,7 % | 0,634 | 0,001 | Sí |
| `client_new_email` | Propia | Cliente | 1 si el cliente no había usado ese dominio de email en 30 días | 48,0 % | 0,549 | 0,002 | Sí |
| `card_count_1h` | Propia | Tarjeta | Operaciones de la tarjeta en la hora anterior | 100,0 % | 0,547 | 0,008 | Sí |
| `card_count_24h` | Propia | Tarjeta | Operaciones de la tarjeta en las 24 horas anteriores | 100,0 % | 0,548 | 0,010 | Sí |
| `card_clients_24h` | Propia | Tarjeta | Clientes distintos de la tarjeta en las 24 horas anteriores | 100,0 % | 0,598 | 0,008 | No: equivale a card_count_24h |
| `card_hours_since_previous` | Propia | Tarjeta | Horas desde la operación anterior de la tarjeta | 97,3 % | 0,575 | 0,004 | Sí |
| `card_amount_ratio_30d` | Propia | Tarjeta | Importe entre el importe medio de la tarjeta en 30 días | 97,3 % | 0,564 | 0,004 | Sí |
| `card_new_address` | Propia | Tarjeta | 1 si la tarjeta no había usado esa dirección en 30 días | 85,8 % | 0,653 | 0,001 | Sí |
| `device_count_24h` | Propia | Uso del dispositivo | Operaciones del dispositivo en las 24 horas anteriores | 18,0 % | 0,695 | 0,015 | Sí |
| `device_cards_24h` | Propia | Uso del dispositivo | Tarjetas distintas del dispositivo en las 24 horas anteriores | 18,0 % | 0,695 | 0,008 | No: equivale a device_count_24h |
| `card_share_30d` | Propia | Frecuencia | Parte de las operaciones de 30 días que son de esa tarjeta | 100,0 % | 0,565 | 0,016 | Sí |
| `address_share_30d` | Propia | Frecuencia | Parte de las operaciones de 30 días que son de esa dirección | 88,2 % | 0,673 | 0,490 | No: cambia demasiado dentro de train |
| `email_share_30d` | Propia | Frecuencia | Parte de las operaciones de 30 días que son de ese dominio | 84,3 % | 0,509 | 4,135 | No: cambia demasiado dentro de train |
| `device_share_30d` | Propia | Frecuencia | Parte de las operaciones de 30 días que son de ese dispositivo | 18,0 % | 0,693 | 0,137 | Sí |
| `emails_match` | Básica | Email | 1 si comprador y destinatario usan el mismo dominio | 16,8 % | 0,674 | 0,001 | Sí |
| `purchaser_email` | Básica | Email | Dominio del comprador, corregido | 84,3 % | 0,579 | 0,005 | Sí |
| `recipient_email` | Básica | Email | Dominio del destinatario, corregido | 18,3 % | 0,688 | 0,003 | Sí |
| `product` | Básica | Operación | Código de producto | 100,0 % | 0,693 | 0,004 | Sí |
| `card_network` | Básica | Operación | Red de la tarjeta | 100,0 % | 0,485 | 0,002 | No: no ordena el periodo siguiente |
| `card_type` | Básica | Operación | Débito, crédito o cargo; vacío si es ambiguo | 100,0 % | 0,627 | 0,005 | Sí |
| `card2` | Básica | Operación | Atributo anonimizado | 98,6 % | 0,588 | 0,017 | Sí |
| `card3` | Básica | Operación | Atributo anonimizado | 100,0 % | 0,655 | 0,002 | Sí |
| `card5` | Básica | Operación | Atributo anonimizado | 99,5 % | 0,615 | 0,047 | Sí |
| `country_code` | Básica | Operación | País codificado | 88,2 % | 0,657 | 0,001 | Sí |
| `dist1` | Básica | Operación | Distancia entre ubicaciones; atribuido | 41,9 % | 0,596 | 0,015 | Sí |
| `dist2` | Básica | Operación | Distancia entre ubicaciones; atribuido | 5,8 % | 0,552 | 0,029 | Sí |
| `device_type` | Básica | Dispositivo | Ordenador o móvil | 18,0 % | 0,693 | 0,000 | Sí |
| `os_family` | Básica | Dispositivo | Familia del sistema operativo | 7,2 % | 0,535 | 0,003 | Sí |
| `browser_family` | Básica | Dispositivo | Familia del navegador | 18,0 % | 0,692 | 0,001 | Sí |
| `screen_pixels` | Básica | Dispositivo | Píxeles de la pantalla | 6,7 % | 0,537 | 0,002 | Sí |
| `id_01` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 18,4 % | 0,697 | 0,004 | Sí |
| `id_02` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 18,0 % | 0,689 | 0,016 | Sí |
| `id_03` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 8,5 % | 0,633 | 0,000 | Sí |
| `id_04` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 8,5 % | 0,632 | 0,000 | Sí |
| `id_05` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,6 % | 0,688 | 0,002 | Sí |
| `id_06` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,6 % | 0,689 | 0,001 | Sí |
| `id_07` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,505 | 0,001 | No: casi siempre ausente |
| `id_08` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,503 | 0,001 | No: casi siempre ausente |
| `id_09` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 9,5 % | 0,647 | 0,000 | Sí |
| `id_10` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 9,5 % | 0,646 | 0,000 | Sí |
| `id_11` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 18,0 % | 0,689 | 0,000 | Sí |
| `id_13` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,0 % | 0,679 | 0,345 | No: cambia demasiado dentro de train |
| `id_14` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 7,6 % | 0,536 | 0,003 | Sí |
| `id_17` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,9 % | 0,693 | 0,004 | Sí |
| `id_18` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 5,7 % | 0,555 | 0,001 | Sí |
| `id_19` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,9 % | 0,689 | 0,005 | Sí |
| `id_20` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 17,9 % | 0,693 | 0,012 | Sí |
| `id_21` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,504 | 0,001 | No: casi siempre ausente |
| `id_22` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,503 | 0,000 | No: casi siempre ausente |
| `id_24` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,5 % | 0,505 | 0,000 | No: casi siempre ausente |
| `id_25` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,504 | 0,000 | No: casi siempre ausente |
| `id_26` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 0,6 % | 0,505 | 0,001 | No: casi siempre ausente |
| `id_32` | Proveedor | Identidad anónima | Atributo numérico anonimizado | 7,2 % | 0,536 | 0,003 | Sí |
| `id_12` | Proveedor | Identidad anónima | Atributo anonimizado | 18,4 % | 0,690 | 0,000 | Sí |
| `id_15` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,695 | 0,002 | Sí |
| `id_16` | Proveedor | Identidad anónima | Atributo anonimizado | 16,1 % | 0,667 | 0,001 | Sí |
| `id_23` | Proveedor | Identidad anónima | Atributo anonimizado | 0,6 % | 0,505 | 0,000 | No: casi siempre ausente |
| `id_27` | Proveedor | Identidad anónima | Atributo anonimizado | 0,6 % | 0,505 | 0,000 | No: casi siempre ausente |
| `id_28` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,697 | 0,000 | Sí |
| `id_29` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,697 | 0,000 | Sí |
| `id_34` | Proveedor | Identidad anónima | Atributo anonimizado | 7,1 % | 0,536 | 0,003 | Sí |
| `id_35` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,694 | 0,004 | Sí |
| `id_36` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,690 | 0,000 | Sí |
| `id_37` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,689 | 0,000 | Sí |
| `id_38` | Proveedor | Identidad anónima | Atributo anonimizado | 18,0 % | 0,692 | 0,013 | Sí |
| `has_identity` | Propia | Ausencia | 1 si hay datos de identidad | 100,0 % | 0,689 | 0,000 | Sí |
| `missing_deltas` | Propia | Ausencia | Columnas D ausentes | 100,0 % | 0,672 | 0,192 | Sí |
| `missing_matches` | Propia | Ausencia | Columnas M ausentes | 100,0 % | 0,716 | 0,400 | No: cambia demasiado dentro de train |
| `C1` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,590 | 0,001 | Sí |
| `C2` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,610 | 0,000 | Sí |
| `C3` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,501 | 0,000 | Sí |
| `C4` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,701 | 0,001 | Sí |
| `C5` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,663 | 0,000 | Sí |
| `C6` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,549 | 0,000 | Sí |
| `C7` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,657 | 0,000 | Sí |
| `C8` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,706 | 0,000 | No: equivale a has_identity |
| `C9` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,693 | 0,024 | Sí |
| `C10` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,702 | 0,000 | Sí |
| `C11` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,590 | 0,001 | Sí |
| `C12` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,671 | 0,032 | Sí |
| `C13` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,643 | 0,002 | Sí |
| `C14` | Proveedor | Recuentos C | Recuento del proveedor; atribuido | 100,0 % | 0,636 | 0,001 | Sí |
| `D1` | Proveedor | Diferencias D | Días entre eventos; atribuido | 99,9 % | 0,647 | 0,012 | Sí |
| `D2` | Proveedor | Diferencias D | Días entre eventos; atribuido | 54,6 % | 0,660 | 0,018 | Sí |
| `D3` | Proveedor | Diferencias D | Días entre eventos; atribuido | 58,3 % | 0,649 | 0,004 | Sí |
| `D4` | Proveedor | Diferencias D | Días entre eventos; atribuido | 78,5 % | 0,609 | 0,029 | Sí |
| `D5` | Proveedor | Diferencias D | Días entre eventos; atribuido | 51,6 % | 0,685 | 0,003 | Sí |
| `D6` | Proveedor | Diferencias D | Días entre eventos; atribuido | 12,0 % | 0,645 | 0,001 | Sí |
| `D7` | Proveedor | Diferencias D | Días entre eventos; atribuido | 6,3 % | 0,623 | 0,001 | Sí |
| `D8` | Proveedor | Diferencias D | Días entre eventos; atribuido | 9,5 % | 0,651 | 0,001 | Sí |
| `D10` | Proveedor | Diferencias D | Días entre eventos; atribuido | 93,3 % | 0,653 | 0,026 | Sí |
| `D11` | Proveedor | Diferencias D | Días entre eventos; atribuido | 55,5 % | 0,689 | 0,315 | No: cambia demasiado dentro de train |
| `D12` | Proveedor | Diferencias D | Días entre eventos; atribuido | 11,2 % | 0,646 | 0,001 | No: equivale a D6 |
| `D13` | Proveedor | Diferencias D | Días entre eventos; atribuido | 10,7 % | 0,637 | 0,002 | Sí |
| `D14` | Proveedor | Diferencias D | Días entre eventos; atribuido | 10,3 % | 0,649 | 0,002 | Sí |
| `D15` | Proveedor | Diferencias D | Días entre eventos; atribuido | 92,0 % | 0,647 | 0,071 | Sí |
| `M1` | Proveedor | Coincidencias M | 1 si coinciden los datos | 55,8 % | 0,669 | 0,301 | No: cambia demasiado dentro de train |
| `M2` | Proveedor | Coincidencias M | 1 si coinciden los datos | 55,8 % | 0,673 | 0,302 | No: cambia demasiado dentro de train |
| `M3` | Proveedor | Coincidencias M | 1 si coinciden los datos | 55,8 % | 0,677 | 0,302 | No: cambia demasiado dentro de train |
| `M5` | Proveedor | Coincidencias M | 1 si coinciden los datos | 44,5 % | 0,542 | 0,000 | Sí |
| `M6` | Proveedor | Coincidencias M | 1 si coinciden los datos | 77,2 % | 0,691 | 0,000 | Sí |
| `M7` | Proveedor | Coincidencias M | 1 si coinciden los datos | 44,1 % | 0,646 | 0,345 | No: cambia demasiado dentro de train |
| `M8` | Proveedor | Coincidencias M | 1 si coinciden los datos | 44,1 % | 0,649 | 0,345 | No: cambia demasiado dentro de train |
| `M9` | Proveedor | Coincidencias M | 1 si coinciden los datos | 44,1 % | 0,649 | 0,346 | No: cambia demasiado dentro de train |
| `M4` | Proveedor | Coincidencias M | Tipo de coincidencia | 56,3 % | 0,655 | 0,000 | Sí |

De las 339 variables V se usan 183. El detalle de todas está en
[feature_dictionary.csv](feature_dictionary.csv).

## Columnas que no se ofrecen al modelo

| Columna | Motivo |
| --- | --- |
| `TransactionID` | Clave de la operación |
| `TransactionDT` | Un modelo memorizaría el periodo |
| `isFraud` | Es el objetivo |
| `card1` | Identifica la tarjeta; se usan su historial y su frecuencia |
| `addr1` | Identifica la zona; se usa su frecuencia |
| `D9` | Equivale a la hora del día |
| `DeviceInfo` | Miles de modelos; se usan su historial y su frecuencia |
| `id_30` | Versiones; se agrupan en la familia del sistema |
| `id_31` | Versiones; se agrupan en la familia del navegador |
| `id_33` | Texto; se convierte en píxeles |
