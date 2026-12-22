# ADR 0001: monolito modular

- **Estado:** aceptada
- **Fecha:** 2026-12-22

## Contexto

La plataforma cubre datos, modelos, API y asistente. La desarrolla una persona, trabaja por lotes y se
ejecuta en un solo equipo.

## Decisión

Un único paquete Python, `bankguard`, con módulos de responsabilidad única y dependencias en un solo
sentido. La API y Streamlit serán procesos separados que comparten ese paquete.

## Alternativas

- **Microservicios:** permiten escalar y desplegar por separado, pero añaden red, contratos y operación
  sin que exista esa necesidad.
- **Notebooks y scripts:** rápidos al principio; difíciles de probar, reutilizar y desplegar.

## Consecuencias

- Entrenamiento y servicio comparten el código de features, lo que reduce el riesgo de
  *training-serving skew*.
- La disciplina entre módulos depende de revisiones y tests, no de fronteras de red.
- Si un componente necesitara escalar por separado, sus fronteras ya estarían definidas.
