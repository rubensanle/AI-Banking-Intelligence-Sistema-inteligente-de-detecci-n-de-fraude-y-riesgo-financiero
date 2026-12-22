---
title: "BANKGUARD AI"
subtitle: "Plataforma end-to-end de detección de fraude y análisis bancario"
author: "rubensanle"
version: "0.1.0"
status: "FASE 0: inicialización y arquitectura"
date: "22 de diciembre de 2026"
disclaimer: "Proyecto educativo y de portfolio basado en datasets públicos. No es una solución bancaria certificada y no debe utilizarse para tomar decisiones sobre clientes reales."
---

# Introducción

## Qué es BANKGUARD AI

BANKGUARD AI es una plataforma de análisis de transacciones bancarias que cubre el recorrido completo de un caso de fraude: recibir los datos, comprobar su calidad, estimar la probabilidad de fraude de cada operación, explicar esa estimación y presentarla a quien debe decidir.

El sistema **prioriza y explica**. No bloquea operaciones ni decide sobre clientes: esa responsabilidad queda siempre en una persona.

## El problema de negocio

Una entidad procesa muchas más operaciones de las que su equipo de fraude puede revisar, y solo una pequeña parte es fraudulenta. Hay dos formas de equivocarse, con costes distintos:

| Error | Qué ocurre | Quién lo paga |
|-----------|-----------------------------|-----------------------------|
| Falso negativo | Un fraude pasa sin detectar | La entidad o el cliente pierden el importe |
| Falso positivo | Se alerta sobre una operación legítima | El equipo gasta tiempo de revisión y el cliente sufre fricción |

De aquí se derivan tres ideas que guían todo el proyecto:

1. **La exactitud (*accuracy*) no sirve como métrica principal.** Si un 3 % de las operaciones fuera fraude, un modelo que nunca alertara acertaría el 97 % de las veces sin detectar ninguno.
2. **La capacidad de revisión importa tanto como el modelo.** Si el equipo puede revisar cien alertas al día, lo relevante es cuántos fraudes hay entre las cien primeras. Eso miden Precision@K y Recall@K.
3. **El umbral es una decisión económica.** El modelo produce una probabilidad; a partir de qué valor se alerta depende de los costes y de la capacidad.

## Alcance y límites

- Los datos son públicos, y uno de los datasets (PaySim) es sintético.
- Los costes de revisión y de fraude serán supuestos documentados cuando el dataset no los incluya.
- No se afirmará ningún ahorro real, porque no hay una operativa real que lo respalde.

## Cómo leer este documento

Cada fase del proyecto añade un capítulo y conserva los anteriores. Las decisiones importantes tienen además un registro breve en `docs/adr/`. Al final hay un glosario con los términos técnicos.

# Objetivos

## Objetivos del producto

| Objetivo | Fase | Cómo se comprobará |
|-----------------------------|--------|-----------------------------------|
| Datos comprendidos y validados | 1-2 | Informe de calidad y tests de datos |
| Variables sin información futura | 3 | Tests contra leakage |
| Modelo comparado con rigor | 4-5 | Validación temporal y análisis económico |
| Predicciones explicables | 6 | SHAP, análisis de errores y Model Card |
| Información útil para negocio | 7 | Dashboard y diccionario de KPIs |
| Consultas en lenguaje natural | 8 | Evaluación de respuestas verificables |
| Sistema reproducible | 9 | Instalación por una tercera persona |

## Objetivos no funcionales

- **Reproducibilidad:** mismas versiones, misma semilla y mismos datos deben producir los mismos resultados.
- **Trazabilidad:** toda cifra publicada debe poder seguirse hasta el código y los datos que la generan.
- **Honestidad:** las limitaciones se documentan junto a los resultados.

# Arquitectura

Este capítulo describe la arquitectura objetivo. En la versión actual solo existen el módulo `core`, la línea de comandos y la documentación.

## Vista general

El verde identifica los datos; el naranja, la modelización; y el azul, el consumo.

![Flujo de datos entre los componentes previstos](diagrams/architecture.png)

## Principios

1. **Una sola fuente de verdad.** Todo se puede reconstruir desde el Parquet validado, que a su vez procede de los CSV originales.
2. **Una sola implementación de cada feature.** Entrenamiento y API ejecutan el mismo código. Con dos versiones, el modelo recibiría en producción valores distintos de los que aprendió: es el *training-serving skew*.
3. **Dependencias en un solo sentido.** `core` no conoce a nadie; `api` conoce a `services`, pero no al revés.
4. **Mínimo privilegio.** Cada consumidor accede solo a lo que necesita. El asistente utilizará herramientas predefinidas, nunca SQL libre.

## Dependencias entre módulos

El módulo destacado es el único implementado hasta ahora. Cada flecha significa «puede importar a».

![Dependencias permitidas entre módulos](diagrams/modules.png)

| Módulo | Responsabilidad | Fase |
|-------------|---------------------------------------------------|------|
| `core` | Configuración, logging y excepciones | 0 |
| `data` | Ingesta, esquemas, validación y acceso a datos | 1-2 |
| `features` | Variables calculadas solo con el pasado | 3 |
| `models` | Entrenamiento, evaluación, umbrales y costes | 4-5 |
| `explain` | SHAP, fairness y análisis de errores | 6 |
| `services` | Casos de uso compartidos por API y asistente | 8 |
| `assistant` | Orquestación del LLM y sus herramientas | 8 |
| `api` | Contratos HTTP | 8 |
| `monitoring` | Data drift, prediction drift y rendimiento | 9 |

## Selección de tecnologías

| Necesidad | Elección | Motivo |
|------------------|-------------------|-----------------------------------------|
| Análisis de tablas anchas | DuckDB y Parquet | Lectura por columnas y sin servidor |
| Servicio de datos | PostgreSQL | Concurrencia, permisos e índices |
| Transformaciones SQL | dbt | Linaje, tests y documentación integrados |
| Validación de datos | Pandera | Esquemas en Python, cerca del código |
| Modelos | scikit-learn, LightGBM, XGBoost | Referencia lineal y modelos fuertes en datos tabulares |
| Experimentos | MLflow | Registro de parámetros, métricas y modelos |
| Explicabilidad | SHAP | Explicaciones globales y locales con una misma base |
| Drift | Evidently | Informes y métricas ya implementados |
| Interfaz | FastAPI y Streamlit | Contratos tipados e interfaz en Python |

Tecnologías descartadas por ahora:

- **LIME:** se solapa con SHAP, y sus explicaciones pueden variar entre ejecuciones porque dependen de un muestreo aleatorio.
- **RAG:** las preguntas principales se responden con datos estructurados, para los que son más fiables las herramientas con parámetros.
- **CatBoost:** se incorporará solo si la comparación de la FASE 5 deja una pregunta que ayude a resolver.
- **Kafka, Spark, Airflow y Kubernetes:** resuelven problemas de escala y operación que este proyecto no tiene.

## Riesgos técnicos

Las afirmaciones sobre los datasets son conocimiento previo y se verificarán en la FASE 1.

| Riesgo | Consecuencia | Mitigación prevista |
|------------------------|------------------------|------------------------------|
| IEEE-CIS no identifica al cliente | No hay historial directo | Entidad aproximada, documentada como hipótesis |
| Las etiquetas se conocen con retraso | Leakage si se usan como si fueran inmediatas | Excluir el historial de fraude reciente y probarlo |
| El test de Kaggle no tiene etiquetas | No sirve para evaluar | Partición temporal dentro de train |
| Variables anonimizadas | Explicaciones menos útiles | Separar lo interpretable de lo opaco |
| Sin atributos protegidos | No se puede demostrar equidad | Análisis por segmentos, con sus límites |
| Sin costes reales | Conclusiones económicas condicionadas | Escenarios y análisis de sensibilidad |

# FASE 0: Inicialización y arquitectura

## Qué construimos y por qué

Esta fase crea los cimientos: un paquete instalable, un entorno reproducible, configuración validada, logging, tests y un sistema de documentación. Todavía no hay datos ni modelos.

**Problema que resuelve.** En un entorno bancario, un resultado que no se puede reproducir no se puede auditar. Muchos proyectos de datos funcionan solo en el equipo de su autor por versiones sin fijar, rutas escritas a mano o secretos dentro del código. Corregirlo al principio cuesta poco; hacerlo con diez módulos, mucho.

**Punto de partida.** El repositorio estaba vacío. El equipo tiene Windows 11, 8 núcleos, 31 GB de RAM y Python 3.12.8; faltaban Docker, PostgreSQL y las credenciales de Kaggle.

## Alternativas y decisiones

| Decisión | Alternativas | Motivo |
|-------------------|-------------------|--------------------------------------|
| Monolito modular | Microservicios, notebooks | Fronteras claras sin coste operativo |
| uv | pip, Poetry, Conda | Lock multiplataforma y gestión de Python |
| Python 3.12 | 3.13, 3.14 | Es el mínimo que exigen las bibliotecas elegidas |
| pydantic-settings | `os.environ`, Hydra | Tipos y validación sin otro framework |
| `logging` estándar | Loguru, structlog | Suficiente, y es lo que usan las bibliotecas |
| Pandoc y Typst | LaTeX, navegador | Versiones bloqueadas y sin instalación externa |

Los ADR 0001 a 0004 desarrollan las decisiones de arquitectura, almacenamiento, dependencias y documentación.

## Archivos principales

| Archivo | Función |
|-------------------------------|----------------------------------------------|
| `pyproject.toml` | Paquete, dependencias por grupos y configuración de herramientas |
| `uv.lock` | Versión exacta de cada paquete |
| `configs/base.yaml` | Valores versionados, sin secretos |
| `.env.example` | Variables que el código reconoce |
| `src/bankguard/core/config.py` | Lee, combina y valida la configuración |
| `src/bankguard/core/logging.py` | Formato y nivel de los registros |
| `src/bankguard/core/exceptions.py` | Jerarquía de errores previstos |
| `src/bankguard/cli.py` | Comando `bankguard check` |
| `scripts/build_docs.py` | Genera y verifica este PDF |

## Cómo funciona la configuración

**Qué recibe y qué devuelve.** `load_settings` recibe la carpeta del proyecto, o la localiza, y devuelve un objeto `Settings` validado e inmutable. Combina cuatro fuentes; si un valor aparece en varias, gana la primera:

1. Variables de entorno con prefijo `BANKGUARD_`.
2. Archivo `.env`.
3. `configs/base.yaml`.
4. Valores por defecto del código.

Este orden permite versionar los valores comunes y cambiar solo lo necesario en cada equipo o despliegue. Las opciones del modelo recogen las decisiones importantes:

```python
model_config = SettingsConfigDict(
    env_prefix="BANKGUARD_",
    env_nested_delimiter="__",
    extra="forbid",  # A misspelt key must fail instead of being ignored.
    frozen=True,
    hide_input_in_errors=True,  # Rejected values may be secrets.
)
```

- **`extra="forbid"`** convierte una errata en un error visible. Sin esta opción, `BANKGUARD_LOG_LEVLE` en `.env` se ignoraría y el nivel por defecto se aplicaría sin aviso.
- **`frozen=True`** impide que un módulo cambie la configuración mientras otro la utiliza.
- **`hide_input_in_errors=True`** evita que una contraseña mal escrita acabe en un log.

**Rutas.** Las rutas relativas se anclan a la raíz del proyecto. Así, un notebook ejecutado desde `notebooks/` y un test lanzado desde la raíz leen la misma carpeta.

**Errores.** Todo problema previsible se convierte en `ConfigurationError`, con el nombre del ajuste y sin su valor.

**Limitación.** Una errata en una variable de entorno real no se detecta: el proceso no puede saber si pertenece a otra aplicación.

## Cómo funciona el logging

`configure_logging` se llama una vez, desde el punto de entrada. Los demás módulos solo piden su logger. Hay dos formatos:

- **`console`**, para leer durante el desarrollo.
- **`json`**, con un objeto por línea y hora UTC, para que un recolector pueda filtrar por campos.

```json
{"rows": 3, "timestamp": "2026-12-22T17:30:00+00:00", "level": "INFO",
 "logger": "bankguard.data", "message": "Ingesta terminada"}
```

Los registros van a `stderr` y dejan `stdout` para el resultado de los comandos. Las bibliotecas externas se limitan a `WARNING` para que sus mensajes no oculten los propios.

## Cómo funciona la documentación

El Markdown es la única fuente. El PDF nunca se edita a mano.

![Generación y verificación del PDF](diagrams/documentation.png)

El script trabaja en memoria y verifica el resultado antes de escribir nada. La comprobación compara los capítulos del Markdown con los marcadores del PDF; si falta alguno, termina con error y el PDF anterior queda intacto.

```python
content = render_pdf(source, template)
pages = verify_pdf(content, list_chapters(source.read_text(encoding="utf-8")))
target.write_bytes(content)
```

## Transformaciones de datos y algoritmos

En esta fase no hay transformaciones de datos, algoritmos de Machine Learning ni resultados de modelos. La semilla `random_seed` queda definida para que las fases siguientes la compartan.

## Calidad y tests

| Control | Herramienta | Qué evita |
|------------------|------------------|------------------------------------------|
| Estilo y errores comunes | Ruff | Código inconsistente o inseguro |
| Tipos | mypy estricto | Contratos incorrectos entre funciones |
| Comportamiento | pytest | Regresiones |
| Avisos como errores | pytest | Uso de API en desuso |
| Secretos y archivos grandes | pre-commit, opcional | Publicar claves o datasets |

Además de la lógica, los tests protegen reglas del repositorio: Git ignora los secretos y los datos, `.env.example` solo contiene variables que existen y `core` no importa otros módulos.

## Convenciones y control de versiones

- El código y los commits se escriben en inglés; la documentación, en español.
- Los mensajes siguen Conventional Commits, por ejemplo `feat(fraud): add temporal features`.
- Solo el propietario ejecuta `git add`, `commit` y `push`. Las herramientas de IA proponen cambios y comandos, pero no alteran el historial. Así, una persona revisa todo lo que se publica.

`CONTRIBUTING.md` recoge las normas completas, y `docs/guides/`, las estrategias de testing y de configuración.

## Resultados

| Comprobación | Resultado |
|----------------------------------------|-------------------------------------|
| Tests | 41 superados, 0 fallidos |
| Cobertura del paquete, con ramas | 100 % |
| Ruff y mypy estricto | Sin incidencias |
| Resolución de todo el stack | 283 paquetes, sin conflictos |
| `bankguard check` en una instalación limpia | Correcto |

La cobertura indica que cada línea se ha ejecutado en algún test, no que el código esté libre de errores. El número de paquetes incluye los de todas las plataformas; en local se instalan muchos menos.

## Problemas encontrados y soluciones

| Problema | Solución |
|-------------------------------------|---------------------------------------|
| Windows limita las rutas a 260 caracteres y la del proyecto ya ocupa 126 | Entorno virtual fuera del repositorio, mediante `UV_PROJECT_ENVIRONMENT` |
| Evidently exige una versión de Plotly anterior a la 6 | Se fija Plotly 5 y se revisará en la FASE 9 |
| pydantic-settings ignora sin avisar un YAML inexistente | `load_settings` comprueba antes que el archivo existe |
| Una clave ajena en `.env` detiene el arranque | Se adopta como norma: solo variables `BANKGUARD_` |
| Un test usaba una función de pypdf en desuso | Lo detectó la política de avisos como errores; se corrigió |
| Los primeros diagramas eran ilegibles en A4 | Se rediseñaron y comparten un tema |
| El PDF cambiaba en cada generación por incluir la hora | Se eliminó esa fecha interna; un test comprueba que el archivo es idéntico |

## Limitaciones

- Los grupos `data`, `ml`, `xai`, `api`, `app`, `monitoring`, `notebooks` y `warehouse` están resueltos, pero no instalados ni probados.
- Solo se ha comprobado en Windows 11. Linux se validará al incorporar CI en la FASE 9.
- El proveedor del LLM se elegirá en la FASE 8.
- El repositorio no tiene licencia; mientras no se añada una, no se concede permiso de reutilización.

## Conexión con las siguientes fases

La FASE 1 utilizará `data_dir` para localizar los datasets, `random_seed` para los muestreos y el logging para registrar la adquisición. Antes de empezar hacen falta credenciales de Kaggle y haber aceptado las reglas de la competición IEEE-CIS. La FASE 2 necesitará Docker.

## Preguntas de entrevista

**¿Por qué dos bases de datos?** Porque hay dos patrones de acceso. El análisis lee pocas columnas de tablas muy anchas, y ahí un motor columnar como DuckDB es adecuado. BI y la API necesitan concurrencia y permisos, que ofrece PostgreSQL. El coste es mantener dos dialectos, y se controla con una única fuente de verdad y tests de conciliación.

**¿Por qué no microservicios?** Porque no hay equipos ni cargas que separar. Un monolito con fronteras claras permite extraer un servicio más adelante si aparece esa necesidad.

**¿Para qué un lock, si ya hay versiones en `pyproject.toml`?** Porque `pyproject.toml` indica qué versiones se aceptan y el lock, cuáles se probaron. Sin él, dos instalaciones en fechas distintas pueden dar resultados distintos.

**¿Qué aporta validar la configuración al arrancar?** Traslada el fallo al momento más barato: el inicio, en lugar de la tercera hora de un entrenamiento.

# Conclusiones

La FASE 0 deja un proyecto que se instala con un comando, valida su configuración, comprueba su calidad y genera su documentación. Todavía no demuestra nada sobre la detección de fraude.

La principal incertidumbre está en los datos: si permiten aproximar el comportamiento de un cliente y qué parte de sus variables se puede interpretar. Resolverla es el propósito de la FASE 1.

# Glosario técnico

| Término | Definición |
|----------------------|--------------------------------------------------------------|
| ADR | *Architecture Decision Record*: registro breve de una decisión, su contexto y sus consecuencias |
| Calibración | Grado en que una probabilidad predicha coincide con la frecuencia real |
| Data drift | Cambio en la distribución de las variables de entrada |
| Data leakage | Uso en el entrenamiento de información que no existiría al predecir |
| dbt | Herramienta que organiza transformaciones SQL con dependencias y tests |
| Falso negativo | Fraude que el sistema no detecta |
| Falso positivo | Operación legítima señalada como sospechosa |
| Lock file | Archivo con la versión exacta de cada dependencia |
| Mart | Tabla final, preparada para un uso de negocio |
| Monolito modular | Una sola aplicación dividida en módulos con fronteras claras |
| Parquet | Formato de archivo columnar, comprimido y con tipos |
| Point-in-time | Cálculo que usa solo lo conocido en el instante de la operación |
| PR-AUC | Área bajo la curva precision-recall; adecuada con clases muy desbalanceadas |
| Precision@K | Proporción de fraudes entre las K operaciones de mayor riesgo |
| Prediction drift | Cambio en la distribución de las predicciones |
| Recall@K | Proporción del fraude total contenida en las K operaciones de mayor riesgo |
| SHAP | Método que reparte una predicción entre las variables que la producen |
| Training-serving skew | Diferencia entre las variables usadas al entrenar y al predecir |

# Referencias

- IEEE-CIS Fraud Detection: <https://www.kaggle.com/competitions/ieee-fraud-detection/data>
- Credit Card Fraud Detection: <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud>
- PaySim: <https://www.kaggle.com/datasets/ealaxi/paysim1>
- Documentación de uv: <https://docs.astral.sh/uv/>
- Documentación de pydantic-settings: <https://docs.pydantic.dev/latest/concepts/pydantic_settings/>
- Documentación de Typst: <https://typst.app/docs/>
- Conventional Commits: <https://www.conventionalcommits.org/>
