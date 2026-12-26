"""Data model of the dashboard: tables, relationships and measures.

Names are in Spanish because business users read them. Each measure has a single definition,
used by Power BI and by the KPI dictionary.
"""

from dataclasses import dataclass

DATA_FOLDER = "DataFolder"
FACT = "Operaciones"
NOT_JUDGED = "Sin evaluar"


@dataclass(frozen=True)
class Column:
    """A column of the file and the name that users see."""

    source: str
    name: str
    kind: str = "string"
    hidden: bool = False
    sort_by: str = ""
    number_format: str = ""


@dataclass(frozen=True)
class Table:
    """A table of the dashboard and the query that fills its file."""

    name: str
    file: str
    query: str
    columns: tuple[Column, ...]
    description: str


@dataclass(frozen=True)
class Measure:
    """A calculation of the dashboard, with its meaning for the KPI dictionary."""

    name: str
    expression: str
    number_format: str
    folder: str
    description: str


INTEGER, DECIMAL, PERCENT = "#,0", "#,0.000", "0.0%"
MONEY = "#,0 \\U\\S\\D"

TABLES = (
    Table(
        FACT,
        "operaciones",
        f"""
        SELECT
            t.transaction_id, t.day_number, t.hour_of_day, t.product_code, t.card_key,
            t.device_key, t.purchaser_email_domain, t.amount::double precision AS amount,
            CASE WHEN t.amount < 50 THEN 'Menos de 50' WHEN t.amount < 200 THEN '50 a 200'
                 WHEN t.amount < 500 THEN '200 a 500' ELSE '500 o más' END AS amount_band,
            CASE WHEN t.amount < 50 THEN 1 WHEN t.amount < 200 THEN 2
                 WHEN t.amount < 500 THEN 3 ELSE 4 END AS amount_order,
            t.is_fraud::integer AS is_fraud, t.is_suspicious::integer AS is_suspicious,
            coalesce(s.period, '{NOT_JUDGED}') AS period, s.probability,
            coalesce(s.risk_level, '{NOT_JUDGED}') AS risk_level, s.daily_rank,
            coalesce(s.simulated_status, 'Sin revisión') AS simulated_status, s.main_reasons
        FROM marts.fct_transactions AS t
        LEFT JOIN marts.fct_scores AS s USING (transaction_id)
        WHERE t.is_fraud IS NOT NULL
        ORDER BY t.transaction_id
        """,
        (
            Column("transaction_id", "Operación", "int64"),
            Column("day_number", "Día de la operación", "int64", hidden=True),
            Column("hour_of_day", "Hora", "int64"),
            Column("product_code", "Producto"),
            Column("card_key", "Clave de tarjeta", hidden=True),
            Column("device_key", "Clave de dispositivo", hidden=True),
            Column("purchaser_email_domain", "Clave de email", hidden=True),
            Column("amount", "Importe", "double", number_format="#,0.00"),
            Column("amount_band", "Tramo de importe", sort_by="Orden del tramo"),
            Column("amount_order", "Orden del tramo", "int64", hidden=True),
            Column("is_fraud", "Es fraude", "int64", hidden=True),
            Column("is_suspicious", "Cumple una regla", "int64", hidden=True),
            Column("period", "Clave de periodo", hidden=True),
            Column("probability", "Probabilidad de fraude", "double", number_format=PERCENT),
            Column("risk_level", "Clave de riesgo", hidden=True),
            Column("daily_rank", "Puesto del día", "int64"),
            Column("simulated_status", "Estado simulado"),
            Column("main_reasons", "Principales factores"),
        ),
        "Una fila por operación con etiqueta.",
    ),
    Table(
        "Calendario",
        "calendario",
        """
        SELECT day_number, week_number FROM marts.dim_day
        WHERE split = 'train' ORDER BY day_number
        """,
        (Column("day_number", "Día", "int64"), Column("week_number", "Semana", "int64")),
        "Días y semanas relativos. El dataset no publica fechas reales.",
    ),
    Table(
        "Tarjeta",
        "tarjeta",
        """
        SELECT card_key, card_network,
               CASE card_type WHEN 'debit' THEN 'Débito' WHEN 'credit' THEN 'Crédito'
                    WHEN 'charge card' THEN 'Cargo' ELSE 'Desconocido' END AS card_type
        FROM marts.dim_card ORDER BY card_key
        """,
        (
            Column("card_key", "Clave", hidden=True),
            Column("card_network", "Red"),
            Column("card_type", "Tipo de tarjeta"),
        ),
        "Red y tipo de la tarjeta.",
    ),
    Table(
        "Dispositivo",
        "dispositivo",
        """
        SELECT device_key, os_family, browser_family,
               CASE device_type WHEN 'mobile' THEN 'Móvil' WHEN 'desktop' THEN 'Ordenador'
                    ELSE 'Sin dato' END AS device_type
        FROM marts.dim_device ORDER BY device_key
        """,
        (
            Column("device_key", "Clave", hidden=True),
            Column("device_type", "Tipo de dispositivo"),
            Column("os_family", "Sistema operativo"),
            Column("browser_family", "Navegador"),
        ),
        "Dispositivo utilizado.",
    ),
    Table(
        "Email",
        "email",
        "SELECT email_domain, provider FROM marts.dim_email_domain ORDER BY email_domain",
        (
            Column("email_domain", "Dominio"),
            Column("provider", "Proveedor de email"),
        ),
        "Dominio de email del comprador.",
    ),
    Table(
        "Periodo",
        "periodo",
        f"""
        SELECT period, period_order, period_name, use, pr_auc::double precision AS pr_auc
        FROM marts.dim_period
        UNION ALL
        SELECT '{NOT_JUDGED}', 0, '{NOT_JUDGED}', 'El modelo aprendió de estas semanas', NULL
        ORDER BY period_order
        """,
        (
            Column("period", "Clave", hidden=True),
            Column("period_order", "Orden", "int64", hidden=True),
            Column("period_name", "Periodo", sort_by="Orden"),
            Column("use", "Uso"),
            Column("pr_auc", "PR-AUC del periodo", "double", hidden=True),
        ),
        "Periodos de evaluación del modelo.",
    ),
    Table(
        "Riesgo",
        "riesgo",
        f"""
        SELECT risk_level, risk_order, action FROM marts.dim_risk
        UNION ALL SELECT '{NOT_JUDGED}', 5, 'Sin predicción' ORDER BY risk_order
        """,
        (
            Column("risk_level", "Nivel de riesgo", sort_by="Orden"),
            Column("risk_order", "Orden", "int64", hidden=True),
            Column("action", "Actuación propuesta"),
        ),
        "Niveles de riesgo.",
    ),
    Table(
        "Factores",
        "factores",
        """
        SELECT transaction_id, position, label, feature_group,
               contribution::double precision AS contribution
        FROM marts.fct_reasons ORDER BY transaction_id, position
        """,
        (
            Column("transaction_id", "Operación", "int64", hidden=True),
            Column("position", "Posición", "int64"),
            Column("label", "Factor"),
            Column("feature_group", "Grupo de variables"),
            Column("contribution", "Contribución", "double", number_format="0.00"),
        ),
        "Las cinco variables que más pesan en cada operación explicada.",
    ),
    Table(
        "Semanas",
        "semanas",
        """
        SELECT w.week_number, p.period_name, w.pr_auc::double precision AS pr_auc,
               w.psi::double precision AS psi
        FROM marts.agg_model_weeks AS w INNER JOIN marts.dim_period AS p USING (period)
        ORDER BY w.week_number
        """,
        (
            Column("week_number", "Semana evaluada", "int64"),
            Column("period_name", "Periodo de la semana"),
            Column("pr_auc", "PR-AUC de la semana", "double", hidden=True),
            Column("psi", "PSI de la semana", "double", hidden=True),
        ),
        "Calidad del modelo por semana. No depende de los filtros de la página.",
    ),
    Table(
        "Umbrales",
        "umbrales",
        """
        SELECT period, threshold::double precision AS threshold,
               "precision"::double precision AS "precision", recall::double precision AS recall,
               alerts_per_day::double precision AS alerts_per_day
        FROM marts.agg_thresholds ORDER BY period, threshold
        """,
        (
            Column("period", "Clave de periodo", hidden=True),
            Column("threshold", "Umbral", "double", number_format="0%"),
            Column("precision", "Precisión del umbral", "double", hidden=True),
            Column("recall", "Detección del umbral", "double", hidden=True),
            Column("alerts_per_day", "Alertas del umbral", "double", hidden=True),
        ),
        "Resultado de avisar desde cada probabilidad.",
    ),
    Table(
        "Reglas",
        "reglas",
        """
        SELECT CASE rule WHEN 'any rule' THEN 'Cualquiera' WHEN 'high amount' THEN 'Importe alto'
                    WHEN 'velocity' THEN 'Muchas en una hora'
                    WHEN 'new client' THEN 'Nuevo e importe alto'
                    WHEN 'missing address' THEN 'Sin dirección' ELSE rule END AS rule,
               alerts::bigint AS alerts, "precision"::double precision AS "precision"
        FROM marts.agg_rules ORDER BY rule
        """,
        (
            Column("rule", "Patrón"),
            Column("alerts", "Operaciones con el patrón", "int64", hidden=True),
            Column("precision", "Fraude con el patrón", "double", hidden=True),
        ),
        "Patrones sospechosos sencillos, en todo el periodo con etiquetas.",
    ),
    Table(
        "Escenario",
        "escenario",
        """
        SELECT scenario_name, review_cost::double precision AS review_cost,
               false_alarm_cost::double precision AS false_alarm_cost,
               fraud_fee::double precision AS fraud_fee,
               recovered_share::double precision AS recovered_share
        FROM marts.dim_scenario ORDER BY scenario_name
        """,
        (
            Column("scenario_name", "Escenario de costes"),
            Column("review_cost", "Revisar una alerta", "double"),
            Column("false_alarm_cost", "Falsa alarma", "double"),
            Column("fraud_fee", "Gestión de un fraude", "double"),
            Column("recovered_share", "Pérdida evitada", "double"),
        ),
        "Costes supuestos. No proceden de los datos.",
    ),
    Table(
        "Capacidad",
        "capacidad",
        """
        SELECT DISTINCT daily_capacity::bigint AS daily_capacity
        FROM marts.agg_capacities ORDER BY daily_capacity
        """,
        (Column("daily_capacity", "Revisiones al día", "int64"),),
        "Operaciones que se pueden revisar cada día.",
    ),
    Table(
        "Matriz",
        "matriz",
        """
        SELECT * FROM (VALUES
            (1, 'Fraude', 1, 'Con alerta'), (1, 'Fraude', 2, 'Sin alerta'),
            (2, 'Legítima', 1, 'Con alerta'), (2, 'Legítima', 2, 'Sin alerta')
        ) AS cells (real_order, reality, alert_order, decision)
        """,
        (
            Column("real_order", "Orden real", "int64", hidden=True),
            Column("reality", "Realidad", sort_by="Orden real"),
            Column("alert_order", "Orden de decisión", "int64", hidden=True),
            Column("decision", "Decisión", sort_by="Orden de decisión"),
        ),
        "Filas y columnas de la matriz de confusión.",
    ),
    Table(
        "Conceptos",
        "conceptos",
        """
        SELECT * FROM (VALUES
            (1, 'Fraude no evitado'), (2, 'Revisión'), (3, 'Falsas alarmas'),
            (4, 'Si nadie revisara')
        ) AS items (item_order, item)
        """,
        (
            Column("item_order", "Orden del concepto", "int64", hidden=True),
            Column("item", "Concepto de coste", sort_by="Orden del concepto"),
        ),
        "Partes del coste simulado.",
    ),
)

# From many to one. A filter goes from the second table to the first.
RELATIONSHIPS = (
    (FACT, "Día de la operación", "Calendario", "Día"),
    (FACT, "Clave de tarjeta", "Tarjeta", "Clave"),
    (FACT, "Clave de dispositivo", "Dispositivo", "Clave"),
    (FACT, "Clave de email", "Email", "Dominio"),
    (FACT, "Clave de periodo", "Periodo", "Clave"),
    (FACT, "Clave de riesgo", "Riesgo", "Nivel de riesgo"),
    ("Factores", "Operación", FACT, "Operación"),
    ("Umbrales", "Clave de periodo", "Periodo", "Clave"),
)

_ALERT = """
VAR Capacidad = [Capacidad diaria]
RETURN
    CALCULATE(
        {measure},
        KEEPFILTERS(
            Operaciones[Puesto del día] >= 1 && Operaciones[Puesto del día] <= Capacidad
        )
    )
"""


def _alerted(measure: str) -> str:
    return _ALERT.format(measure=measure).strip()


VOLUME, MODEL, COST, OTHER = "1. Volumen", "2. Modelo", "3. Costes simulados", "4. Apoyo"

MEASURES = (
    Measure(
        "Total de operaciones",
        "COUNTROWS(Operaciones)",
        INTEGER,
        VOLUME,
        "Operaciones con etiqueta en el periodo elegido.",
    ),
    Measure(
        "Fraudes",
        "CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Es fraude] = 1))",
        INTEGER,
        VOLUME,
        "Operaciones etiquetadas como fraude.",
    ),
    Measure(
        "Tasa de fraude",
        "DIVIDE([Fraudes], [Total de operaciones])",
        PERCENT,
        VOLUME,
        "Fraudes entre el total de operaciones.",
    ),
    Measure(
        "Importe total",
        "SUM(Operaciones[Importe])",
        MONEY,
        VOLUME,
        "Suma de los importes.",
    ),
    Measure(
        "Importe defraudado",
        "CALCULATE([Importe total], KEEPFILTERS(Operaciones[Es fraude] = 1))",
        MONEY,
        VOLUME,
        "Suma de los importes de los fraudes, detectados o no.",
    ),
    Measure(
        "Operaciones sospechosas",
        "CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Cumple una regla] = 1))",
        INTEGER,
        VOLUME,
        "Operaciones que cumplen alguna de las cuatro reglas sencillas. No es el modelo.",
    ),
    Measure(
        "Operaciones evaluadas",
        "CALCULATE([Total de operaciones], KEEPFILTERS(Operaciones[Puesto del día] >= 1))",
        INTEGER,
        MODEL,
        "Operaciones con predicción de un modelo que no las había visto.",
    ),
    Measure(
        "Capacidad diaria",
        "SELECTEDVALUE(Capacidad[Revisiones al día], 100)",
        INTEGER,
        MODEL,
        "Revisiones al día elegidas en el filtro. Por defecto, 100.",
    ),
    Measure(
        "Alertas",
        _alerted("[Total de operaciones]"),
        INTEGER,
        MODEL,
        "Operaciones de mayor riesgo de cada día, hasta llenar la capacidad.",
    ),
    Measure(
        "Fraudes detectados",
        _alerted("[Fraudes]"),
        INTEGER,
        MODEL,
        "Fraudes que reciben una alerta.",
    ),
    Measure(
        "Falsas alarmas",
        "[Alertas] - [Fraudes detectados]",
        INTEGER,
        MODEL,
        "Alertas sobre operaciones legítimas.",
    ),
    Measure(
        "Fraudes evaluados",
        "CALCULATE([Fraudes], KEEPFILTERS(Operaciones[Puesto del día] >= 1))",
        INTEGER,
        MODEL,
        "Fraudes entre las operaciones evaluadas.",
    ),
    Measure(
        "Fraudes no detectados",
        "[Fraudes evaluados] - [Fraudes detectados]",
        INTEGER,
        MODEL,
        "Fraudes evaluados que no reciben alerta.",
    ),
    Measure(
        "Tasa de detección",
        "DIVIDE([Fraudes detectados], [Fraudes evaluados])",
        PERCENT,
        MODEL,
        "Fraudes detectados entre todos los fraudes evaluados (recall).",
    ),
    Measure(
        "Precisión",
        "DIVIDE([Fraudes detectados], [Alertas])",
        PERCENT,
        MODEL,
        "Alertas que resultan ser fraude.",
    ),
    Measure(
        "Tasa de alertas",
        "DIVIDE([Alertas], [Operaciones evaluadas])",
        PERCENT,
        MODEL,
        "Alertas entre las operaciones evaluadas.",
    ),
    Measure(
        "Tasa de falsos positivos",
        "DIVIDE([Falsas alarmas], [Operaciones evaluadas] - [Fraudes evaluados])",
        PERCENT,
        MODEL,
        "Operaciones legítimas que reciben una alerta.",
    ),
    Measure(
        "PR-AUC",
        "IF(HASONEVALUE(Periodo[Periodo]), MAX(Periodo[PR-AUC del periodo]))",
        DECIMAL,
        MODEL,
        "Calidad del orden por riesgo: 1 es perfecto y el azar equivale a la tasa de fraude. "
        "Se calcula en Python para cada periodo completo y no cambia con otros filtros.",
    ),
    Measure(
        "Importe defraudado detectado",
        _alerted("[Importe defraudado]"),
        MONEY,
        MODEL,
        "Importe de los fraudes que reciben una alerta.",
    ),
    Measure(
        "Importe defraudado evaluado",
        "CALCULATE([Importe defraudado], KEEPFILTERS(Operaciones[Puesto del día] >= 1))",
        MONEY,
        MODEL,
        "Importe de los fraudes entre las operaciones evaluadas.",
    ),
    Measure(
        "Pérdida estimada por fraude",
        """
VAR Gestion = SELECTEDVALUE(Escenario[Gestión de un fraude], 20)
VAR Evitada = SELECTEDVALUE(Escenario[Pérdida evitada], 0.9)
VAR SinRevisar = [Importe defraudado evaluado] + Gestion * [Fraudes evaluados]
VAR Revisado = [Importe defraudado detectado] + Gestion * [Fraudes detectados]
RETURN
    SinRevisar - Evitada * Revisado
""".strip(),
        MONEY,
        COST,
        "Importe y gestión de los fraudes, menos lo que evita la revisión. Simulada.",
    ),
    Measure(
        "Coste de revisión",
        "SELECTEDVALUE(Escenario[Revisar una alerta], 5) * [Alertas]",
        MONEY,
        COST,
        "Alertas por el coste supuesto de revisar cada una.",
    ),
    Measure(
        "Coste de falsas alarmas",
        "SELECTEDVALUE(Escenario[Falsa alarma], 10) * [Falsas alarmas]",
        MONEY,
        COST,
        "Falsas alarmas por el coste supuesto de cada una.",
    ),
    Measure(
        "Coste total simulado",
        "[Pérdida estimada por fraude] + [Coste de revisión] + [Coste de falsas alarmas]",
        MONEY,
        COST,
        "Pérdida por fraude, revisiones y falsas alarmas.",
    ),
    Measure(
        "Coste sin revisar",
        "[Importe defraudado evaluado] "
        "+ SELECTEDVALUE(Escenario[Gestión de un fraude], 20) * [Fraudes evaluados]",
        MONEY,
        COST,
        "Lo que costaría el fraude si nadie revisara nada.",
    ),
    Measure(
        "Coste frente a no revisar",
        "DIVIDE([Coste total simulado], [Coste sin revisar])",
        PERCENT,
        COST,
        "Por debajo del 100 %, revisar compensa en el escenario elegido.",
    ),
    Measure(
        "Celda de la matriz",
        """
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
""".strip(),
        INTEGER,
        OTHER,
        "Recuento de cada celda de la matriz de confusión.",
    ),
    Measure(
        "Coste por concepto",
        """
SWITCH(
    SELECTEDVALUE(Conceptos[Concepto de coste]),
    "Fraude no evitado", [Pérdida estimada por fraude],
    "Revisión", [Coste de revisión],
    "Falsas alarmas", [Coste de falsas alarmas],
    "Si nadie revisara", [Coste sin revisar]
)
""".strip(),
        MONEY,
        OTHER,
        "Reparte el coste simulado en sus partes y lo compara con no revisar.",
    ),
    Measure(
        "PR-AUC semanal",
        "MAX(Semanas[PR-AUC de la semana])",
        DECIMAL,
        OTHER,
        "PR-AUC de cada semana evaluada.",
    ),
    Measure(
        "PSI semanal",
        "MAX(Semanas[PSI de la semana])",
        DECIMAL,
        OTHER,
        "Cambio de las puntuaciones respecto a validación. Por debajo de 0,1 se considera estable.",
    ),
    Measure(
        "Precisión según umbral",
        "AVERAGE(Umbrales[Precisión del umbral])",
        PERCENT,
        OTHER,
        "Precisión si se avisa desde esa probabilidad, sin límite diario.",
    ),
    Measure(
        "Detección según umbral",
        "AVERAGE(Umbrales[Detección del umbral])",
        PERCENT,
        OTHER,
        "Fraudes detectados si se avisa desde esa probabilidad.",
    ),
    Measure(
        "Fraude según patrón",
        "MAX(Reglas[Fraude con el patrón])",
        PERCENT,
        OTHER,
        "Operaciones con el patrón que son fraude, en todo el periodo con etiquetas.",
    ),
    Measure(
        "Peso del factor",
        f"DIVIDE(\n    {_alerted('SUM(Factores[Contribución])')},\n    [Alertas]\n)",
        "0.00",
        OTHER,
        "Cuánto sube (positivo) o baja el riesgo ese factor, en log-odds: media de las alertas "
        "seleccionadas. Cuenta cuando está entre los cinco principales de la operación.",
    ),
)


def _quoted(name: str) -> str:
    return f"'{name}'"


def _block(expression: str, indent: str) -> str:
    return "\n".join(f"{indent}{line}" if line else "" for line in expression.splitlines())


def _table_tmdl(table: Table) -> str:
    lines = [f"/// {table.description}", f"table {_quoted(table.name)}", ""]
    for measure in MEASURES if table.name == FACT else ():
        lines += [
            f"\t/// {measure.description}",
            f"\tmeasure {_quoted(measure.name)} =",
            _block(measure.expression, "\t\t\t"),
            f"\t\tformatString: {measure.number_format}",
            f"\t\tdisplayFolder: {measure.folder}",
            "",
        ]
    for column in table.columns:
        lines += [f"\tcolumn {_quoted(column.name)}", f"\t\tdataType: {column.kind}"]
        if column.hidden:
            lines.append("\t\tisHidden")
        if column.number_format:
            lines.append(f"\t\tformatString: {column.number_format}")
        elif column.kind == "int64":
            lines.append("\t\tformatString: 0")
        lines += ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {column.source}"]
        if column.sort_by:
            lines.append(f"\t\tsortByColumn: {_quoted(column.sort_by)}")
        lines.append("")
    lines += [
        f"\tpartition {_quoted(table.name)} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        "\t\t\t\t    Source = Parquet.Document(",
        f'\t\t\t\t        File.Contents({DATA_FOLDER} & "\\{table.file}.parquet")',
        "\t\t\t\t    )",
        "\t\t\t\tin",
        "\t\t\t\t    Source",
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(lines)


def files(data_folder: str) -> dict[str, str]:
    """Return the content of every file of the semantic model."""
    tables = "\n".join(f"ref table {_quoted(table.name)}" for table in TABLES)
    order = ", ".join(f'"{name}"' for name in (DATA_FOLDER, *(table.name for table in TABLES)))
    relationships = "\n".join(
        f"relationship {many.lower()}-{one.lower()}\n"
        f"\tfromColumn: {_quoted(many)}.{_quoted(key)}\n"
        f"\ttoColumn: {_quoted(one)}.{_quoted(other)}\n"
        for many, key, one, other in RELATIONSHIPS
    )
    return {
        "definition/database.tmdl": "database\n\tcompatibilityLevel: 1601\n",
        "definition/model.tmdl": (
            "model Model\n\tculture: es-ES\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
            "\tdiscourageImplicitMeasures\n\tsourceQueryCulture: es-ES\n\n"
            # Dates are relative: automatic calendars would be meaningless.
            f"annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
            f"annotation PBI_QueryOrder = [{order}]\n\n{tables}\n"
        ),
        "definition/expressions.tmdl": (
            "/// Carpeta con los archivos que genera `bankguard dashboard`.\n"
            f'expression {DATA_FOLDER} = "{data_folder}" meta '
            '[IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\n'
            "\tannotation PBI_ResultType = Text\n"
        ),
        "definition/relationships.tmdl": relationships,
        **{f"definition/tables/{table.name}.tmdl": _table_tmdl(table) for table in TABLES},
    }


def dictionary() -> str:
    """Return the KPI dictionary."""
    lines = [
        "# Diccionario de KPIs\n",
        "> Generado con `uv run bankguard dashboard`. No editar a mano.\n",
        "Las medidas de coste usan supuestos de `configs/economics.yaml`. Las del modelo solo",
        "cuentan operaciones con predicción.\n",
    ]
    for folder in sorted({measure.folder for measure in MEASURES}):
        lines.append(f"## {folder}\n")
        for measure in MEASURES:
            if measure.folder == folder:
                lines += [
                    f"### {measure.name}\n",
                    f"{measure.description}\n",
                    f"```dax\n{measure.expression}\n```\n",
                ]
    return "\n".join(lines).rstrip() + "\n"
