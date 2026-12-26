"""State of the model in use, written as a document."""

import json
from pathlib import Path
from typing import Any

from bankguard.core.config import Settings
from bankguard.eda import figures
from bankguard.eda.baseline_report import _rounded
from bankguard.eda.markdown import number, percent, table
from bankguard.eda.selection_report import write
from bankguard.explain.contributions import DESCRIPTIONS, label
from bankguard.monitoring.evaluate import evaluate, record
from bankguard.monitoring.limits import Level, worst

LEVEL_NAMES = {
    Level.UNKNOWN: "No se puede saber",
    Level.NORMAL: "Normal",
    Level.WARNING: "Aviso",
    Level.STOP: "Parada y revisión",
}
SHOWN = 12


def _weeks(block: dict[str, Any]) -> str:
    return f"{block['weeks'][0]} a {block['weeks'][1]}"


def _columns(names: list[str]) -> str:
    shown = ", ".join(f"`{name}`" for name in names[:4])
    return shown if len(names) <= 4 else f"{shown} y {len(names) - 4} más"


def conclusion(block: dict[str, Any]) -> str:
    """Say what the last block allows to affirm, and no more."""
    data, prediction, quality = (
        Level(block[name]["level"]) for name in ("data", "prediction", "performance")
    )
    alarms = [
        name
        for name, found in (("los datos", data), ("las predicciones", prediction))
        if found in (Level.WARNING, Level.STOP)
    ]
    moved = f"Hay avisos en {' y en '.join(alarms)}." if alarms else "No hay avisos de deriva."
    if quality is Level.UNKNOWN:
        return (
            f"{moved} Sin etiquetas suficientes, **no se puede afirmar que el modelo haya "
            "empeorado ni que siga igual**."
        )
    if block["performance"]["degraded"]:
        return (
            f"{moved} **El modelo ha empeorado**: ni el mejor extremo de su intervalo alcanza "
            "el peor de la referencia."
        )
    return f"{moved} Las etiquetas no demuestran que el modelo haya empeorado."


def _summary(blocks: list[dict[str, Any]]) -> str:
    signals = ("data", "prediction", "performance")
    rows = [
        [
            _weeks(block),
            number(block["transactions"]),
            *(LEVEL_NAMES[Level(block[name]["level"])] for name in signals),
        ]
        for block in blocks
    ]
    return table(["Semanas", "Operaciones", "Datos", "Predicciones", "Rendimiento"], rows)


def _moved(blocks: list[dict[str, Any]], limits: dict[str, Any]) -> str:
    rows = [
        [
            _weeks(block),
            str(block["data"]["over_warning"]),
            str(block["data"]["over_stop"]),
            str(block["data"]["over_stop_same_mix"]),
            _columns(block["data"]["important_over_warning"]) or "Ninguna",
        ]
        for block in blocks
    ]
    warning, stop = (number(limits[name], 2) for name in ("psi_warning", "psi_stop"))
    header = [
        "Semanas",
        f"PSI desde {warning}",
        f"PSI desde {stop}",
        f"Desde {stop} con la misma mezcla",
        "Entre las de más peso",
    ]
    return table(header, rows)


def _top(data: dict[str, Any]) -> str:
    rows = [
        [
            f"`{name}`",
            DESCRIPTIONS.get(name, ""),
            number(value, 2),
            number(data["psi_same_mix"][name], 2),
            " y ".join(percent(share) for share in data["missing"][name]),
        ]
        for name, value in list(data["psi"].items())[:SHOWN]
    ]
    header = ["Variable", "Qué es", "PSI", "Con la misma mezcla", "Ausentes en la prueba y ahora"]
    return table(header, rows)


def _mixes(tested: dict[str, Any], last: dict[str, Any]) -> str:
    names = sorted(last["data"]["products"])
    mixes = {
        f"{_weeks(tested)} (prueba)": tested["data"]["products"],
        _weeks(last): last["data"]["products"],
        "52 semanas antes": last["data"].get("products_year_before"),
    }
    rows = [
        [title, *(percent(mix.get(name, 0)) for name in names)]
        for title, mix in mixes.items()
        if mix
    ]
    return table(["Semanas", *(f"`{name}`" for name in names)], rows)


def _incidents(facts: dict[str, Any]) -> str:
    found = facts["earlier_incidents"] + [
        incident for block in facts["blocks"] for incident in block["data"]["incidents"]
    ]
    if not found:
        return "No se ha encontrado ninguna."
    rows = [
        [
            str(incident["day"]),
            percent(incident["share"]),
            _columns(incident["columns"]),
            LEVEL_NAMES[Level(incident["level"])],
        ]
        for incident in found
    ]
    return table(["Día", "Operaciones sin el dato", "Columnas", "Nivel de ese día"], rows)


def _predictions(blocks: list[dict[str, Any]]) -> str:
    rows = [
        [
            _weeks(block),
            number(block["prediction"]["psi"], 3),
            number(max(week["psi"] for week in block["prediction"]["weeks"]), 3),
            percent(block["prediction"]["mean"]),
        ]
        for block in blocks
    ]
    return table(["Semanas", "PSI", "PSI de la peor semana", "Probabilidad media"], rows)


def _performance(blocks: list[dict[str, Any]]) -> str:
    rows = []
    for block in blocks:
        found = block["performance"]["measured"]
        if found:
            interval = f"{number(found['low'], 3)} a {number(found['high'], 3)}"
            rows.append(
                [
                    _weeks(block),
                    f"{number(found['pr_auc'], 3)} ({interval})",
                    percent(found["precision"]),
                    f"{percent(found['predicted'])} y {percent(found['observed'])}",
                    LEVEL_NAMES[Level(block["performance"]["level"])],
                ]
            )
    if not rows:
        return "No hay etiquetas suficientes en ningún periodo."
    header = [
        "Semanas",
        "PR-AUC (intervalo del 95 %)",
        "Precisión",
        "Fraude previsto y real",
        "Nivel",
    ]
    return table(header, rows)


def report_markdown(facts: dict[str, Any]) -> str:
    """Write the evaluation of every block."""
    limits, blocks, reference = facts["limits"], facts["blocks"], facts["reference"]
    tested, last = blocks[0], blocks[-1]
    unlabelled = number(
        sum(block["transactions"] for block in blocks if not block["performance"]["measured"])
    )
    labelled = f"{number(100 * limits['minimum_labelled'])} %"
    points = [number(100 * limits[f"precision_{name}"]) for name in ("warning", "stop")]
    apart = [f"{number(100 * limits[f'calibration_{name}'])} %" for name in ("warning", "stop")]
    low, floor = number(reference["low"], 3), number(facts["floor"], 3)
    jump = f"{number(100 * limits['missing_jump'])} %"
    warning, stop = (number(limits[name], 2) for name in ("psi_warning", "psi_stop"))
    return f"""# Vigilancia del modelo

> Generado con `uv run bankguard monitor`. No editar a mano.

**Conclusión, semanas {_weeks(last)}.** {conclusion(last)}

## Tres preguntas distintas

| Pregunta | Nombre | ¿Necesita etiquetas? |
| --- | --- | --- |
| ¿Han cambiado los datos que recibe el modelo? | *Data drift* | No |
| ¿Han cambiado sus predicciones? | *Prediction drift* | No |
| ¿Acierta menos que antes? | Degradación del rendimiento | **Sí** |

Las dos primeras avisan pronto, pero no demuestran la tercera. En estos datos hay {unlabelled}
operaciones posteriores a la prueba sin etiqueta. Es lo habitual en un banco: el fraude se confirma
semanas después.

## Resumen

{_summary(blocks)}

Las semanas {_weeks(tested)} son la prueba de la FASE 5 y se comparan con validación. Las siguientes
se comparan con la prueba, el último periodo en el que se sabe cómo funciona el modelo.

## Datos

El PSI mide cuánto cambia el reparto de una variable. Los ausentes cuentan como un grupo más. Hay
aviso si alguna de las {limits["important_features"]} variables con más peso llega a {warning}. Es
solo un aviso: que cambien los datos no obliga a parar un modelo cuyas predicciones no se mueven.

{_moved(blocks, limits)}

El modelo usa {last["data"]["features"]} variables. En las semanas {_weeks(last)}, las que más
cambian son:

![Variables que más han cambiado](../figures/monitoring/features.png)

{_top(last["data"])}

### Por qué cambian

Vender otros productos mueve casi todas las variables. Esta es la parte de cada código de producto:

{_mixes(tested, last)}

- **Temporada.** Si la mezcla de hace 52 semanas se parece a la actual, el cambio puede repetirse
  cada año. Con un solo año de datos no se puede confirmar.
- **Otra causa.** «Con la misma mezcla» repite la comparación como si en la prueba se hubieran
  vendido los productos en la proporción actual. Lo que sigue siendo alto no se debe a la mezcla. La
  última columna de la tabla anterior dice si el dato ha empezado o dejado de llegar vacío.

### Columnas ausentes de golpe

Una media de cuatro semanas escondería un fallo de un día. Esta regla busca columnas que casi
siempre llegan completas y que un día faltan en más del {jump} de las operaciones.

{_incidents(facts)}

## Predicciones

Hay aviso desde un PSI de {warning} y parada desde {stop}.

{_predictions(blocks)}

![PSI y probabilidad media de cada semana](../figures/monitoring/predictions.png)

La probabilidad media en la prueba fue del {percent(reference["predicted"])}. Un valor
distinto puede deberse a que haya más o menos fraude, o a que el modelo se equivoque: sin etiquetas
no se distingue.

## Rendimiento

{_performance(blocks)}

Para opinar se exige la etiqueta del {labelled} de las operaciones y al menos
{limits["minimum_frauds"]} fraudes. Las primeras etiquetas en llegar no representan al resto, porque
se investigan antes las operaciones más sospechosas.

| Señal | Aviso | Parada |
| --- | --- | --- |
| PR-AUC | Menos de {low} | Menos de {floor}, la de una regresión logística |
| Precisión con 100 revisiones al día | Cae {points[0]} puntos | Cae {points[1]} puntos |
| Fraude previsto y real | Se separan un {apart[0]} | Se separan un {apart[1]} |

## Qué hacer

| Situación | Acción |
| --- | --- |
| Columnas ausentes | Avisar a quien suministra los datos y revisar las operaciones de ese día |
| Aviso en los datos | Buscar la causa y etiquetar cuanto antes una muestra al azar |
| Aviso en las predicciones | Lo anterior, y revisar el umbral y la capacidad de revisión |
| Rendimiento peor, demostrado | Entrenar otra versión y compararla en el mismo periodo |
| Parada | Volver a la versión anterior, o a las reglas, mientras se investiga |

## Límites de este análisis

- Los umbrales son una propuesta. El de las columnas ausentes se ajustó mirando estos mismos datos.
- El PSI mira cada variable por separado: no ve cambios en sus combinaciones.
- La prueba no es vigilancia real, porque ese periodo ya se conocía.
- Entre la prueba y los datos nuevos hay un mes sin operaciones, que altera las variables
  de historial.
"""


def build_report(settings: Settings) -> tuple[list[Path], Level, dict[str, Any]]:
    """Evaluate the model in use.

    Returns:
        The files written, the level of the last block and the whole evaluation.

    Raises:
        DataError: If the model is not current.
        ConfigurationError: If the limits are not valid.
    """
    facts = _rounded(evaluate(settings))
    record(settings, facts)
    blocks = facts["blocks"]
    weeks = [week for block in blocks for week in block["prediction"]["weeks"]]
    last = blocks[-1]["data"]["psi"]
    drawn = {
        "predictions": figures.prediction_weeks(
            [week["week"] for week in weeks],
            [week["psi"] for week in weeks],
            [week["mean"] for week in weeks],
            facts["reference"]["predicted"],
            facts["limits"]["psi_warning"],
        ),
        "features": figures.moved_features(
            {label(name): value for name, value in list(last.items())[:SHOWN]},
            facts["limits"]["psi_warning"],
            facts["limits"]["psi_stop"],
        ),
    }
    for block in blocks:  # The history keeps every feature; the document, the ones that matter.
        shown = list(block["data"]["psi"])[:SHOWN]
        for name in ("psi", "psi_same_mix", "missing"):
            block["data"][name] = {feature: block["data"][name][feature] for feature in shown}
    findings = json.dumps(facts, ensure_ascii=False, indent=1) + "\n"
    texts = {"monitoring.md": report_markdown(facts), "monitoring_findings.json": findings}
    level = worst(*(Level(blocks[-1][n]["level"]) for n in ("data", "prediction", "performance")))
    return write(settings, texts, drawn, "monitoring"), level, facts
