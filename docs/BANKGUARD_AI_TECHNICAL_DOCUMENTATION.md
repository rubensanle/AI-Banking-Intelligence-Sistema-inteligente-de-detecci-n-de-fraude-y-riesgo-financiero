---
title: "BANKGUARD AI"
subtitle: "Plataforma end-to-end de detección de fraude y análisis bancario"
author: "rubensanle"
version: "0.5.0"
status: "FASE 4: modelos de referencia"
date: "25 de diciembre de 2026"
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

Este capítulo describe la arquitectura objetivo. En la versión actual existen los módulos `core`, `data`, `eda`, `features`, `models` y `warehouse`, la línea de comandos y la documentación.

## Vista general

El verde identifica los datos; el naranja, la modelización; y el azul, el consumo.

![Flujo de datos entre los componentes previstos](diagrams/architecture.png)

## Principios

1. **Una sola fuente de verdad.** Todo se puede reconstruir desde el Parquet validado, que a su vez procede de los CSV originales.
2. **Una sola implementación de cada feature.** Entrenamiento y API ejecutan el mismo código. Con dos versiones, el modelo recibiría en producción valores distintos de los que aprendió: es el *training-serving skew*.
3. **Dependencias en un solo sentido.** `core` no conoce a nadie; `api` conoce a `services`, pero no al revés.
4. **Mínimo privilegio.** Cada consumidor accede solo a lo que necesita. El asistente utilizará herramientas predefinidas, nunca SQL libre.

## Dependencias entre módulos

Los módulos destacados son los implementados hasta ahora. Cada flecha significa «puede importar a».

![Dependencias permitidas entre módulos](diagrams/modules.png)

| Módulo | Responsabilidad | Fase |
|-------------|---------------------------------------------------|------|
| `core` | Configuración, logging y excepciones | 0 |
| `data` | Ingesta, esquemas, validación y acceso a datos | 1 |
| `eda` | Mediciones, figuras e informes del análisis exploratorio | 1 |
| `warehouse` | Carga en PostgreSQL, dbt y consultas | 2 |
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

La última columna indica qué ha confirmado la FASE 1.

| Riesgo | Consecuencia | Mitigación prevista | FASE 1 |
|--------------------|--------------------|-------------------------|------------|
| IEEE-CIS no identifica al cliente | No hay historial directo | Entidad aproximada, documentada como hipótesis | Confirmado |
| Las etiquetas se conocen con retraso | Leakage si se usan como si fueran inmediatas | Excluir el historial de fraude reciente y probarlo | Efecto medido; causa abierta |
| El test de Kaggle no tiene etiquetas | No sirve para evaluar | Partición temporal dentro de train | Confirmado |
| Variables anonimizadas | Explicaciones menos útiles | Separar lo interpretable de lo opaco | Confirmado |
| Sin atributos protegidos | No se puede demostrar equidad | Análisis por segmentos, con sus límites | Confirmado |
| Sin costes reales | Conclusiones económicas condicionadas | Escenarios y análisis de sensibilidad | Confirmado |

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

# FASE 1: Adquisición y análisis exploratorio

## Qué construimos y por qué

Esta fase responde a una pregunta previa a cualquier modelo: **¿son estos datos adecuados para detectar fraude, y qué precauciones exigen?** Se entregan una ingesta validada, un informe de calidad, un diccionario de datos, un notebook y nueve figuras.

**Problema que resuelve.** La mayoría de los errores graves en modelos de fraude no están en el algoritmo, sino en los datos: archivos incompletos, etiquetas mal entendidas o variables que en producción no existirían. Detectarlos ahora evita métricas excelentes que luego no se cumplen.

## Alternativas y decisiones

| Decisión | Alternativas | Motivo |
|------------------------|------------------------|------------------------------------------|
| DuckDB para leer los CSV | pandas, Polars | Convierte archivos mayores de 600 MB sin cargarlos enteros en memoria |
| Tipos declarados | Inferirlos | Un dato malformado da error en vez de cambiar el tipo de la columna |
| Pandera para el significado | Solo SQL, Great Expectations | Reglas legibles y probadas junto al código |
| Mediciones en el paquete | Todo en el notebook | Se pueden probar y reutilizar |
| Análisis propio | Informes automáticos | Con más de 400 columnas generan mucho volumen y ninguna conclusión |

## Archivos principales

| Archivo | Función |
|-----------------------------------|---------------------------------------------|
| `src/bankguard/data/catalog.py` | Declara tablas, columnas, tipos y filas esperadas |
| `src/bankguard/data/contracts.py` | Reglas de significado: claves, rangos y categorías |
| `src/bankguard/data/ingest.py` | Convierte los CSV en Parquet validado |
| `src/bankguard/data/store.py` | Abre los datos validados para consultarlos |
| `src/bankguard/eda/profiling.py` | Mediciones; devuelve datos, nunca texto |
| `src/bankguard/eda/figures.py` | Figuras |
| `src/bankguard/eda/report.py` | Genera informes, diccionario y cifras |
| `notebooks/01_ieee_cis_eda.ipynb` | Razonamiento y conclusiones |

## Cómo funciona la ingesta

`bankguard ingest` recibe los cuatro CSV y produce cuatro archivos Parquet y un manifiesto. Trabaja en este orden:

1. Comprueba que están todos los archivos y calcula su huella SHA-256.
2. Si las huellas y el catálogo no han cambiado, termina sin repetir el trabajo.
3. Compara la cabecera con el catálogo: nombres y orden.
4. Convierte con tipos estrictos en una carpeta temporal.
5. Valida el contrato de cada tabla y las relaciones entre ellas.
6. Solo entonces sustituye los datos anteriores y escribe el manifiesto.

El manifiesto se escribe al final a propósito: si el proceso se interrumpe, su ausencia obliga a repetirlo. Un fallo nunca deja datos a medias ni estropea los anteriores.

**Transformaciones.** Son deliberadamente mínimas: tipos y nombres. No se eliminan filas, no se rellenan ausentes y no se recortan valores extremos, porque esas decisiones dependen del modelo y corresponden a la FASE 3. La única corrección es que `test_identity` nombra sus columnas `id-01` y el resto, `id_01`.

**Errores.** `DataError` indica qué archivo falla, qué regla se incumple y en cuántas filas.

El resultado ocupa 105 MB, frente a los 1.349 MB de los CSV.

## Qué contienen los datos

| | Train | Test |
|----------------------------|------------------|------------------|
| Operaciones | 590.540 | 506.691 |
| Con datos de identidad | 144.233 | 141.907 |
| Días cubiertos | 182 | 183 |
| Etiqueta de fraude | Sí | No |

Entre ambos periodos hay 30 días. El test no tiene etiqueta, así que toda evaluación propia saldrá de train.

Las tablas se relacionan por `TransactionID`: cada operación tiene como máximo una fila de identidad y ninguna identidad queda huérfana. La cobertura es parcial, del 24,4 %.

El significado oficial de muchas columnas no se ha podido contrastar, porque la página de Kaggle requiere sesión. Por eso el diccionario distingue entre lo comprobado en los datos y lo atribuido por la descripción pública habitual.

## Calidad

| Hallazgo | Medida | Tratamiento |
|--------------------------------|------------------|----------------------------|
| Columnas de operaciones con más de la mitad ausente | 174 de 394 | Tratar la ausencia como información |
| Variables V que faltan en bloque | 15 bloques exactos | Estudiarlas por bloques |
| Filas idénticas salvo la clave | 3 | Conservar |
| Grupos repetidos salvo fecha y etiqueta | 1.215 | No repartirlos al azar entre particiones |
| Grupos con etiqueta contradictoria | 17 | Aceptar como ruido |
| Filas con diferencias de días negativas | 27 | Revisar en la FASE 3 |

Que las variables V falten en bloques exactos sugiere que cada bloque procede de un mismo cálculo. También hay cambios entre periodos: `D13` pierde 13,9 puntos de ausencia en test y `D4`, 13,4. Un modelo que se apoye en esa ausencia puede degradarse.

![Valores ausentes en train y test, en las columnas de negocio con más de un 5 %](figures/eda/missing_train_test.png)

## Desbalanceo e importes

Hay 20.663 fraudes, el 3,5 % de las operaciones: unas 28 legítimas por cada fraude. En dinero suponen el 3,9 %.

![Tasa de fraude por decil de importe y parte del importe defraudado. Línea gris: tasa media](figures/eda/amount_deciles.png)

**Dos problemas distintos.** El 10 % de operaciones de menor importe tiene la tasa más alta, un 5,6 %, pero solo aporta el 1,8 % del dinero defraudado. El 10 % de mayor importe concentra el 54,4 %. Un modelo que maximice el número de fraudes detectados y otro que minimice las pérdidas no elegirán las mismas alertas.

Los importes bajos con mucha tasa son compatibles con pruebas de tarjetas robadas, pero es una hipótesis que los datos no confirman.

## Segmentos

![Tasa de fraude por segmento, con intervalo del 95 %. Línea gris: tasa media](figures/eda/fraud_by_segment.png)

El producto C tiene una tasa del 11,7 %, frente al 2,0 % del producto W. El crédito alcanza el 6,7 % y el débito, el 2,4 %.

**Son asociaciones, no causas, y se solapan.** El producto W no tiene nunca datos de identidad, de modo que «sin identidad» y «producto W» miden en buena parte lo mismo.

Los intervalos son de Wilson, adecuados para proporciones pequeñas. Suponen operaciones independientes; como un mismo cliente repite, la incertidumbre real es mayor que la dibujada.

## Tiempo

`TransactionDT` cuenta segundos desde una fecha que no se publica. Aun así, `D9` multiplicado por 24 coincide con la hora calculada en las 74.926 filas que tienen ese dato. Es decir, la hora calculada es la misma que usó el proveedor en sus propias variables, así que se puede utilizar. La zona horaria sigue siendo desconocida.

![Operaciones y tasa de fraude por hora](figures/eda/fraud_by_hour.png)

La tasa va del 2,3 % a las 13 h al 10,6 % a las 7 h, cuando apenas hay volumen. Por semanas oscila entre el 1,9 % y el 5,1 %, lo que descarta validar con particiones aleatorias.

## El hallazgo crítico: fraude después del fraude

No hay identificador de cliente. Como aproximación se combinan la tarjeta (`card1`), la dirección (`addr1`) y el día de inicio que se deduce de `D1`:

```sql
card1 || '|' || coalesce(addr1, '?') || '|' || (TransactionDT // 86400 - D1)
```

Si `D1` cuenta los días desde la primera operación, la resta es constante para cada cliente. Resultan 217.020 entidades, de las que 8.084 tienen algún fraude.

![Tasa de fraude según el tiempo desde el último fraude etiquetado de la misma entidad](figures/eda/fraud_after_fraud.png)

Sin fraude previo, la tasa es del 1,4 %. Si hubo uno entre uno y siete días antes, sube al 67,1 %. Agrupando solo por `card1`, la tasa de ese mismo intervalo es del 3,5 %, lo que indica que la entidad aísla mucho mejor a cada cliente.

Hay dos explicaciones, que estos datos no permiten separar:

1. **Conducta:** el defraudador repite hasta que se bloquea la tarjeta.
2. **Etiquetado:** al confirmarse un fraude, se marcaron también operaciones posteriores de la misma cuenta.

La consecuencia es la misma: **una variable como «tuvo un fraude antes» sería *leakage***. En producción la etiqueta llega tarde, a menudo semanas después, cuando el cliente reclama. El ADR 0005 propone las reglas que se decidirán al empezar la FASE 3.

## Señal y redundancia

![Las 20 variables numéricas que mejor ordenan el fraude por sí solas](figures/eda/strongest_columns.png)

El AUC de una variable es la probabilidad de que un fraude tenga un valor mayor que una operación legítima. Un 0,5 no aporta nada y tanto 0,75 como 0,25 son informativos: solo cambia el sentido. `D5` llega a 0,25 y `V258` a 0,75, aunque esta última solo existe en el 22 % de las filas.

**No es una estimación del rendimiento de un modelo.** Se mide sobre los mismos datos, variable a variable y solo donde hay dato.

Hay mucha redundancia: 111 de las 339 variables V tienen una correlación mayor de 0,95 con otra anterior.

![Correlación absoluta entre las variables V. En gris, pares sin datos suficientes](figures/eda/vesta_correlation.png)

## Qué variables se pueden utilizar

| Grupo | Uso previsto | Precaución |
|------------------------|------------------------|--------------------------------|
| Importe, producto, tarjeta, email | Sí | Categorías nuevas en el futuro |
| Hora y día relativo | Sí | Zona horaria desconocida |
| Recuentos C y diferencias D | Sí | Significado atribuido; D cambia con el tiempo |
| Variables V | Tras reducir redundancia | Difíciles de explicar |
| Identidad y dispositivo | Sí | Solo en el 24,4 % de las operaciones |
| `TransactionID` y `TransactionDT` en bruto | No | Memorizarían el periodo |
| Etiquetas pasadas | No sin simular retraso | *Leakage* |

## Conclusiones para el negocio

1. **Los datos sirven para el objetivo:** hay volumen, fraude suficiente y señal.
2. **Conviene priorizar por pérdida esperada,** no solo por probabilidad: una de cada diez operaciones reúne más de la mitad del dinero defraudado.
3. **El riesgo se concentra** en el producto C, el crédito y las horas de poco volumen. Son buenos candidatos para una revisión reforzada, no para un bloqueo automático.
4. **Actuar pronto tras el primer fraude importa:** el 78,1 % de los fraudes pertenece a entidades con más de uno. Si se debe a la conducta, bloquear la tarjeta evitaría parte; si se debe al etiquetado, no. Este dataset no permite cuantificar ese ahorro.

## Calidad y tests

| Qué se prueba | Cómo |
|----------------------------------|---------------------------------------------|
| Ingesta | Datos artificiales con todas las columnas y nueve tipos de error |
| Conservación de los datos anteriores | Se comparan byte a byte tras cada fallo |
| Mediciones | Casos resueltos a mano y comparación con la definición |
| Solo se mira al pasado | Secuencia de operaciones con resultado conocido |
| Informe | Dos ejecuciones producen archivos idénticos |
| Cifras publicadas | Este documento debe citar las del último informe; volumen, importes y fraude posterior se recalculan con los datos reales |

Resultado: 71 tests superados, 0 fallidos, con una cobertura del 99 %. Ruff y mypy estricto no muestran incidencias.

## Problemas encontrados y soluciones

| Problema | Solución |
|-------------------------------------|---------------------------------------|
| El disco solo tenía 2,5 GB libres | Enlaces duros en lugar de copiar los CSV, y Parquet comprimido |
| Inferir los tipos no terminaba en 200 s | Tipos declarados: la ingesta completa tarda unos 50 s |
| Contar valores distintos agotaba la memoria | Cálculo por grupos de columnas |
| El análisis tardaba más de tres minutos | Se reescribieron dos mediciones: ahora, alrededor de uno |
| Dos ejecuciones podían diferir en el último decimal o en el orden de los empates | Sumas en decimal exacto y desempate fijo |
| `test_identity` usa otros nombres de columna | Normalización en la ingesta |

## Limitaciones

- La entidad es una hipótesis: puede unir a personas distintas o separar a una misma.
- No se ha verificado cómo se asignaron las etiquetas ni el significado oficial de muchas variables.
- El AUC por variable no detecta interacciones ni relaciones que suban y bajen.
- El dataset de ULB, previsto como referencia independiente, no se ha descargado todavía. PaySim, opcional, tampoco.

## Conexión con las siguientes fases

La FASE 2 cargará en PostgreSQL las columnas de negocio desde el Parquet validado y comprobará que recuentos e importes coinciden. La FASE 3 partirá de las reglas del ADR 0005, y la FASE 4, de la validación temporal.

## Preguntas de entrevista

**¿Por qué no usas *accuracy*?** Porque un modelo que nunca alertara acertaría el 96,5 % de las veces sin detectar ningún fraude.

**¿Cómo sabes que no hay leakage?** En esta fase todavía no hay modelo. Lo que he hecho es localizar la fuente más peligrosa, el historial de fraude del cliente, y medir cuánto parecería saber. La prueba formal será alterar el futuro y comprobar que las variables no cambian.

**¿Por qué no has eliminado los valores extremos?** Porque en fraude un importe extremo puede ser justo lo que se busca. Los modelos de árboles los toleran y para los lineales basta una transformación logarítmica.

**¿Se puede confiar en tu identificador de cliente?** Solo como aproximación. Lo respalda que separa mucho mejor el riesgo que la tarjeta sola, pero no hay forma de verificarlo con estos datos.

# FASE 2: Ingeniería de datos y SQL

## Qué construimos y por qué

Esta fase lleva los datos validados a un **almacén analítico**: una base PostgreSQL con tablas limpias, comprobadas y documentadas, que usarán Power BI, la API y el asistente.

**Problema que resuelve.** Si cada informe calcula la tasa de fraude por su cuenta, tarde o temprano dos informes dan cifras distintas. Aquí cada métrica se define una sola vez, y un test comprueba que cuadra con el origen.

## Alternativas y decisiones

| Decisión | Alternativas | Motivo |
|------------------------|------------------------|------------------------------------------|
| PostgreSQL en Docker | Instalarlo en Windows | Misma versión en cualquier equipo |
| dbt | Scripts SQL ordenados a mano | Resuelve el orden, los tests y la documentación |
| Modelo en estrella | Una tabla ancha | Es la forma con la que mejor trabaja Power BI |
| `COPY` desde un CSV temporal | Insertar fila a fila | Es la vía masiva de PostgreSQL |
| Solo columnas de negocio | Cargar las 434 | Las V son anónimas y se leen mejor desde Parquet |
| Reglas fijas de alerta | Esperar al modelo | Dan una referencia que superar |

## Archivos principales

| Archivo | Función |
|--------------------------------------|------------------------------------------|
| `docker-compose.yml` | Servicio, límites de memoria y puerto local |
| `docker/postgres/init/01_roles.sh` | Crea los roles y las bases de datos |
| `sql/schema/01_raw.sql` | Tablas de entrada y sus restricciones |
| `src/bankguard/warehouse/load.py` | Carga y concilia los datos |
| `src/bankguard/warehouse/transform.py` | Ejecuta dbt con la configuración del proyecto |
| `src/bankguard/warehouse/report.py` | Ejecuta las consultas y genera los informes |
| `warehouse/models/` | Modelos SQL de cada capa |
| `sql/analytics/` | Nueve consultas documentadas |
| `scripts/benchmark_queries.py` | Mide el efecto de cada índice |

## El modelo de datos

![Capas del almacén analítico. En azul, lo que ven los consumidores](diagrams/warehouse.png)

| Capa | Contenido | Por qué existe |
|----------------|-------------------------------|-----------------------------------|
| `raw` | Lo recibido, sin cambios | Permite auditar y repetir |
| `staging` | Nombres y categorías limpias | La limpieza está en un solo lugar |
| `intermediate` | Tiempo, entidad y reglas | Separa la lógica de la presentación |
| `marts` | Hechos, dimensiones y agregados | Lo único que ven los consumidores |

`fct_transactions` tiene una fila por operación: 1.097.231, sumando train y test. Las dimensiones describen el día, la tarjeta, el dispositivo y el dominio de email.

**El tiempo es relativo.** El dataset no publica su fecha de inicio. `dim_day` numera los días y señala el hueco entre train y test, pero no inventa un calendario.

## Cómo funciona la carga

`bankguard load` hace todo en **una sola transacción**:

1. Aplica el esquema y comprueba si esos mismos datos ya están cargados.
2. Vacía las tablas y copia las dos desde Parquet.
3. Calcula los mismos totales en DuckDB y en PostgreSQL: filas, fraudes, importes, fechas y valores presentes por columna.
4. Si algo no coincide, deshace la transacción y los datos anteriores siguen en su sitio.
5. Si coincide, registra la carga en `raw.loads`.

La primera carga tardó 22 segundos; repetirla sin cambios, 4.

## Transformaciones

| Limpieza | Motivo |
|--------------------------------|--------------------------------------------|
| `gmail` pasa a `gmail.com` | Es el mismo proveedor con dos nombres |
| `debit or credit` pasa a desconocido | No informa de cuál de los dos es |
| Los ausentes son una categoría | Su tasa de fraude es distinta |
| Sistema y navegador, por familias | Cada versión por separado tiene poco volumen |

No se elimina ninguna fila: un test compara la primera capa con la última.

**Un cero que mentía.** En una primera versión, el periodo de test aparecía con 0 fraudes. En realidad no se sabe, porque no tiene etiqueta. En un gráfico habría parecido que el fraude desaparecía. Ahora el valor es nulo y un test lo protege.

## Reglas de alerta

Todavía no hay modelo, así que una operación es **sospechosa** si cumple alguna de estas reglas:

| Regla | Condición |
|------------------------|--------------------------------------------------------|
| Importe alto | 500 o más |
| Velocidad | Al menos dos operaciones de la misma entidad en la hora anterior |
| Cliente nuevo | Primer día de la entidad e importe de 200 o más |
| Sin dirección | Falta el código de dirección |

Los umbrales son supuestos de negocio y no se han optimizado. Aun así, tanto las reglas como los umbrales se eligieron después de ver el análisis de la FASE 1, de modo que su rendimiento es descriptivo.

**Algoritmo.** La velocidad usa una función de ventana que solo mira hacia atrás:

```sql
count(*) over (
    partition by entity_key
    order by event_second
    range between 3600 preceding and 1 preceding
)
```

`1 preceding` excluye las operaciones del mismo segundo, porque no se sabe cuál fue antes.

## Resultados

| Regla | Alertas | Precisión | Fraudes detectados | Importe detectado |
|----------------|-----------|-----------|--------------|--------------|
| Sin dirección | 65.706 | 11,78 % | 37,46 % | 12,34 % |
| Velocidad | 32.874 | 7,51 % | 11,94 % | 8,41 % |
| Cliente nuevo | 53.413 | 5,01 % | 12,95 % | 35,00 % |
| Importe alto | 24.324 | 4,72 % | 5,56 % | 32,71 % |
| Alguna regla | 143.293 | 8,19 % | 56,80 % | 67,27 % |

1. **Las reglas detectan más de la mitad del fraude, a un coste alto.** Marcan el 24,26 % de las operaciones y se revisan unas 12 alertas por cada fraude.
2. **Cumplir más reglas no significa más riesgo.** La tasa es del 2,00 % sin ninguna regla, del 8,53 % con una regla, del 7,04 % con dos y del 5,69 % con tres. Cumplir alguna informa, pero sumarlas no sirve para ordenar las alertas. Un modelo debería hacerlo mejor; se comprobará en la FASE 4.
3. **«Sin dirección» es casi un sinónimo del producto C:** el 95,0 % de sus operaciones no la tiene, frente al 0,1 % del producto W. La regla no aporta apenas información propia.
4. **El producto W tiene la tasa más baja y la mayor pérdida:** 2,04 % de fraude, pero 2.054.325 de los 3.083.845 defraudados.

## Rendimiento

Cada índice candidato se midió con y sin él sobre los datos reales. Medianas de 15 ejecuciones en este equipo:

| Consulta | Sin índice | Con índice | Decisión |
|-----------------------------|-------------|-------------|----------------|
| Últimas operaciones de un cliente | 64 ms | 0,1 ms | Se crea |
| Mayores importes de un día | 49 ms | 0,1 ms | Se crea |
| Mayores fraudes | 72 ms | 0,2 ms | Se crea, parcial |
| Importe medio de un producto | 130 ms | 127 ms | Se descarta |

**Por qué el último no sirve.** El producto W reúne la mayoría de las filas. Para leer casi toda la tabla, recorrerla entera es más rápido que ir y volver del índice, y PostgreSQL ni siquiera lo usa.

El índice de fraudes es **parcial**: solo incluye las operaciones fraudulentas y ocupa 0,5 MB, frente a los 40 MB del índice por cliente.

Para los paneles, lo que más ayuda son los agregados: el volumen semanal tarda 177 ms desde los hechos y 0,2 ms desde `agg_daily`.

## Seguridad

- **Mínimo privilegio.** `bankguard_reader` solo puede leer `marts`. Un test comprueba que no puede escribir ni ver otras capas, incluso si desactiva su modo de solo lectura.
- **Contraseñas aleatorias.** `bankguard init-env` las genera en `.env`, que Git ignora. dbt las recibe por el entorno y las oculta en sus registros.
- **Acceso local.** El puerto solo escucha en `127.0.0.1`.
- **Imagen fijada** por su huella, no solo por su versión.

## Calidad y tests

| Qué se prueba | Cómo |
|----------------------------------|---------------------------------------------|
| Datos y relaciones | 29 tests de datos en dbt |
| Lógica SQL | 4 tests unitarios en dbt, con filas inventadas |
| Carga | Repetición, recarga forzada y fallo a mitad |
| Permisos | Seis operaciones prohibidas al rol de lectura |
| Dos motores | PostgreSQL y DuckDB dan las mismas cifras con código independiente |
| Los propios tests | Se introdujeron tres errores a propósito para ver si se detectaban |

Uno de esos errores, perder las filas sin dirección, no se detectó al principio: los datos artificiales no tenían ninguna. Se corrigieron y ahora se detecta.

Resultado: 98 tests de Python superados, 0 fallidos, con una cobertura del 99 %, además de los 33 de dbt.

## Problemas encontrados y soluciones

| Problema | Solución |
|-------------------------------------|---------------------------------------|
| La máquina virtual de Docker tiene 1,9 GB | Memoria de PostgreSQL ajustada y contenedor limitado a 1,2 GB |
| El periodo sin etiquetas mostraba 0 fraudes | Valor nulo y un test que lo exige |
| dbt no calcula estadísticas de las tablas nuevas | `ANALYZE` tras crear cada una |
| El orden del texto depende del sistema operativo | Orden por código de carácter, igual en todos |

## Limitaciones

- Las reglas se evalúan con los mismos datos que se exploraron. No son una estimación de su rendimiento futuro.
- La entidad sigue siendo una hipótesis. La mayor reúne 1.602 operaciones, lo que sugiere que a veces une a varios clientes.
- Los tiempos se midieron en un solo equipo, sin usuarios simultáneos.
- Las tablas se reconstruyen enteras. Con mucho más volumen harían falta cargas incrementales.
- Es una base local: no hay copias de seguridad ni alta disponibilidad, porque todo se regenera desde Parquet.

## Conexión con las siguientes fases

La FASE 3 calculará las variables en DuckDB desde el mismo Parquet. La FASE 4 comparará sus modelos con estas reglas. La FASE 7 conectará Power BI a `marts`, y la FASE 8 dará al asistente el rol de lectura.

## Preguntas de entrevista

**¿Por qué dbt y no scripts SQL?** Porque deduce el orden de ejecución, prueba cada tabla y publica su documentación. Con scripts habría que programarlo y mantenerlo.

**¿Cómo sabes que no has perdido datos?** Comparo recuentos, importes y valores presentes entre los dos motores antes de confirmar la carga, y otro test compara la primera capa con la última.

**¿Por qué no indexas todas las columnas?** Porque cada índice ocupa espacio y ralentiza la escritura. Medí cuatro y descarté el que no mejoraba nada.

**¿Una estrella con solo un millón de filas?** No es por tamaño, sino por claridad: los filtros se definen una vez y Power BI los propaga a los hechos.

**¿Sirven las reglas en producción?** Como punto de partida. Son fáciles de explicar, pero generan muchas falsas alarmas y una de ellas solo identifica un producto.

# FASE 3: Ingeniería de variables

## Qué construimos y por qué

Un modelo no ve operaciones: ve columnas. Esta fase convierte cada operación en un conjunto de **variables** que describen su importe, su momento y, sobre todo, cómo se compara con lo que ese cliente, esa tarjeta y ese dispositivo hicieron antes.

**Problema que resuelve.** Un importe de 200 no es sospechoso por sí mismo. Puede serlo si es la quinta operación en una hora. Ese contexto no viene en la operación y hay que calcularlo, sin usar nunca información que en ese momento todavía no existía.

## Alternativas y decisiones

| Decisión | Alternativas | Motivo |
|------------------------|------------------------|------------------------------------------|
| SQL con DuckDB | pandas | Ventanas temporales exactas y rápidas sobre un millón de filas |
| Ventanas de 30 días | Historial completo | Significan lo mismo al principio y al final |
| Cliente aproximado | Solo la tarjeta | Coincide mucho mejor con los propios datos |
| Sin fraude pasado | Etiqueta con retraso simulado | El retraso real no se conoce |
| Selección con reglas | Conservar todas | Misma PR-AUC con un 40 % menos de variables |
| scikit-learn | Transformaciones propias | Ajustar con train y aplicar igual a lo demás es su propósito |

Los ADR 0005 y 0007 desarrollan estas decisiones.

## Archivos principales

| Archivo | Función |
|--------------------------------------|------------------------------------------|
| `src/bankguard/features/features.sql` | Cálculo de las variables históricas |
| `src/bankguard/features/catalog.py` | Define cada variable y justifica lo que se deja fuera |
| `src/bankguard/features/build.py` | Une todo, asigna particiones y verifica el resultado |
| `src/bankguard/features/evaluate.py` | Mide relevancia, estabilidad y redundancia |
| `src/bankguard/features/preprocess.py` | Prepara la entrada de árboles y modelos lineales |
| `src/bankguard/eda/feature_report.py` | Genera informe, diccionario y figuras |
| `configs/selected_features.json` | Variables que usarán los modelos |

`bankguard features` calcula las variables y `bankguard feature-report` las mide y selecciona.

## Quién es el cliente

El dataset no lo dice. La aproximación combina tarjeta, dirección y primer día de actividad, y se comprobó **sin mirar la etiqueta**. La columna `D3` se comporta como los días desde la operación anterior, así que una buena aproximación debe coincidir con ella:

| Aproximación | Coincide con `D3` |
|------------------------------------------|-------------------|
| Solo la tarjeta | 29,5 % |
| Los seis atributos de la tarjeta y la dirección | 35,8 % |
| Tarjeta, dirección y primer día | 74,0 % |
| Lo anterior y el email | 74,0 % |

El cliente solo sirve para agrupar. Nunca es una variable: un modelo aprendería de memoria quién defraudó.

## Cómo se evita mirar al futuro

Todas las ventanas tienen esta forma:

```sql
count(*) over (
    partition by client
    order by s
    range between 86400 preceding and 1 preceding
)
```

- **`1 preceding`** termina un segundo antes. La operación no se ve a sí misma ni a las del mismo segundo, cuyo orden se desconoce.
- **La etiqueta no se lee.** Los tests calculan las variables con datos que ni siquiera tienen esa columna.
- **Las frecuencias también miran atrás.** La parte de operaciones de una tarjeta se calcula sobre los 30 días previos, no sobre todo el dataset, que es un error frecuente.
- **No se codifican categorías con su tasa de fraude,** porque introduce la etiqueta en las variables.

## Las variables

Hay 464 candidatas de tres orígenes:

| Origen | Candidatas | Usadas | Ejemplos |
|------------|------------|--------|----------------------------------------------|
| Básicas | 17 | 16 | Importe, producto, tipo de tarjeta, email, dispositivo |
| Propias | 36 | 28 | Recuentos en 1 h, 24 h, 7 y 30 días; importe frente a la media del cliente; dispositivo nuevo |
| Proveedor | 411 | 236 | Columnas C, D, M, V e identidad anónima |

El detalle está en `docs/feature_dictionary.md`.

**Valores ausentes.** La ausencia es información, así que no se oculta. Los árboles la reciben tal cual. Para los modelos lineales se rellena con la mediana y se añade una columna que indica que faltaba.

**Valores anómalos.** Las 27 filas con diferencias de días negativas, señaladas en la FASE 1, pasan a ausente: no puede haber días negativos desde un suceso.

**Categorías.** Las que tienen menos de 200 operaciones y las nunca vistas comparten grupo. Así, un dominio de email nuevo no provoca un error en producción.

## Particiones

| Partición | Días | Operaciones | Fraudes |
|----------------|-----------|-------------|-----------|
| Entrenamiento | 1-125 | 431.125 | 15.150 |
| Validación | 133-153 | 57.468 | 1.952 |
| Prueba | 161-182 | 61.585 | 2.277 |

Entre ellas queda una semana sin usar. Las operaciones vecinas se parecen y, en la realidad, el fraude no se confirma el mismo día.

## Cómo se decide qué variables se quedan

Todo se mide **dentro del entrenamiento**: se aprende en las semanas 5 a 11 y se juzga en las 13 a 17.

1. **AUC posterior.** Se divide la variable en grupos, se aprende la tasa de fraude de cada uno en el primer periodo y se comprueba si ordena el fraude del segundo. A diferencia del AUC de la FASE 1, tiene en cuenta los ausentes y descubre relaciones que no duran.
2. **Índice de estabilidad de población (PSI).** Mide cuánto cambia el reparto de valores entre ambos periodos. Por encima de 0,25 se considera un cambio importante.
3. **Equivalencia.** Dos variables son equivalentes si ordenan igual las operaciones y faltan en las mismas filas.

| Motivo del descarte | Variables |
|--------------------------------------|-----------|
| Equivale a otra | 146 |
| Cambia demasiado dentro de entrenamiento | 23 |
| Casi siempre ausente | 9 |
| No ordena el periodo siguiente | 6 |

## Resultados

El mismo algoritmo, con ajustes fijos, aprende con cada conjunto. **Compara variables; no estima el rendimiento de un modelo.**

![Qué consigue cada conjunto de variables](figures/features/contribution.png)

1. **Las variables propias aportan mucho si solo se dispone de datos básicos.** La PR-AUC pasa de 0,224 a 0,311, una mejora de entre 0,067 y 0,104.
2. **No aportan nada demostrable si también están las del proveedor.** La diferencia va de -0,002 a 0,009 e incluye el cero. Las columnas C y D ya resumen el historial.
3. **Seleccionar apenas cuesta rendimiento.** Con 280 variables se obtiene 0,570, y con las 464, 0,569. El ROC-AUC sí baja un poco, de 0,904 a 0,899.

**Entonces, ¿para qué sirven las propias?** Porque se pueden explicar. «Quinta operación en 24 horas» es un motivo que un analista entiende; «V258 alto», no. Además, no dependen de un proveedor externo. La FASE 5 podrá decidir cuánto rendimiento merece la pena ceder a cambio.

## Patrones de comportamiento

![Tasa de fraude según el comportamiento. Línea gris: tasa media](figures/features/behaviour.png)

- **El ritmo importa.** Sin operaciones en las 24 horas previas, la tasa es del 2,7 %; con cinco o más, del 10,3 %.
- **Repetir importe es una señal.** La tasa pasa del 3,4 % al 7,3 % cuando el importe ya se había repetido dos veces.
- **Alejarse del gasto habitual apenas lo es.** Entre gastar la mitad y gastar el doble de la media hay menos de un punto de diferencia.
- **Un dispositivo nuevo no es más peligroso.** La tasa es del 12,2 %, frente al 15,1 % de uno ya usado. Contradice la intuición; es compatible con un defraudador que repite desde el mismo equipo, pero estos datos no lo demuestran.

## Calidad y tests

| Qué se prueba | Cómo |
|----------------------------------|---------------------------------------------|
| Que el futuro no influye | Se borran o alteran las operaciones posteriores y nada cambia |
| Lo mismo con datos reales | Los primeros 60 días se recalculan sin el resto: más de 200.000 filas idénticas |
| Que el cálculo es correcto | Ejemplo resuelto a mano y comparación con un cálculo literal en Python |
| Una segunda implementación | El historial del cliente coincide, día a día, con el de dbt en PostgreSQL |
| Que nada prohibido llega al modelo | La clave, el cliente y la etiqueta se rechazan |
| Los propios tests | Se introdujeron siete errores a propósito; los siete se detectaron |

Resultado: 131 tests de Python superados, 0 fallidos, con una cobertura del 99 %.

## Problemas encontrados y soluciones

| Problema | Solución |
|-------------------------------------|---------------------------------------|
| La correlación lineal daba por iguales `C1` y `C4` (0,97); sin el 1 % de valores más altos es de -0,08 | Comparar los órdenes y las filas ausentes. La FASE 1 usó la lineal: sus 111 V redundantes son orientativas |
| Con el historial completo, los recuentos crecerían con el tiempo | Ventanas de 30 días |
| Una desviación típica de cero dispara el cociente | Tolerancia de una unidad de importe |
| La media de importes podía variar entre ejecuciones | Sumas en decimal exacto |

## Limitaciones

- **No se puede comprobar que las columnas del proveedor solo usen el pasado,** porque su fórmula no se publica. Son las que más aportan, así que es la principal reserva sobre cualquier resultado posterior.
- El cliente es una aproximación: en una de cada cuatro operaciones no coincide con `D3`.
- Los primeros 30 días tienen el historial incompleto. La columna `history_days` permite excluirlos.
- La selección y la comparación usan el mismo periodo, lo que puede favorecer algo a las seleccionadas.
- Validación y prueba no intervienen en la selección, pero su periodo sí formó parte del análisis descriptivo de las FASES 1 y 2.
- Un AUC alto en variables con pocos datos, como las del dispositivo, se debe en buena parte a que tener el dato ya informa.

## Conexión con las siguientes fases

La FASE 4 entrenará modelos con estas particiones y los comparará con las reglas de la FASE 2. Decidirá también si excluye los primeros 30 días. La FASE 8 usará el mismo SQL para puntuar operaciones nuevas, y la FASE 9 vigilará con el PSI las que más cambian: `D15` y `missing_deltas` son las primeras candidatas.

## Preguntas de entrevista

**¿Cómo garantizas que no hay leakage?** Con una prueba, no con una promesa: borro el futuro, recalculo y comparo. Si una sola fila cambia, el test falla.

**¿Por qué no usas el historial de fraude del cliente, si es tan potente?** Porque en producción la etiqueta llega semanas después y no sé cuántas. Usarla daría métricas que no se cumplirían.

**Tus variables no mejoran a las del proveedor. ¿Ha sido un fracaso?** No. Demuestran que con datos básicos se recupera parte de la señal, y son explicables. Ocultar ese resultado habría sido el error.

**¿Por qué partir por tiempo y no al azar?** Porque el modelo predecirá el futuro. Al azar, operaciones del mismo cliente y del mismo día caerían a ambos lados.

**¿Qué diferencia hay entre relevancia y estabilidad?** Una variable puede separar muy bien el fraude este mes y no servir el siguiente. Hay que exigir las dos cosas.

# FASE 4: Modelos de referencia

## Qué construimos y por qué

Esta fase entrena los primeros cuatro modelos y, sobre todo, fija **cómo se comparan**. Sin una referencia fiable no se puede saber si un modelo más complejo merece la pena.

**Problema que resuelve.** El equipo de fraude no puede revisar todo. Necesita que las operaciones más sospechosas aparezcan primero, y saber cuántos fraudes encontrará con el tiempo que tiene.

## Alternativas y decisiones

| Decisión | Alternativas | Motivo |
|------------------------|------------------------|------------------------------------------|
| Periodos sucesivos | Validación cruzada aleatoria | El modelo predecirá el futuro, no un pasado mezclado |
| PR-AUC | Exactitud, ROC-AUC | Se centra en la clase rara; el ROC-AUC queda como apoyo |
| Capacidad diaria | Umbral de 0,5 | Refleja cómo trabaja un equipo de revisión |
| Ajustes fijos | Optimizar ya | Una referencia no debe llevar ventaja oculta |
| Pesos y submuestreo | SMOTE | Solo usan operaciones reales |
| JSON versionado | MLflow | Son 30 entrenamientos y caben en un archivo; MLflow llegará en la FASE 5 |

El ADR 0008 desarrolla estas decisiones.

## Archivos principales

| Archivo | Función |
|--------------------------------------|------------------------------------------|
| `src/bankguard/models/validation.py` | Define los periodos y carga los datos permitidos |
| `src/bankguard/models/baselines.py` | Modelos, experimentos y entrenamiento |
| `src/bankguard/models/metrics.py` | Métricas, umbrales, capacidad diaria e intervalos |
| `src/bankguard/models/rules.py` | Las reglas de la FASE 2, para compararlas sin PostgreSQL |
| `src/bankguard/models/evaluate.py` | Comparación, desbalanceo y estudio de errores |
| `src/bankguard/eda/baseline_report.py` | Genera informe y figuras |

`bankguard train-baselines` entrena y guarda modelos y puntuaciones en `artifacts/`, que Git ignora. `bankguard baseline-report` los evalúa sin volver a entrenar.

## Cómo se valida

| Periodo | Aprende (semanas) | Se juzga (semanas) | Tasa de fraude |
|----------------|-------------------|-------------------|--------------|
| 1 | 0-7 | 9-11 | 4,0 % |
| 2 | 0-10 | 12-14 | 3,5 % |
| 3 | 0-13 | 15-17 | 4,3 % |
| Validación | 0-17 | 19-21 | 3,4 % |

- Entre aprender y juzgar siempre queda **una semana de separación**.
- Medianas, escalas y categorías se aprenden **solo con el periodo de aprendizaje**. Van dentro del mismo `Pipeline` que el modelo, y así no se pueden ajustar con otros datos por descuido.
- **Ningún modelo ha visto la partición de prueba.** Se usará una sola vez, con el modelo final.

## Los cuatro modelos

| Modelo | Cómo decide | Datos que recibe |
|--------------------|--------------------------------------|------------------------------|
| Regresión logística | Suma ponderada de las variables | Logaritmos, escala, ausentes marcados |
| Random Forest | Promedia 200 árboles independientes | Valores originales |
| LightGBM | Encadena 300 árboles; cada uno corrige a los anteriores | Valores originales |
| XGBoost | La misma idea, con otra forma de hacer crecer los árboles | Valores originales |

La regresión es el listón mínimo: sencilla y fácil de explicar. Si los árboles no la superaran con claridad, no se justificarían.

## Resultados

| Modelo | 1 | 2 | 3 | Validación | Intervalo 95 % | ROC-AUC |
|--------------------|-------|-------|-------|----------|----------------|--------|
| Regresión logística | 0,518 | 0,427 | 0,558 | 0,439 | 0,392 a 0,485 | 0,856 |
| Random Forest | 0,576 | 0,484 | 0,585 | 0,471 | 0,420 a 0,521 | 0,896 |
| LightGBM | 0,603 | 0,523 | 0,621 | 0,522 | 0,473 a 0,566 | 0,904 |
| XGBoost | 0,590 | 0,516 | 0,609 | 0,514 | 0,469 a 0,559 | 0,900 |

Las cifras son PR-AUC. Ordenar al azar daría 0,034 en validación, su tasa de fraude.

1. **LightGBM es el mejor en los cuatro periodos.** Su ventaja sobre XGBoost es mínima y podría desaparecer con otros ajustes: ambos pasan a la FASE 5.
2. **El orden de los modelos no cambia nunca,** aunque el nivel sí. El periodo influye tanto como el algoritmo, y por eso un único resultado engaña.

![Precisión y fraudes detectados en validación. En gris, los otros modelos](figures/models/precision_recall.png)

## Qué significa para el equipo

Cada día se revisan las operaciones con mayor puntuación. Con LightGBM en validación:

| Alertas al día | Precisión | Fraudes detectados | Importe detectado |
|----------------|-----------|--------------------|-------------------|
| 50 | 67,9 % | 36,5 % | 31,6 % |
| 100 | 46,5 % | 50,0 % | 47,1 % |
| 200 | 30,1 % | 64,8 % | 65,9 % |

![Matrices de confusión con 100 alertas diarias](figures/models/confusion.png)

**Frente a las reglas de la FASE 2.** En estas mismas semanas, las reglas generan 12.434 alertas, con una precisión del 8,3 %, y detectan el 53,0 % de los fraudes. Con las mismas alertas, LightGBM detecta el 84,1 %. O, visto de otro modo, con 200 al día (4.200 en total, un tercio) detecta un importe similar al de las reglas.

**Con un umbral fijo.** El umbral con mejor F1 se aprende en el periodo 3 y se aplica a validación:

| Modelo | Umbral | Alertas | Precisión | Fraudes detectados | Falsos positivos | F1 |
|--------------------|---------|---------|-----------|-----------|-----------|-------|
| Regresión logística | 0,221 | 1.474 | 51,7 % | 39,0 % | 1,3 % | 0,445 |
| Random Forest | 0,189 | 1.527 | 52,3 % | 40,9 % | 1,3 % | 0,459 |
| LightGBM | 0,198 | 1.446 | 58,8 % | 43,5 % | 1,1 % | 0,500 |
| XGBoost | 0,179 | 1.599 | 55,9 % | 45,8 % | 1,3 % | 0,503 |

Con este criterio, XGBoost y LightGBM quedan prácticamente empatados.

## El efecto del desbalanceo

Es habitual «equilibrar» las clases antes de entrenar. Aquí se compararon dos formas:

| LightGBM en validación | PR-AUC | Puntuación media | Alertas con umbral 0,5 | Precisión |
|------------------------------|--------|------------------|------------------|-----------|
| Sin tratar | 0,522 | 3,0 % | 711 | 84,5 % |
| Pesos | 0,491 | 21,6 % | 6.248 | 21,7 % |
| Submuestreo | 0,504 | 8,8 % | 1.691 | 52,2 % |

**Equilibrar no mejora el orden; en casi todos los casos lo empeora.** Lo que hace es inflar las puntuaciones: con pesos, la media es del 21,6 % cuando el fraude real es del 3,4 %. Detecta más con el umbral de 0,5, pero eso mismo se consigue bajando el umbral del modelo original, sin estropear sus probabilidades.

El submuestreo sí tiene una utilidad: entrena en menos de la mitad del tiempo a cambio de una pérdida moderada. La FASE 5 puede aprovecharlo para explorar ajustes.

## Qué errores comete

Estudio de LightGBM con 100 alertas diarias:

![Fraudes detectados en cada grupo](figures/models/errors.png)

- **El producto W es el punto débil.** Reúne la mitad de los fraudes y solo se detecta el 26,3 %, frente al 77,7 % del producto C. Coincide con la ausencia de datos del dispositivo: sin ellos se detecta el 27,1 %; con ellos, el 74,3 %.
- **Cambiar de algoritmo no lo arregla.** El 41 % de los fraudes (804) no los detecta ninguno de los cuatro modelos. Apunta a que falta información, más que complejidad.
- **El modelo no aprovecha a los reincidentes.** Los clientes aproximados con fraude en el entrenamiento suman 1.074 operaciones, de las que 557 son fraude, pero solo se detecta el 36,8 %. Es el precio de no usar el historial de fraude (ADR 0005). En un banco, un bloqueo de tarjeta cubriría ese caso; aquí no se puede evaluar bien, porque no se sabe cuándo se confirmó cada fraude.

## Los primeros 30 días

La FASE 3 dejó pendiente si excluir las operaciones con historial incompleto. **Se conservan.** Sin ellas, LightGBM baja en los periodos 2 y 3 (de 0,523 a 0,509 y de 0,621 a 0,598) y en validación la diferencia no se distingue del azar.

## Calidad y tests

| Qué se prueba | Cómo |
|----------------------------------|---------------------------------------------|
| Que el futuro no influye | Se alteran variables y etiquetas posteriores y el modelo no cambia |
| Que el umbral no hace trampa | Se cambian las etiquetas de validación y el umbral es el mismo |
| Que las métricas son correctas | Comparación con scikit-learn y ejemplos resueltos a mano |
| Que es reproducible | Entrenar otra vez da puntuaciones idénticas, también desde una instalación limpia con los datos reales (LightGBM y regresión) |
| Que las reglas son las mismas | Marcan exactamente las mismas operaciones que dbt en PostgreSQL |
| Los propios tests | Se introdujeron diez errores a propósito; los diez se detectaron |

Resultado: 162 tests de Python superados, 0 fallidos, con una cobertura del 98 %.

## Problemas encontrados y soluciones

| Problema | Solución |
|-------------------------------------|---------------------------------------|
| La regresión logística no convergía por columnas casi repetidas | Doble precisión. Si un modelo no converge, el entrenamiento falla |
| La regresión caía a 0,385 en el periodo 2 | Ver el apartado siguiente |
| Random Forest variaba en los últimos decimales entre ejecuciones | Redondear las puntuaciones a diez decimales |

**Un incidente en los datos.** El periodo 2 es más difícil para todos, pero la regresión caía mucho más que el resto. El día 90, el dato `card3` faltó en 813 de 3.353 operaciones, cuando solo había faltado 4 veces en todo el periodo de aprendizaje. Al escalar esa marca de ausencia, tan rara, se convertía en un número enorme y dominaba el resultado. Las marcas ya no se escalan, y la PR-AUC sube a 0,427. LightGBM también tuvo ese día un resultado bajo (0,372, frente a una mediana diaria de 0,506), aunque dentro de su variación habitual. Es un buen ejemplo de por qué la FASE 9 debe vigilar los datos de entrada, no solo el modelo: los días 159 y 160 ocurrió otra vez.

## Limitaciones

- Los ajustes no están optimizados. No se debe concluir que un algoritmo sea mejor que otro en general.
- El tamaño de la muestra del bosque se redujo a la mitad por tiempo de entrenamiento, lo que puede perjudicarlo algo.
- Los tres primeros periodos coinciden en parte con las semanas usadas para seleccionar variables.
- Los intervalos remuestrean días. No recogen la variación entre entrenamientos ni que los fraudes de un cliente se repitan en días distintos, así que son algo estrechos.
- La capacidad de 100 alertas diarias es un supuesto.
- Validación ya ha servido para comparar modelos, así que deja de ser del todo independiente. El periodo de prueba, por su parte, sí formó parte del análisis descriptivo de las FASES 1 y 2.
- Las columnas del proveedor siguen siendo opacas: si alguna mirase al futuro, estos resultados serían optimistas.
- El dataset ULB, previsto para contrastar el desbalanceo con otros datos, no está disponible todavía.

## Conexión con las siguientes fases

La FASE 5 optimizará LightGBM y XGBoost, estudiará si sus puntuaciones son probabilidades fiables y elegirá el umbral con criterios económicos. Solo entonces se abrirá la partición de prueba.

## Preguntas de entrevista

**¿Por qué no presentas la exactitud?** Porque aprobar todo acertaría el 96,6 % de las veces sin detectar un solo fraude.

**¿Por qué PR-AUC y no ROC-AUC?** Con tan poco fraude, el ROC-AUC parece bueno aunque la mayoría de las alertas sean falsas. La regresión tiene 0,856 de ROC-AUC y, aun así, más de la mitad de sus 100 alertas diarias son erróneas.

**¿No deberías haber equilibrado las clases?** Lo probé. No mejora el orden y estropea las probabilidades. El desbalanceo se gestiona mejor con el umbral.

**¿Cómo supiste que la caída de la regresión era un problema de datos?** Porque un modelo caía mucho más que los demás en un solo periodo. Miré en qué días se concentraban sus falsas alarmas y la mayoría eran de uno solo.

**¿Qué harías para detectar más fraude en el producto W?** Conseguir más información antes que un modelo mayor: los cuatro algoritmos fallan en los mismos casos.

# Conclusiones

El proyecto se instala con un comando, valida sus datos y genera su documentación. La FASE 1 confirma que IEEE-CIS es adecuado: hay volumen, fraude suficiente y señal.

También fija las condiciones de lo que sigue: validación temporal, ninguna variable basada en etiquetas recientes y evaluación en casos y en dinero. La FASE 2 añade un almacén analítico que se reconstruye con dos comandos y una referencia que superar: cuatro reglas que detectan el 56,80 % de los fraudes con una precisión del 8,19 %.

La FASE 3 resuelve la duda que quedaba abierta: el cliente aproximado permite construir variables de comportamiento útiles sin *leakage*. Con datos básicos elevan la PR-AUC de 0,224 a 0,311, aunque no superan a las que ya calcula el proveedor.

La FASE 4 confirma que un modelo aprende algo útil. LightGBM, sin optimizar, detecta la mitad de los fraudes con 100 revisiones diarias y supera con claridad a las reglas. También muestra dónde falla: en las operaciones sin datos del dispositivo, donde ningún algoritmo de los probados encuentra señal suficiente.

Quedan dos incertidumbres. Las columnas más potentes son también las que no se pueden explicar ni auditar, y falta el examen final con la partición de prueba, que ningún modelo ha visto.

# Glosario técnico

| Término | Definición |
|----------------------|--------------------------------------------------------------|
| ADR | *Architecture Decision Record*: registro breve de una decisión, su contexto y sus consecuencias |
| AUC de una variable | Probabilidad de que un fraude tenga un valor mayor que una operación legítima |
| Agregado | Tabla con métricas ya calculadas por día, categoría o regla |
| Calibración | Grado en que una probabilidad predicha coincide con la frecuencia real |
| Contrato de datos | Reglas que una tabla debe cumplir para poder utilizarse |
| Data drift | Cambio en la distribución de las variables de entrada |
| Data leakage | Uso en el entrenamiento de información que no existiría al predecir |
| dbt | Herramienta que organiza transformaciones SQL con dependencias y tests |
| Dimensión | Tabla que describe algo por lo que se filtra: día, tarjeta, dispositivo |
| Entidad | Aproximación a un cliente construida con varias columnas |
| F1 | Media armónica de precisión y fraudes detectados |
| Falso negativo | Fraude que el sistema no detecta |
| Falso positivo | Operación legítima señalada como sospechosa |
| Gradient boosting | Suma de árboles en la que cada uno corrige los errores de los anteriores |
| Hechos | Tabla con una fila por suceso; aquí, por operación |
| Índice parcial | Índice que solo incluye las filas que cumplen una condición |
| Índice de estabilidad de población (PSI) | Medida de cuánto cambia el reparto de una variable entre dos periodos |
| Intervalo de Wilson | Intervalo de confianza para proporciones, fiable con tasas bajas |
| Lock file | Archivo con la versión exacta de cada dependencia |
| Manifiesto | Registro del origen, la huella y el tamaño de unos datos |
| Lift | Tasa de fraude de un grupo dividida entre la tasa global |
| Matriz de confusión | Recuento de aciertos y errores según lo predicho y lo ocurrido |
| Mart | Tabla final, preparada para un uso de negocio |
| Monolito modular | Una sola aplicación dividida en módulos con fronteras claras |
| Parquet | Formato de archivo columnar, comprimido y con tipos |
| Partición temporal | Reparto de los datos por fecha: se aprende con lo anterior y se evalúa con lo posterior |
| Point-in-time | Cálculo que usa solo lo conocido en el instante de la operación |
| PR-AUC | Área bajo la curva precision-recall; adecuada con clases muy desbalanceadas |
| Precision@K | Proporción de fraudes entre las K operaciones de mayor riesgo |
| Prediction drift | Cambio en la distribución de las predicciones |
| Recall@K | Proporción del fraude total contenida en las K operaciones de mayor riesgo |
| SHAP | Método que reparte una predicción entre las variables que la producen |
| Submuestreo | Entrenar con todos los fraudes y solo una parte de las operaciones legítimas |
| Training-serving skew | Diferencia entre las variables usadas al entrenar y al predecir |
| Ventana temporal | Periodo anterior a cada operación sobre el que se calcula una variable |

# Referencias

- IEEE-CIS Fraud Detection: <https://www.kaggle.com/competitions/ieee-fraud-detection/data>
- Credit Card Fraud Detection: <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud>
- PaySim: <https://www.kaggle.com/datasets/ealaxi/paysim1>
- P. Grover et al., *Fraud Dataset Benchmark and Applications*, sobre el origen de IEEE-CIS: <https://arxiv.org/abs/2208.14417>
- Documentación de PostgreSQL: <https://www.postgresql.org/docs/18/>
- Documentación de dbt: <https://docs.getdbt.com/>
- Documentación de uv: <https://docs.astral.sh/uv/>
- Documentación de pydantic-settings: <https://docs.pydantic.dev/latest/concepts/pydantic_settings/>
- Documentación de scikit-learn: <https://scikit-learn.org/stable/>
- Documentación de LightGBM: <https://lightgbm.readthedocs.io/>
- Documentación de XGBoost: <https://xgboost.readthedocs.io/>
- Documentación de Typst: <https://typst.app/docs/>
- Conventional Commits: <https://www.conventionalcommits.org/>
