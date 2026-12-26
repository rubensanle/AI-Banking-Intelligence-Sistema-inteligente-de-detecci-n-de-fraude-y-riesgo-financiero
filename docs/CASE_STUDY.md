---
title: "BANKGUARD AI"
subtitle: "Qué operaciones revisar cuando no se pueden revisar todas"
author: "rubensanle"
version: "1.0.0"
date: "26 de diciembre de 2026"
kind: "Caso de estudio ejecutivo"
brief: true
disclaimer: "Proyecto educativo con datos públicos y anónimos. No es una solución bancaria certificada. Los costes son supuestos: no hay ahorros reales."
---

# En resumen

Un equipo de fraude solo puede revisar una parte mínima de las operaciones. BANKGUARD AI decide **en qué orden** mirarlas, explica por qué y mide qué se queda fuera.

| Cuatro semanas que el modelo no había visto | Reglas sencillas | Modelo |
|------------------------------------|------------------|------------------|
| Alertas al día | 715 | 100 |
| Alertas que son fraude | 8,8 % | 55,5 % |
| Fraudes detectados | 60,6 % | 53,6 % |
| Coste simulado, frente a no revisar | 91,4 % | 60,9 % |

Con siete veces menos alertas se detecta algo menos de fraude. Con las mismas alertas que las reglas, el modelo detecta el 89,1 %.

Cada cifra sale de un informe generado por el código, y una prueba automática avisa si deja de coincidir.

# El problema

Los datos son 590.540 pagos en línea reales y anónimos, con 20.663 fraudes: el 3,5 %. Un sistema que nunca avisara acertaría el 96,5 % de las veces y no serviría para nada. Por eso la pregunta no es cuánto acierta el modelo, sino:

- ¿Cuántos fraudes se encuentran con las revisiones que el equipo puede hacer?
- ¿A cuántos clientes legítimos se molesta?
- ¿Se puede explicar cada aviso a quien lo revisa?

# Qué se ha construido

| Quién lo usa | Qué recibe |
|---------------------|--------------------------------------------------------|
| Dirección | Un panel de Power BI de cuatro páginas y un informe con recomendaciones |
| Analista de fraude | Una lista ordenada, las razones de cada aviso y un simulador de alertas |
| Equipo de datos | Un almacén en PostgreSQL con 45 pruebas automáticas |
| Validación y auditoría | Model Card, explicaciones, versiones del modelo y vigilancia |

También hay un asistente que responde preguntas con ocho consultas cerradas. No accede a la base de datos ni decide nada. Sus respuestas con un modelo de lenguaje real están pendientes de evaluar.

![Resumen ejecutivo del panel de Power BI](figures/dashboard/resumen.jpg)

# Cuatro decisiones que cambian el resultado

**Evaluar con el futuro, una sola vez.** El modelo aprende de unas semanas y se examina con otras posteriores. Los datos del examen no influyeron en ninguna elección.

**Renunciar a la variable más tentadora.** Tras un fraude, las operaciones siguientes del mismo cliente suelen ser fraude. Usarlo podría mejorar las cifras, pero un banco no sabe al momento qué fue fraude. Ninguna variable usa etiquetas anteriores.

**Elegir por capacidad, no por un umbral de libro.** En la simulación, pasar de 100 a 200 revisiones diarias baja el coste del 60,9 % al 51,2 %. Por encima de 300 vuelve a subir: se molesta a demasiados clientes.

**Decir «no se puede saber».** Con 506.691 operaciones posteriores se ve que los datos han cambiado y que las predicciones casi no. Sin etiquetas no se puede afirmar que el modelo siga acertando, y el sistema lo dice así.

# Qué no resuelve

- **Se escapa el 46,4 % de los fraudes** con 100 revisiones. Un aumento de capacidad ayuda; no sustituye a otros controles.
- **El 74,4 % del peso del modelo** procede de variables que el proveedor no explica. Es el mayor obstáculo para usarlo en un banco.
- **Detecta peor el producto W** (25,8 % de sus fraudes) y las operaciones sin datos del dispositivo.
- **Las probabilidades más altas están infladas.** Sirven para ordenar, no para prometer una certeza.
- El modelo solo se ha probado con datos de una empresa. El método se contrastó con otro dataset real; el modelo no se puede trasladar.

# Qué haría en un banco

1. Usar el modelo solo para **ordenar** la revisión, en paralelo con las reglas actuales, durante un periodo de prueba.
2. Medir los costes propios antes de fijar cuántas alertas revisar.
3. Pedir al proveedor el significado de sus variables o limitar su peso.
4. Revisar cada semana una muestra al azar de operaciones de bajo riesgo, para descubrir el fraude que nadie busca.
5. Encargar la validación a un equipo distinto del que desarrolla.
