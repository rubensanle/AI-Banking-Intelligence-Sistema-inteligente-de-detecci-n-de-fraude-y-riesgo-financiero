# Demo

Un recorrido de cinco minutos por la plataforma, con lo que hay que hacer, lo que se verá y lo que conviene
decir. Todas las cifras son reales y proceden del periodo de prueba.

**Vídeo sin instalar nada:** [bankguard-demo.mp4](../demo/bankguard-demo.mp4), sin sonido y con
subtítulos. La interfaz se grabó en uso, con los datos y el modelo reales.

## Antes de empezar

Hace falta la instalación completa: ver la [guía de despliegue](deployment.md).

```powershell
docker compose --profile app up --detach --wait
uv run python scripts/check_deployment.py
```

Deben salir seis líneas que empiezan por `OK`. Abre después:

- La interfaz: <http://127.0.0.1:8501>.
- El panel: `Invoke-Item artifacts\dashboard\BANKGUARD.pbip`. Tarda en cargar, así que ábrelo antes.
- La API, si el público es técnico: <http://127.0.0.1:8000/docs>.

## Recorrido

### 1. El problema (30 segundos)

En el panel, página **Resumen ejecutivo**.

> «Hay 590.540 operaciones y un 3,5 % es fraude. El equipo solo puede revisar unas pocas. La pregunta es
> cuáles.»

### 2. Un acierto, un error y un fraude que se escapa (2 minutos)

En la interfaz, **Operaciones**. Escribe cada número en «Identificador» y pulsa Intro.

| Operación | Riesgo | Realidad | Qué decir |
|---|---|---|---|
| `3571633` | 100,0 % | Fraude | «Acierta. Las barras son las razones. Es un redondeo: el modelo nunca está seguro del todo.» |
| `3569699` | 99,8 % | Legítima | «Se equivoca, y con mucha seguridad. Por eso decide una persona y no se bloquea nada.» |
| `3571377` | 5,8 % | Fraude | «Este se escapa. Con 100 revisiones diarias ocurre con el 46,4 % de los fraudes.» |

Las tres se eligieron con una regla fija, no por conveniencia: ver la
[explicación del modelo](../reports/explainability.md). Enseñar los errores da más confianza que esconderlos.

### 3. La decisión de negocio (1 minuto)

En **Simulación**, elige «Un número fijo al día» y sube de 150 a 200.

> «Con 200 revisiones se detecta el 67,9 % de los fraudes, en lugar del 53,6 % con 100. Pero la precisión baja
> del 55,5 % al 35,2 %. El coste usa supuestos míos, no datos de un banco.»

Fíjate en la fila **Fricción alta**: si molestar a un cliente cuesta más, 200 revisiones salen peor que 100
(72,81 frente a 68,27). El punto óptimo depende del negocio, no del modelo.

### 4. La confianza (1 minuto)

Abre el [informe de vigilancia](../reports/monitoring.md).

> «Los datos nuevos han cambiado y las predicciones casi no. No sé si acierta menos, porque no hay etiquetas.
> El sistema responde "no se puede saber", y me parece la respuesta correcta.»

### 5. Cierre (30 segundos)

> «Su mayor límite es que el 74,4 % del peso procede de variables que el proveedor no explica. En un banco
> empezaría por ahí.»

## El asistente

La página **Analista** necesita una clave de Claude y cada pregunta tiene un coste. **No la enseñes en directo sin
haberla probado antes**: sus respuestas con un modelo real todavía no están evaluadas. Sin clave, la página avisa y
el resto funciona.

## Si algo falla

| Problema | Qué hacer |
|---|---|
| La interfaz no abre | `docker compose --profile app up --detach --wait` y espera un minuto |
| «El servicio no está disponible» | PostgreSQL está parado o vacío: ver [problemas frecuentes](deployment.md#problemas-frecuentes) |
| El panel sale vacío | Pulsa **Actualizar ahora** |
| No hay tiempo para arreglarlo | Usa el vídeo o las capturas del [README](../../README.md) |

## Guion del vídeo

Dura 2 minutos y 22 segundos. Para narrarlo con tu voz, lee la segunda columna cuando llegue cada momento.

| Momento | Qué decir |
|---|---|
| 0:00 | BANKGUARD AI ayuda a decidir qué operaciones revisar cuando un equipo no puede revisarlas todas. |
| 0:07 | Hay 590.540 operaciones y un 3,5 % es fraude. No avisar nunca acertaría el 96,5 % de las veces, así que la exactitud no sirve. |
| 0:17 | Dirección ve cuánto fraude hay, cuánto se detecta y qué costaría. Los costes son supuestos. |
| 0:28 | El fraude no se reparte por igual: el producto C tiene casi seis veces más que el W. |
| 0:36 | El analista recibe las operaciones ordenadas por riesgo. El modelo ordena y una persona decide. |
| 0:43 | Aquí acierta. Las barras enseñan qué razones pesan más. |
| 0:53 | Aquí se equivoca, y con mucha seguridad. Por eso no se bloquea nada de forma automática. |
| 1:03 | Y este fraude se escapa. Con 100 revisiones diarias ocurre con el 46,4 %. |
| 1:14 | El simulador calcula qué pasaría si avisáramos de otra forma. |
| 1:20 | Con 200 revisiones se detectan más fraudes, pero dos de cada tres alertas son falsas. Es una decisión de negocio. |
| 1:33 | Un asistente responde con ocho consultas cerradas. Todavía falta evaluarlo con un modelo de lenguaje real. |
| 1:44 | Los datos nuevos han cambiado y las predicciones apenas. Sin etiquetas, no se puede saber si acierta menos. |
| 1:55 | Se instala con Docker y solo se abre en el propio equipo. |
| 2:04 | Detecta el 53,6 % de los fraudes con 100 revisiones. Su mayor límite: el 74,4 % de su peso son variables que nadie explica. |
| 2:15 | El código y la documentación están en el repositorio. |
