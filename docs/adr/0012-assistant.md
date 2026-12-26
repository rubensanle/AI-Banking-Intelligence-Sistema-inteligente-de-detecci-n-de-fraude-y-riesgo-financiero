# ADR 0012: asistente de análisis

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

Se quiere preguntar a la plataforma en lenguaje natural. Un modelo de lenguaje puede inventar cifras,
obedecer texto malicioso o presentar una simulación como un hecho.

## Decisión

- **El modelo de lenguaje no accede a la base de datos.** Elige entre ocho herramientas de lectura con
  argumentos cerrados. No existe ninguna que ejecute SQL, bloquee operaciones o cambie el umbral.
- **Los permisos no dependen de las instrucciones.** Las consultas están escritas en el código y usan un
  rol que solo puede leer `marts`, dentro de una transacción de solo lectura y con tiempo máximo.
- **Cada cifra de la respuesta se busca en los resultados.** Si falta alguna, se pide una corrección. Si
  sigue sin aparecer, se avisa a la persona.
- **Cada respuesta deja un registro:** pregunta, herramientas, argumentos, resultados, modelo y versión de
  las instrucciones.
- **Claude Opus 5.6 con la biblioteca oficial.** El modelo y el esfuerzo se cambian en la configuración. Si
  un filtro de seguridad rechaza una pregunta legítima, la API puede pasarla a otro modelo de Claude; el
  registro indica cuál respondió.
- **El bucle de herramientas es propio.** Son unas cien líneas y permiten el control de cifras y el registro.
- **Una API con FastAPI y una interfaz con Streamlit.** La interfaz solo habla con la API: no tiene acceso a
  la base ni a la clave del modelo de lenguaje.

## Alternativas

- **Que el modelo escriba SQL:** responde a más preguntas, pero puede calcular mal sin que se note y amplía
  lo que puede hacer un ataque.
- **RAG con una base vectorial:** las respuestas son cifras estructuradas, y buscarlas por parecido es peor
  que consultarlas. Sería útil con cientos de documentos.
- **LangChain u otro marco:** añade dependencias y oculta el bucle que interesa controlar.
- **Managed Agents de Anthropic:** alojan el bucle. Aquí se necesita intervenir en cada paso y las
  herramientas leen una base local.

## Consecuencias

- Solo contesta lo que cubren las herramientas; para lo demás dice que no lo sabe.
- El control no detecta una cifra real atribuida a otra categoría. Por eso existen las preguntas con
  respuesta conocida.
- Las preguntas y los resultados de las herramientas se envían a Anthropic. Con datos reales de clientes
  haría falta revisar el contrato, la retención y la protección de datos. Opus 5.6 exige retener 30 días.
- Las conversaciones viven en la memoria de un solo proceso y se pierden al reiniciar.
