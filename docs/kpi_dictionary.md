# Diccionario de KPIs

> Generado con `uv run bankguard dashboard`. No editar a mano.

Las medidas de coste usan supuestos de `configs/economics.yaml`. Las del modelo solo
cuentan operaciones con predicción.

## 1. Volumen

### Total de operaciones

Operaciones con etiqueta en el periodo elegido.

```dax
COUNTROWS(Operaciones)
```

### Fraudes

Operaciones etiquetadas como fraude.

```dax
CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Es fraude] = 1))
```

### Tasa de fraude

Fraudes entre el total de operaciones.

```dax
DIVIDE([Fraudes], [Total de operaciones])
```

### Importe total

Suma de los importes.

```dax
SUM(Operaciones[Importe])
```

### Importe defraudado

Suma de los importes de los fraudes, detectados o no.

```dax
CALCULATE([Importe total], KEEPFILTERS(Operaciones[Es fraude] = 1))
```

### Operaciones sospechosas

Operaciones que cumplen alguna de las cuatro reglas sencillas. No es el modelo.

```dax
CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Cumple una regla] = 1))
```

## 2. Modelo

### Operaciones evaluadas

Operaciones con predicción de un modelo que no las había visto.

```dax
CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Puesto del día] >= 1))
```

### Capacidad diaria

Revisiones al día elegidas en el filtro. Por defecto, 100.

```dax
SELECTEDVALUE(Capacidad[Revisiones al día], 100)
```

### Alertas

Operaciones de mayor riesgo de cada día, hasta llenar la capacidad.

```dax
VAR Capacidad = [Capacidad diaria]
RETURN
    CALCULATE(
        [Total de operaciones],
        KEEPFILTERS(
            Operaciones[Puesto del día] >= 1 && Operaciones[Puesto del día] <= Capacidad
        )
    )
```

### Fraudes detectados

Fraudes que reciben una alerta.

```dax
VAR Capacidad = [Capacidad diaria]
RETURN
    CALCULATE(
        [Fraudes],
        KEEPFILTERS(
            Operaciones[Puesto del día] >= 1 && Operaciones[Puesto del día] <= Capacidad
        )
    )
```

### Falsas alarmas

Alertas sobre operaciones legítimas.

```dax
[Alertas] - [Fraudes detectados]
```

### Fraudes evaluados

Fraudes entre las operaciones evaluadas.

```dax
CALCULATE([Fraudes], KEEPFILTERS(Operaciones[Puesto del día] >= 1))
```

### Fraudes no detectados

Fraudes evaluados que no reciben alerta.

```dax
[Fraudes evaluados] - [Fraudes detectados]
```

### Tasa de detección

Fraudes detectados entre todos los fraudes evaluados (recall).

```dax
DIVIDE([Fraudes detectados], [Fraudes evaluados])
```

### Precisión

Alertas que resultan ser fraude.

```dax
DIVIDE([Fraudes detectados], [Alertas])
```

### Tasa de alertas

Alertas entre las operaciones evaluadas.

```dax
DIVIDE([Alertas], [Operaciones evaluadas])
```

### Tasa de falsos positivos

Operaciones legítimas que reciben una alerta.

```dax
DIVIDE([Falsas alarmas], [Operaciones evaluadas] - [Fraudes evaluados])
```

### PR-AUC

Calidad del orden por riesgo: 1 es perfecto y el azar equivale a la tasa de fraude. Se calcula en Python para cada periodo completo y no cambia con otros filtros.

```dax
IF(HASONEVALUE(Periodo[Periodo]), MAX(Periodo[PR-AUC del periodo]))
```

### Importe defraudado detectado

Importe de los fraudes que reciben una alerta.

```dax
VAR Capacidad = [Capacidad diaria]
RETURN
    CALCULATE(
        [Importe defraudado],
        KEEPFILTERS(
            Operaciones[Puesto del día] >= 1 && Operaciones[Puesto del día] <= Capacidad
        )
    )
```

### Importe defraudado evaluado

Importe de los fraudes entre las operaciones evaluadas.

```dax
CALCULATE([Importe defraudado], KEEPFILTERS(Operaciones[Puesto del día] >= 1))
```

## 3. Costes simulados

### Pérdida estimada por fraude

Importe y gestión de los fraudes, menos lo que evita la revisión. Simulada.

```dax
VAR Gestion = SELECTEDVALUE(Escenario[Gestión de un fraude], 20)
VAR Evitada = SELECTEDVALUE(Escenario[Pérdida evitada], 0.9)
VAR SinRevisar = [Importe defraudado evaluado] + Gestion * [Fraudes evaluados]
VAR Revisado = [Importe defraudado detectado] + Gestion * [Fraudes detectados]
RETURN
    SinRevisar - Evitada * Revisado
```

### Coste de revisión

Alertas por el coste supuesto de revisar cada una.

```dax
SELECTEDVALUE(Escenario[Revisar una alerta], 5) * [Alertas]
```

### Coste de falsas alarmas

Falsas alarmas por el coste supuesto de cada una.

```dax
SELECTEDVALUE(Escenario[Falsa alarma], 10) * [Falsas alarmas]
```

### Coste total simulado

Pérdida por fraude, revisiones y falsas alarmas.

```dax
[Pérdida estimada por fraude] + [Coste de revisión] + [Coste de falsas alarmas]
```

### Coste sin revisar

Lo que costaría el fraude si nadie revisara nada.

```dax
[Importe defraudado evaluado] + SELECTEDVALUE(Escenario[Gestión de un fraude], 20) * [Fraudes evaluados]
```

### Coste frente a no revisar

Por debajo del 100 %, revisar compensa en el escenario elegido.

```dax
DIVIDE([Coste total simulado], [Coste sin revisar])
```

## 4. Apoyo

### Celda de la matriz

Recuento de cada celda de la matriz de confusión.

```dax
VAR Realidad = SELECTEDVALUE(Matriz[Realidad])
VAR Decision = SELECTEDVALUE(Matriz[Decisión])
RETURN
    SWITCH(
        TRUE(),
        Realidad = "Fraude" && Decision = "Con alerta", [Fraudes detectados],
        Realidad = "Fraude" && Decision = "Sin alerta", [Fraudes no detectados],
        Realidad = "Legítima" && Decision = "Con alerta", [Falsas alarmas],
        Realidad = "Legítima" && Decision = "Sin alerta",
            [Operaciones evaluadas] - [Fraudes evaluados] - [Falsas alarmas]
    )
```

### Coste por concepto

Reparte el coste simulado en sus partes y lo compara con no revisar.

```dax
SWITCH(
    SELECTEDVALUE(Conceptos[Concepto de coste]),
    "Fraude no evitado", [Pérdida estimada por fraude],
    "Revisión", [Coste de revisión],
    "Falsas alarmas", [Coste de falsas alarmas],
    "Si nadie revisara", [Coste sin revisar]
)
```

### PR-AUC semanal

PR-AUC de cada semana evaluada.

```dax
MAX(Semanas[PR-AUC de la semana])
```

### PSI semanal

Cambio de las puntuaciones respecto a validación. Por debajo de 0,1 se considera estable.

```dax
MAX(Semanas[PSI de la semana])
```

### Precisión según umbral

Precisión si se avisa desde esa probabilidad, sin límite diario.

```dax
AVERAGE(Umbrales[Precisión del umbral])
```

### Detección según umbral

Fraudes detectados si se avisa desde esa probabilidad.

```dax
AVERAGE(Umbrales[Detección del umbral])
```

### Fraude según patrón

Operaciones con el patrón que son fraude, en todo el periodo con etiquetas.

```dax
MAX(Reglas[Fraude con el patrón])
```

### Peso del factor

Cuánto sube (positivo) o baja el riesgo ese factor, en log-odds: media de las alertas seleccionadas. Cuenta cuando está entre los cinco principales de la operación.

```dax
DIVIDE(
    VAR Capacidad = [Capacidad diaria]
RETURN
    CALCULATE(
        SUM(Factores[Contribución]),
        KEEPFILTERS(
            Operaciones[Puesto del día] >= 1 && Operaciones[Puesto del día] <= Capacidad
        )
    ),
    [Alertas]
)
```
