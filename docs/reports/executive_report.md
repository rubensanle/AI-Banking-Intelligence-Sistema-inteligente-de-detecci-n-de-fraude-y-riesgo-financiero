# Informe ejecutivo: fraude en pagos con tarjeta

**Para:** dirección de riesgos y operaciones. **Datos:** IEEE-CIS, públicos y anónimos.
**Panel:** [BANKGUARD para Power BI](../../dashboard/README.md).

Es una demostración educativa. Los costes son supuestos y el estado de las revisiones es simulado.

## En una frase

Con 100 revisiones diarias elegidas por el modelo se detecta el 53,6 % de los fraudes. Para
conseguir algo parecido con reglas sencillas harían falta unas 715 al día.

![Resumen ejecutivo](../figures/dashboard/resumen.jpg)

## Qué está pasando

- **El fraude es poco frecuente y caro.** En los seis meses con etiquetas hay 20.663 fraudes entre
  590.540 operaciones (3,5 %), por 3,08 millones de USD.
- **Se concentra.** El producto C tiene un 11,7 % de fraude, frente al 2,0 % del producto W. Las
  tarjetas de crédito (6,7 %) superan a las de débito (2,4 %).
- **Hay horas peores.** La tasa supera el 10 % hacia las 7 h del reloj del dataset, con pocas
  operaciones. La hora local real no se conoce.
- **El producto W es el punto débil.** Tiene la tasa más baja, pero mueve la mayor parte del importe
  y el modelo solo detecta el 25,8 % de sus fraudes.

![Análisis del fraude](../figures/dashboard/analisis.jpg)

## Qué aporta el modelo

En las últimas cuatro semanas, que el modelo no había visto (61.585 operaciones y 2.277 fraudes):

| | Reglas sencillas | Modelo, 100 al día |
| --- | --- | --- |
| Alertas al día | 715 | 100 |
| Alertas que son fraude | 8,8 % | 55,5 % |
| Fraudes detectados | 60,6 % | 53,6 % |
| Coste simulado frente a no revisar | 91,4 % | 60,9 % |

Casi la mitad de los fraudes se escapa con esa capacidad. Las puntuaciones se mantienen estables:
el PSI semanal no pasa de 0,026 y se suele vigilar desde 0,1.

![Rendimiento del modelo](../figures/dashboard/rendimiento.jpg)

## Recomendaciones

1. **Usar el modelo para ordenar la revisión, no para bloquear.** Casi la mitad de las alertas son
   operaciones legítimas. Decide una persona.
2. **Estudiar si compensa ampliar la capacidad.** En la simulación, pasar de 100 a 200 revisiones
   baja el coste del 60,9 % al 51,2 % de lo que costaría no revisar. Por encima de 300 vuelve a subir.
3. **Probar el orden por beneficio esperado.** Tiene en cuenta el importe. Con las mismas 100
   revisiones el coste simulado baja al 48,5 %, a cambio de detectar menos fraudes (43,0 %).
4. **Medir los costes propios antes de decidir.** Si cada falsa alarma costara 40 USD, y no 10, el
   punto de menor coste estaría entre 100 y 150 revisiones, no en 300.
5. **Buscar datos nuevos para el producto W y las operaciones sin dispositivo.** Es donde más fraude
   se escapa. El umbral no lo arregla.
6. **Revisar una muestra al azar de riesgo bajo.** Allí queda el 21,5 % de los fraudes. Sin esa
   muestra no se sabría si el fraude cambia.

![Investigación y operaciones](../figures/dashboard/investigacion.jpg)

## Qué no dice este informe

- No estima ahorros reales. Compara opciones con costes supuestos.
- No demuestra causas. Que un producto tenga más fraude no explica por qué.
- No sirve para otra entidad sin repetir el análisis con sus datos.
