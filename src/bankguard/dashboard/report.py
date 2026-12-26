"""Pages of the dashboard, in the text format of Power BI (PBIR)."""

import json
from typing import Any

from bankguard.dashboard.model import FACT, MEASURES, TABLES

_SCHEMAS = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
_MEASURE_NAMES = {measure.name for measure in MEASURES}
_COLUMNS = {table.name: {column.name for column in table.columns} for table in TABLES}

WIDTH, HEIGHT = 1280, 720
BLUE, ORANGE, GREEN, VIOLET = "#257DE0", "#F47230", "#00B894", "#6A4CE2"
INK, MUTED, GRID, PAGE = "#191919", "#666666", "#E4E4E4", "#F5F6F8"

THEME = {
    "name": "BANKGUARD",
    "dataColors": [BLUE, ORANGE, GREEN, VIOLET, "#9DC8F7", "#FBC3A3"],
    "background": "#FFFFFF",
    "foreground": INK,
    "tableAccent": BLUE,
    "textClasses": {
        "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": MUTED},
        "title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": INK},
        "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 22, "color": INK},
    },
}

JSON = dict[str, Any]
Box = tuple[int, int, int, int]


def _literal(value: object) -> JSON:
    if isinstance(value, bool):
        text = str(value).lower()
    elif isinstance(value, int | float):
        text = f"{value}D"
    else:
        text = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def _color(value: str) -> JSON:
    return {"solid": {"color": _literal(value)}}


def _field(name: str) -> tuple[JSON, str, str]:
    """Return the reference to a measure, or to a column written as ``Table[Column]``."""
    if name in _MEASURE_NAMES:
        entity, prop, kind = FACT, name, "Measure"
    else:
        entity, _, rest = name.partition("[")
        prop, kind = rest.rstrip("]"), "Column"
        if prop not in _COLUMNS[entity]:
            raise KeyError(name)
    expression = {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}
    return {kind: expression}, f"{entity}.{prop}", prop


def _projections(names: list[str], titles: dict[str, str]) -> JSON:
    projections = []
    for name in names:
        field, reference, native = _field(name)
        projection = {"field": field, "queryRef": reference, "nativeQueryRef": native}
        if name in titles:
            projection["displayName"] = titles[name]
        projections.append(projection)
    return {"projections": projections}


def _frame(title: str) -> JSON:
    """Return the title and the white background shared by every visual."""
    return {
        "title": [
            {
                "properties": {
                    "show": _literal(bool(title)),
                    "text": _literal(title),
                    "fontSize": _literal(11),
                    "bold": _literal(True),
                    "fontColor": _color(INK),
                }
            }
        ],
        "background": [
            {
                "properties": {
                    "show": _literal(True),
                    "color": _color("#FFFFFF"),
                    "transparency": _literal(0),
                }
            }
        ],
        "visualHeader": [{"properties": {"show": _literal(False)}}],
    }


def visual(
    kind: str,
    box: Box,
    roles: dict[str, list[str]],
    title: str = "",
    *,
    objects: JSON | None = None,
    sort: tuple[str, str] | None = None,
    titles: dict[str, str] | None = None,
    filters: list[JSON] | None = None,
) -> JSON:
    """Describe a visual: its type, place (x, y, width, height) and fields."""
    query: JSON = {
        "queryState": {role: _projections(names, titles or {}) for role, names in roles.items()}
    }
    if sort:
        query["sortDefinition"] = {
            "sort": [{"field": _field(sort[0])[0], "direction": sort[1]}],
            "isDefaultSort": False,
        }
    x, y, width, height = box
    result: JSON = {
        "position": {"x": x, "y": y, "z": 0, "width": width, "height": height},
        "visual": {
            "visualType": kind,
            "query": query,
            "objects": objects or {},
            "visualContainerObjects": _frame(title),
            "drillFilterOtherVisuals": True,
        },
    }
    if filters:
        result["filterConfig"] = {"filters": filters}
    return result


def text(box: Box, runs: list[tuple[str, int, str, bool]]) -> JSON:
    """Describe a text box, one paragraph per run (text, size, colour, bold)."""
    x, y, width, height = box
    paragraphs = [
        {
            "textRuns": [
                {
                    "value": value,
                    "textStyle": {
                        "fontFamily": "Segoe UI",
                        "fontSize": f"{size}pt",
                        "color": color,
                        "fontWeight": "bold" if bold else "normal",
                    },
                }
            ]
        }
        for value, size, color, bold in runs
    ]
    return {
        "position": {"x": x, "y": y, "z": 0, "width": width, "height": height},
        "visual": {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
            "visualContainerObjects": {
                "background": [{"properties": {"show": _literal(False)}}],
                "visualHeader": [{"properties": {"show": _literal(False)}}],
            },
        },
    }


def card(box: Box, measure: str, title: str = "") -> JSON:
    """Describe a single figure."""
    return visual(
        "card",
        box,
        {"Values": [measure]},
        title or measure,
        objects={
            "labels": [
                {
                    "properties": {
                        "fontSize": _literal(22),
                        "color": _color(INK),
                        "labelDisplayUnits": _literal(1),
                    }
                }
            ],
            "categoryLabels": [{"properties": {"show": _literal(False)}}],
        },
    )


def _in_filter(column: str, value: object) -> JSON:
    field, _, _ = _field(column)
    entity = field["Column"]["Expression"]["SourceRef"]["Entity"]
    literal = f"{value}L" if isinstance(value, int) else f"'{value}'"
    return {
        "Version": 2,
        "From": [{"Name": "t", "Entity": entity, "Type": 0}],
        "Where": [
            {
                "Condition": {
                    "In": {
                        "Expressions": [
                            {
                                "Column": {
                                    "Expression": {"SourceRef": {"Source": "t"}},
                                    "Property": field["Column"]["Property"],
                                }
                            }
                        ],
                        "Values": [[{"Literal": {"Value": literal}}]],
                    }
                }
            }
        ],
    }


def slicer(box: Box, column: str, title: str, selected: object = None) -> JSON:
    """Describe a drop-down filter. With a default value it always keeps one selected."""
    objects: JSON = {
        "data": [{"properties": {"mode": _literal("Dropdown")}}],
        "header": [{"properties": {"show": _literal(False)}}],
        "selection": [{"properties": {"strictSingleSelect": _literal(selected is not None)}}],
    }
    if selected is not None:
        objects["general"] = [{"properties": {"filter": {"filter": _in_filter(column, selected)}}}]
    return visual("slicer", box, {"Values": [column]}, title, objects=objects)


def _only(column: str, value: str, name: str) -> JSON:
    """Return a filter fixed to one value, for a page or a visual."""
    return {
        "name": name,
        "field": _field(column)[0],
        "type": "Categorical",
        "filter": _in_filter(column, value),
        "howCreated": "User",
    }


def _at_least_one(measure: str, name: str) -> JSON:
    field, _, _ = _field(measure)
    source = {"Expression": {"SourceRef": {"Source": "t"}}, "Property": measure}
    return {
        "name": name,
        "field": field,
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "t", "Entity": FACT, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "Comparison": {
                            "ComparisonKind": 2,  # Greater than or equal.
                            "Left": {"Measure": source},
                            "Right": {"Literal": {"Value": "1L"}},
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def _axes(
    category: str = "", *, labels: bool = False, colors: list[tuple[str, str]] | None = None
) -> JSON:
    """Return the options of a chart: name of its axis, data labels and colour per measure."""
    objects: JSON = {
        "categoryAxis": [
            {
                "properties": {
                    "showAxisTitle": _literal(bool(category)),
                    "titleText": _literal(category),
                    "axisType": _literal("Categorical"),
                    "maxMarginFactor": _literal(45),  # Room for long names.
                }
            }
        ],
        "valueAxis": [
            {
                "properties": {
                    "showAxisTitle": _literal(False),
                    "show": _literal(not labels),
                    "labelDisplayUnits": _literal(1),  # Whole figures, without "K" or "M".
                }
            }
        ],
        "labels": [{"properties": {"show": _literal(labels), "labelDisplayUnits": _literal(1)}}],
        "legend": [{"properties": {"position": _literal("Top"), "showTitle": _literal(False)}}],
    }
    if colors:
        objects["dataPoint"] = [
            {
                "properties": {"fill": _color(color)},
                "selector": {"metadata": f"{FACT}.{measure}"},
            }
            for measure, color in colors
        ]
        if len(colors) == 1:  # Bars with a single measure only read the general colour.
            objects["dataPoint"].insert(0, {"properties": {"fill": _color(colors[0][1])}})
    return objects


def _table(size: int) -> JSON:
    """Return the options of a table: text size and columns that fill its width."""
    font = {"fontSize": _literal(size)}
    return {
        "values": [{"properties": dict(font)}],
        "columnHeaders": [{"properties": font | {"columnAdjustment": _literal("growToFit")}}],
        "rowHeaders": [{"properties": dict(font)}],
        "total": [{"properties": dict(font)}],
    }


def _continuous(objects: JSON) -> JSON:
    objects["categoryAxis"][0]["properties"]["axisType"] = _literal("Scalar")
    return objects


def _header(title: str, subtitle: str) -> JSON:
    return text((24, 10, 640, 62), [(title, 18, INK, True), (subtitle, 10, MUTED, False)])


def _overview() -> list[JSON]:
    cards = (
        "Total de operaciones",
        "Tasa de fraude",
        "Importe defraudado",
        "Pérdida estimada por fraude",
        "Tasa de detección",
        "Tasa de alertas",
    )
    return [
        _header("Resumen ejecutivo", "Cuánto fraude hay, cuánto se detecta y qué cuesta."),
        slicer((672, 12, 188, 62), "Periodo[Periodo]", "Periodo", "Prueba"),
        slicer((868, 12, 188, 62), "Capacidad[Revisiones al día]", "Revisiones al día", 100),
        slicer((1064, 12, 192, 62), "Escenario[Escenario de costes]", "Costes supuestos", "Base"),
        *(
            card((24 + 206 * i, 84, 198, 92), name, name.removesuffix(" por fraude"))
            for i, name in enumerate(cards)
        ),
        visual(
            "lineChart",
            (24, 188, 740, 246),
            {"Category": ["Calendario[Día]"], "Y": ["Fraudes", "Fraudes detectados"]},
            "Fraudes de cada día y cuántos se detectan",
            objects=_continuous(
                _axes("Día", colors=[("Fraudes", ORANGE), ("Fraudes detectados", BLUE)])
            ),
        ),
        visual(
            "clusteredBarChart",
            (776, 188, 480, 246),
            {
                "Category": ["Operaciones[Producto]"],
                "Y": ["Importe defraudado", "Importe defraudado detectado"],
            },
            "Importe defraudado y detectado por producto (USD)",
            objects=_axes(
                colors=[("Importe defraudado", ORANGE), ("Importe defraudado detectado", BLUE)]
            ),
            sort=("Importe defraudado", "Descending"),
        ),
        visual(
            "tableEx",
            (24, 446, 740, 206),
            {
                "Values": [
                    "Riesgo[Nivel de riesgo]",
                    "Riesgo[Actuación propuesta]",
                    "Total de operaciones",
                    "Fraudes",
                    "Tasa de fraude",
                    "Importe defraudado",
                ]
            },
            "Operaciones según el riesgo que asigna el modelo",
            objects=_table(9),
        ),
        visual(
            "clusteredBarChart",
            (776, 446, 480, 206),
            {"Category": ["Conceptos[Concepto de coste]"], "Y": ["Coste por concepto"]},
            "Coste simulado (USD)",
            objects=_axes(labels=True, colors=[("Coste por concepto", VIOLET)]),
            sort=("Conceptos[Concepto de coste]", "Ascending"),
        ),
        text(
            (24, 660, 1232, 48),
            [
                (
                    "Demostración educativa con datos públicos anónimos. Los costes son supuestos, "
                    "no datos: sirven para comparar opciones, no para estimar ahorros reales. "
                    "El modelo solo propone un orden de revisión; decide una persona.",
                    9,
                    MUTED,
                    False,
                )
            ],
        ),
    ]


def _analysis() -> list[JSON]:
    rate = _axes(labels=True, colors=[("Tasa de fraude", ORANGE)])
    return [
        _header("Análisis del fraude", "Dónde y cuándo se concentra. Todo el histórico."),
        slicer((672, 12, 188, 62), "Operaciones[Producto]", "Producto"),
        slicer((868, 12, 188, 62), "Tarjeta[Tipo de tarjeta]", "Tipo de tarjeta"),
        slicer((1064, 12, 192, 62), "Dispositivo[Tipo de dispositivo]", "Dispositivo"),
        *(
            card((24, 84 + 98 * i, 200, 90), name)
            for i, name in enumerate(
                ("Fraudes", "Tasa de fraude", "Importe defraudado", "Operaciones sospechosas")
            )
        ),
        visual(
            "clusteredBarChart",
            (236, 84, 330, 188),
            {"Category": ["Operaciones[Producto]"], "Y": ["Tasa de fraude"]},
            "Tasa de fraude por producto",
            objects=rate,
            sort=("Tasa de fraude", "Descending"),
        ),
        visual(
            "clusteredColumnChart",
            (578, 84, 330, 188),
            {"Category": ["Operaciones[Tramo de importe]"], "Y": ["Tasa de fraude"]},
            "Tasa de fraude por importe (USD)",
            objects=rate,
            sort=("Operaciones[Tramo de importe]", "Ascending"),
        ),
        visual(
            "clusteredBarChart",
            (920, 84, 336, 188),
            {"Category": ["Dispositivo[Tipo de dispositivo]"], "Y": ["Tasa de fraude"]},
            "Tasa de fraude por dispositivo",
            objects=rate,
            sort=("Tasa de fraude", "Descending"),
        ),
        visual(
            "lineChart",
            (236, 284, 502, 190),
            {"Category": ["Calendario[Semana]"], "Y": ["Tasa de fraude"]},
            "Tasa de fraude por semana",
            objects=_continuous(_axes("Semana", colors=[("Tasa de fraude", ORANGE)])),
        ),
        visual(
            "clusteredColumnChart",
            (750, 284, 506, 190),
            {"Category": ["Operaciones[Hora]"], "Y": ["Tasa de fraude"]},
            "Tasa de fraude por hora (reloj del dataset)",
            objects=_continuous(_axes("Hora", colors=[("Tasa de fraude", ORANGE)])),
        ),
        visual(
            "pivotTable",
            (24, 486, 714, 166),
            {
                "Rows": ["Operaciones[Producto]"],
                "Columns": ["Tarjeta[Tipo de tarjeta]"],
                "Values": ["Tasa de fraude"],
            },
            "Tasa de fraude por producto y tarjeta",
            objects=_table(9),
        ),
        visual(
            "clusteredBarChart",
            (750, 486, 506, 166),
            {"Category": ["Reglas[Patrón]"], "Y": ["Fraude según patrón"]},
            "Fraude en cada patrón sospechoso (no cambia con los filtros)",
            objects=_axes(labels=True, colors=[("Fraude según patrón", VIOLET)]),
            sort=("Fraude según patrón", "Descending"),
        ),
        text(
            (24, 660, 1232, 48),
            [
                (
                    "Una tasa alta en un grupo no significa que sus clientes sean fraudulentos. "
                    "Los códigos de producto no tienen significado publicado y "
                    "los días son relativos.",
                    9,
                    MUTED,
                    False,
                )
            ],
        ),
    ]


def _performance() -> list[JSON]:
    return [
        _header("Rendimiento del modelo", "Qué acierta, qué se le escapa y si cambia."),
        slicer((868, 12, 188, 62), "Periodo[Periodo]", "Periodo", "Prueba"),
        slicer((1064, 12, 192, 62), "Capacidad[Revisiones al día]", "Revisiones al día", 100),
        *(
            card((24 + 309 * i, 84, 300, 86), name)
            for i, name in enumerate(
                ("Precisión", "Tasa de detección", "PR-AUC", "Tasa de falsos positivos")
            )
        ),
        visual(
            "pivotTable",
            (24, 182, 420, 226),
            {
                "Rows": ["Matriz[Realidad]"],
                "Columns": ["Matriz[Decisión]"],
                "Values": ["Celda de la matriz"],
            },
            "Matriz de confusión (operaciones)",
            objects=_table(14)
            | {
                "subTotals": [
                    {
                        "properties": {
                            "rowSubtotals": _literal(False),
                            "columnSubtotals": _literal(False),
                        }
                    }
                ]
            },
        ),
        visual(
            "lineChart",
            (456, 182, 800, 226),
            {
                "Category": ["Umbrales[Umbral]"],
                "Y": ["Precisión según umbral", "Detección según umbral"],
            },
            "Qué pasa al cambiar el umbral de alerta (sin límite diario)",
            objects=_continuous(
                _axes(
                    "Probabilidad desde la que se avisa",
                    colors=[("Precisión según umbral", GREEN), ("Detección según umbral", BLUE)],
                )
            ),
        ),
        visual(
            "lineChart",
            (24, 420, 610, 232),
            {"Category": ["Semanas[Semana evaluada]"], "Y": ["PR-AUC semanal"]},
            "PR-AUC de cada semana (todos los periodos)",
            objects=_axes("Semana", labels=True, colors=[("PR-AUC semanal", BLUE)]),
        ),
        visual(
            "clusteredColumnChart",
            (646, 420, 610, 232),
            {"Category": ["Semanas[Semana evaluada]"], "Y": ["PSI semanal"]},
            "Cambio de las puntuaciones: PSI (aviso desde 0,1)",
            objects=_axes("Semana", labels=True, colors=[("PSI semanal", VIOLET)]),
        ),
        text(
            (24, 660, 1232, 48),
            [
                (
                    "Cada semana se evalúa con un modelo que solo conocía las "
                    "anteriores. Los periodos "
                    "de ajuste se usaron para elegir el modelo; el de prueba, no. La última "
                    "semana solo tiene un día.",
                    9,
                    MUTED,
                    False,
                )
            ],
        ),
    ]


def _investigation() -> list[JSON]:
    alert = _at_least_one("Alertas", "soloAlertas")
    return [
        _header("Investigación y operaciones", "Qué revisar primero y por qué. Periodo de prueba."),
        slicer((672, 12, 138, 62), "Capacidad[Revisiones al día]", "Revisiones al día", 100),
        slicer((818, 12, 138, 62), "Calendario[Día]", "Día"),
        slicer((964, 12, 138, 62), "Riesgo[Nivel de riesgo]", "Nivel de riesgo"),
        slicer((1110, 12, 146, 62), "Operaciones[Estado simulado]", "Estado simulado"),
        *(
            card((24 + 309 * i, 84, 300, 80), name)
            for i, name in enumerate(
                ("Alertas", "Fraudes detectados", "Falsas alarmas", "Importe defraudado detectado")
            )
        ),
        visual(
            "tableEx",
            (24, 176, 860, 476),
            {
                "Values": [
                    "Operaciones[Operación]",
                    "Calendario[Día]",
                    "Operaciones[Importe]",
                    "Operaciones[Probabilidad de fraude]",
                    "Riesgo[Nivel de riesgo]",
                    "Operaciones[Estado simulado]",
                    "Operaciones[Principales factores]",
                ]
            },
            "Operaciones con alerta. Pulsa una para ver sus factores",
            sort=("Operaciones[Probabilidad de fraude]", "Descending"),
            titles={"Operaciones[Probabilidad de fraude]": "Riesgo"},
            filters=[alert],
            objects=_table(9) | {"total": [{"properties": {"totals": _literal(False)}}]},
        ),
        visual(
            "clusteredBarChart",
            (896, 176, 360, 476),
            {"Category": ["Factores[Factor]"], "Y": ["Peso del factor"]},
            "Factores que más pesan (media)",
            objects=_axes(labels=True, colors=[("Peso del factor", BLUE)]),
            sort=("Peso del factor", "Descending"),
        ),
        text(
            (24, 660, 1232, 48),
            [
                (
                    "El estado de revisión es simulado: nadie ha investigado estas operaciones. "
                    "Los factores explican al modelo, no demuestran que haya "
                    "fraude. Los que muestran "
                    "un código (V, C, D...) son del proveedor y no tienen significado público.",
                    9,
                    MUTED,
                    False,
                )
            ],
        ),
    ]


PAGES = (
    ("resumen", "Resumen ejecutivo", _overview, None),
    ("analisis", "Análisis del fraude", _analysis, None),
    ("rendimiento", "Rendimiento del modelo", _performance, None),
    ("investigacion", "Investigación", _investigation, "Prueba"),
)


def _dump(content: JSON) -> str:
    return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


def files() -> dict[str, str]:
    """Return the content of every file of the report."""
    result = {
        "definition/version.json": _dump(
            {"$schema": f"{_SCHEMAS}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}
        ),
        "definition/report.json": _dump(
            {
                "$schema": f"{_SCHEMAS}/report/3.0.0/schema.json",
                "themeCollection": {
                    "customTheme": {
                        "name": "bankguard.json",
                        "reportVersionAtImport": {
                            "visual": "2.0.0",
                            "report": "3.0.0",
                            "page": "2.0.0",
                        },
                        "type": "RegisteredResources",
                    }
                },
                "resourcePackages": [
                    {
                        "name": "RegisteredResources",
                        "type": "RegisteredResources",
                        "items": [
                            {
                                "name": "bankguard.json",
                                "path": "bankguard.json",
                                "type": "CustomTheme",
                            }
                        ],
                    }
                ],
            }
        ),
        "definition/pages/pages.json": _dump(
            {
                "$schema": f"{_SCHEMAS}/pagesMetadata/1.0.0/schema.json",
                "pageOrder": [name for name, *_ in PAGES],
                "activePageName": PAGES[0][0],
            }
        ),
        "StaticResources/RegisteredResources/bankguard.json": _dump(THEME),
    }
    for page, title, build, period in PAGES:
        content: JSON = {
            "$schema": f"{_SCHEMAS}/page/2.0.0/schema.json",
            "name": page,
            "displayName": title,
            "displayOption": "FitToPage",
            "height": HEIGHT,
            "width": WIDTH,
            "objects": {
                "background": [{"properties": {"color": _color(PAGE), "transparency": _literal(0)}}]
            },
        }
        if period:
            content["filterConfig"] = {"filters": [_only("Periodo[Periodo]", period, "soloPrueba")]}
        result[f"definition/pages/{page}/page.json"] = _dump(content)
        for position, item in enumerate(build()):
            name = f"{page}_{position:02d}"
            item["position"] |= {"z": position, "tabOrder": position}
            result[f"definition/pages/{page}/visuals/{name}/visual.json"] = _dump(
                {"$schema": f"{_SCHEMAS}/visualContainer/2.0.0/schema.json", "name": name} | item
            )
    return result
