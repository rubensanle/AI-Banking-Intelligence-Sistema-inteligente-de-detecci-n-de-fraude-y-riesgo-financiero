[English](README.en.md) · **Español**

# BANKGUARD AI

[![CI](https://github.com/rubensanle/AI-Banking-Intelligence-Sistema-inteligente-de-detecci-n-de-fraude-y-riesgo-financiero/actions/workflows/ci.yml/badge.svg)](https://github.com/rubensanle/AI-Banking-Intelligence-Sistema-inteligente-de-detecci-n-de-fraude-y-riesgo-financiero/actions/workflows/ci.yml)

**Qué operaciones revisar cuando un equipo de fraude no puede revisarlas todas.** Una plataforma completa: desde
los datos en bruto hasta el panel de dirección, con un modelo explicado, desplegado y vigilado.

[Caso de estudio](docs/CASE_STUDY.pdf) · [Vídeo de dos minutos](docs/demo/bankguard-demo.mp4) ·
[Documentación técnica](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.pdf) · [Model Card](docs/MODEL_CARD.md)

> Proyecto educativo y de portfolio con datos públicos. No es una solución bancaria certificada y no debe
> utilizarse para tomar decisiones sobre clientes reales.

![Panel de Power BI: resumen ejecutivo](docs/figures/dashboard/resumen.jpg)

## Resultado

Medido una sola vez, con cuatro semanas que no influyeron en ninguna decisión: 61.585 operaciones y 2.277
fraudes.

| | Reglas sencillas | Modelo, 100 revisiones al día |
|---|---|---|
| Alertas al día | 715 | **100** |
| Alertas que son fraude | 8,8 % | **55,5 %** |
| Fraudes detectados | **60,6 %** | 53,6 % |
| Coste simulado frente a no revisar | 91,4 % | **60,9 %** |

Con las mismas alertas que las reglas, el modelo detecta el 89,1 % de los fraudes. Su PR-AUC es de 0,575; un orden
al azar tendría 0,037. Los costes son supuestos: no hay ahorros reales.

## Qué incluye

| Una operación y sus razones | Cuántas alertas revisar |
|---|---|
| ![Operación con sus razones](docs/figures/app/operation.png) | ![Simulador de alertas](docs/figures/app/simulation.png) |

- **Datos:** ingesta validada, almacén PostgreSQL con dbt y consultas analíticas. 590.540 operaciones con
  etiqueta.
- **Modelo:** XGBoost calibrado, comparado con reglas, regresión logística, Random Forest y LightGBM, siempre en orden
  temporal.
- **Explicaciones:** las razones de cada alerta con SHAP, el análisis de errores y la gobernanza.
- **Negocio:** panel de Power BI, [informe ejecutivo](docs/reports/executive_report.md) y simulador de costes.
- **Uso:** API con FastAPI, interfaz con Streamlit y un asistente que solo puede hacer ocho consultas cerradas.
- **Operación:** contenedores, versiones del modelo, vigilancia e integración continua.

## Arquitectura

![Contenedores, puertos y permisos](docs/diagrams/deployment.png)

El [flujo de los datos](docs/diagrams/architecture.png) y las
[dependencias entre módulos](docs/diagrams/modules.png) tienen su propio diagrama. Cada decisión importante está
razonada en un [ADR](docs/adr/).

## Decisiones que lo definen

- **Validación temporal.** Se aprende del pasado y se examina con el futuro. La prueba se abrió una vez.
- **Ninguna variable usa fraudes anteriores.** Podría mejorar las cifras, pero un banco no conoce esas etiquetas al
  momento ([ADR 0005](docs/adr/0005-leakage-rules.md)).
- **Se elige por capacidad de revisión y coste,** no por exactitud.
- **La vigilancia no afirma lo que no sabe.** Con 506.691 operaciones posteriores sin etiqueta, los datos
  cambian, las predicciones apenas y el rendimiento queda como «no se puede saber».
- **El método se contrasta con otros datos.** Dos datasets más ponen a prueba las conclusiones, y una de ellas hubo que
  matizarla ([contraste](docs/reports/benchmark.md)).
- **El modelo de lenguaje no toca la base de datos** y cada cifra que escribe se comprueba.

## Límites

- El 74,4 % del peso del modelo procede de variables que el proveedor no explica. Es su mayor límite.
- Se escapa el 46,4 % de los fraudes con 100 revisiones diarias, sobre todo del producto W y sin datos del
  dispositivo.
- Las probabilidades más altas están infladas: sirven para ordenar, no como certeza.
- **El asistente no se ha evaluado con un modelo de lenguaje real.** Solo están probados sus consultas y controles.
- El modelo solo se ha probado con datos de una empresa y de unos seis meses. No se puede medir la equidad entre personas.

## Ponerlo en marcha

Hacen falta Git, [uv](https://docs.astral.sh/uv/) 0.14 y [Docker](https://docs.docker.com/get-started/get-docker/).

```powershell
git clone <url-del-repositorio> bankguard
cd bankguard
uv sync --locked
uv run bankguard check
```

Debe terminar con `Configuration OK`. Para verlo con datos hay que descargar el dataset de Kaggle, que no se puede
redistribuir: la [guía de despliegue](docs/guides/deployment.md) explica todos los pasos. Sin él se pueden ejecutar
los tests, que usan operaciones artificiales:

```powershell
uv run pytest tests/unit
```

## Documentación

| Si quieres... | Lee |
|---|---|
| Entenderlo en cinco minutos | [Caso de estudio](docs/CASE_STUDY.md) |
| Verlo funcionar | [Guía de la demo](docs/guides/demo.md) |
| Estudiarlo a fondo | [Documentación técnica](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.pdf) |
| Saber cuánto y cuándo falla el modelo | [Model Card](docs/MODEL_CARD.md) y [explicaciones](docs/reports/explainability.md) |
| Revisar los controles | [Gobernanza](docs/governance.md) y [vigilancia](docs/reports/monitoring.md) |
| Instalarlo | [Despliegue](docs/guides/deployment.md), [desarrollo](docs/guides/development.md) y [configuración](docs/guides/configuration.md) |
| Conocer los datos | [Análisis exploratorio](notebooks/01_ieee_cis_eda.ipynb), [calidad](docs/reports/data_quality.md) y [diccionario](docs/data_dictionary.md) |
| Ver el resto de resultados | [Informes](docs/reports/) |
| Contribuir | [Convenciones](CONTRIBUTING.md) y [tests](docs/guides/testing.md) |

## Estructura

```text
src/bankguard/    paquete: datos, variables, modelos, explicaciones, API, interfaz y vigilancia
warehouse/        proyecto dbt: modelos y tests SQL
dashboard/        proyecto de Power BI, sin datos
sql/              esquema inicial y consultas analíticas
docker/           imágenes de PostgreSQL, de la API y de la interfaz
notebooks/        análisis exploratorio
configs/          configuración versionada, sin secretos
tests/            tests unitarios y de integración
scripts/          documentación, mediciones y comprobación del despliegue
docs/             documentación, informes, guías, ADR y diagramas
data/             datasets locales, nunca versionados
```
