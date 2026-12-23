---
title: "BANKGUARD AI"
subtitle: "Plataforma end-to-end de detección de fraude y análisis bancario"
author: "rubensanle"
version: "0.2.0"
status: "FASE 1: adquisición y análisis exploratorio"
date: "23 de diciembre de 2026"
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

Este capítulo describe la arquitectura objetivo. En la versión actual existen los módulos `core`, `data` y `eda`, la línea de comandos y la documentación.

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
| `data` | Ingesta, esquemas, validación y acceso a datos | 1-2 |
| `eda` | Mediciones, figuras e informes del análisis exploratorio | 1 |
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

# Conclusiones

El proyecto se instala con un comando, valida sus datos y genera su documentación. La FASE 1 confirma que IEEE-CIS es adecuado: hay volumen, fraude suficiente y señal.

También fija las condiciones de lo que sigue: validación temporal, ninguna variable basada en etiquetas recientes y evaluación en casos y en dinero. Todavía no hay modelos, así que nada de lo anterior demuestra capacidad de detección.

La principal incertidumbre es si el cliente aproximado permite construir variables de comportamiento útiles sin introducir *leakage*. Resolverla es el propósito de la FASE 3.

# Glosario técnico

| Término | Definición |
|----------------------|--------------------------------------------------------------|
| ADR | *Architecture Decision Record*: registro breve de una decisión, su contexto y sus consecuencias |
| AUC de una variable | Probabilidad de que un fraude tenga un valor mayor que una operación legítima |
| Calibración | Grado en que una probabilidad predicha coincide con la frecuencia real |
| Contrato de datos | Reglas que una tabla debe cumplir para poder utilizarse |
| Data drift | Cambio en la distribución de las variables de entrada |
| Data leakage | Uso en el entrenamiento de información que no existiría al predecir |
| dbt | Herramienta que organiza transformaciones SQL con dependencias y tests |
| Entidad | Aproximación a un cliente construida con varias columnas |
| Falso negativo | Fraude que el sistema no detecta |
| Falso positivo | Operación legítima señalada como sospechosa |
| Intervalo de Wilson | Intervalo de confianza para proporciones, fiable con tasas bajas |
| Lock file | Archivo con la versión exacta de cada dependencia |
| Manifiesto | Registro del origen, la huella y el tamaño de unos datos |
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
- P. Grover et al., *Fraud Dataset Benchmark and Applications*, sobre el origen de IEEE-CIS: <https://arxiv.org/abs/2208.14417>
- Documentación de uv: <https://docs.astral.sh/uv/>
- Documentación de pydantic-settings: <https://docs.pydantic.dev/latest/concepts/pydantic_settings/>
- Documentación de Typst: <https://typst.app/docs/>
- Conventional Commits: <https://www.conventionalcommits.org/>
