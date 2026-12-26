# ADR 0013: versiones, despliegue e integración continua

- **Estado:** aceptada
- **Fecha:** 2026-12-26

## Contexto

Otra persona debe poder ejecutar el proyecto, saber qué modelo está usando y volver al anterior. No hay
servidores, ni usuarios reales, ni datos que se puedan publicar.

## Decisión

- **Registro de modelos de MLflow**, sobre el mismo archivo SQLite de los experimentos. Cada versión se
  identifica por la huella de su archivo. `champion` señala la activa y `previous`, la anterior.
- **Activar una versión es una orden explícita.** Registrar un modelo no lo pone en uso. Al activarlo se
  comprueban su huella y que las variables sean las mismas.
- **Dos imágenes, `api` y `app`,** desde un solo Dockerfile. La interfaz no necesita el modelo ni la base,
  así que no los conoce.
- **Ni datos ni modelo dentro de las imágenes.** Se montan en modo lectura. La licencia del dataset impide
  distribuirlo, y así cambiar de modelo no obliga a construir nada.
- **Permisos mínimos:** usuario sin privilegios, sistema de archivos de solo lectura, sin capacidades del
  núcleo, puertos solo en `127.0.0.1` y solo la contraseña que lee.
- **Imágenes base y acciones de GitHub fijadas por huella.** Una etiqueta puede cambiar de contenido.
- **Integración continua en Linux y Windows,** sin secretos y con datos artificiales. Si falta PostgreSQL,
  allí falla en lugar de omitir los tests.

## Alternativas

- **Servidor de MLflow en un contenedor:** útil en un equipo. Para una persona añade un servicio que mantener.
- **Kubernetes o Airflow:** resuelven escala y dependencias entre muchos procesos. Aquí hay tres
  contenedores y una tarea semanal.
- **Desplegar en la nube:** tiene coste y expondría un dataset que no se puede redistribuir.
- **Una sola imagen:** más simple, pero la interfaz llevaría credenciales que no usa.

## Consecuencias

- La imagen de la API ocupa 1,3 GB, porque el modelo se carga con el código que lo entrenó.
- Se excluyen las bibliotecas de NVIDIA que XGBoost pide en Linux: el proyecto no usa GPU.
- Al cambiar de modelo hay que volver a publicar las predicciones. El registro no guarda las de los periodos
  anteriores a la prueba, que salen de los candidatos entrenados en ese momento.
- La integración continua no puede comprobar los datos reales. Esa parte se ejecuta en el equipo.
