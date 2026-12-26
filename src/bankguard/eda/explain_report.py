"""Explanations, errors and limits of the final model, written as documents."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS, SECONDS_PER_DAY
from bankguard.data.ingest import MANIFEST
from bankguard.eda import figures
from bankguard.eda.baseline_report import MODEL_NAMES, _rounded
from bankguard.eda.markdown import number, percent, table
from bankguard.eda.selection_report import METHOD_NAMES, write
from bankguard.explain import errors, groups, stability
from bankguard.explain.contributions import (
    DESCRIPTIONS,
    GROUPS,
    Contributions,
    Explainer,
    interpretable,
    label,
    reasons,
    saved,
)
from bankguard.features.build import FEATURES_FILE
from bankguard.features.catalog import FEATURES, ORIGINS
from bankguard.features.preprocess import load_partition
from bankguard.models import metrics
from bankguard.models.evaluate import CAPACITY
from bankguard.models.final import load_model

SHOWN = 15
STEPS = 9
SAMPLE = 8000  # Transactions drawn in the summary plot.
ORIGIN_NAMES = {"basic": "Básica", "own": "Propia", "provider": "Proveedor"}
OUTCOME_NAMES = {
    "found": "Fraude detectado",
    "missed": "Fraude no detectado",
    "false_alarm": "Falsa alarma",
    "legitimate": "Legítima sin alerta",
}
EXAMPLES = {
    "found": "Fraude detectado con la probabilidad más alta",
    "false_alarm": "Falsa alarma con la probabilidad más alta",
    "missed": "Fraude no detectado con probabilidad mediana entre los no detectados",
}


def _value(value: float | str | None) -> str:
    if value is None:
        return "sin dato"
    if isinstance(value, str):
        return value
    return number(value, 0 if float(value).is_integer() else 2)


def _points(difference: float) -> str:
    """Write the difference between two percentages, which is not a percentage."""
    return f"{number(100 * difference, 1)} puntos"


def _pick(outcome: pd.Series, probability: metrics.Scores) -> dict[str, int]:
    """Choose the examples with a rule, not by hand."""
    result = {}
    for name in EXAMPLES:
        ranked = pd.Series(probability)[(outcome == name).to_numpy()].sort_values()
        if len(ranked):  # The most convincing, or the typical one of those not found.
            result[name] = int(ranked.index[len(ranked) // 2 if name == "missed" else -1])
    return result


def _shades(features: pd.DataFrame, names: list[str]) -> np.ndarray:
    """Return the position of each value among those of its feature, from 0 to 1."""
    columns = []
    for name in names:
        column = features[name]
        if column.dtype.kind not in "fiub":
            columns.append(np.full(len(column), np.nan))  # Categories have no order.
        else:
            columns.append(column.rank(pct=True).to_numpy(dtype=np.float64))
    return np.column_stack(columns)


def _waterfall(contributions: Contributions, row: int, features: pd.DataFrame) -> Any:  # noqa: ANN401
    chosen = reasons(contributions, row, features, STEPS)
    steps = [
        (f"{label(reason['feature'])} = {_value(reason['value'])}", reason["contribution"])
        for reason in chosen
    ]
    rest = float(contributions.values[row].sum()) - sum(value for _, value in steps)
    steps.append((f"Las otras {len(contributions.names) - STEPS} variables", rest))
    average = 1 / (1 + np.exp(-contributions.base))
    return figures.waterfall(
        steps, contributions.base, percent(average), percent(contributions.probability[row])
    )


def _group_table(rows: list[dict[str, Any]]) -> list[list[str]]:
    return [
        [
            row["group"],
            number(row["transactions"]),
            percent(row["fraud_rate"]),
            percent(row["mean_probability"]),
            percent(row["alert_rate"]),
            percent(row["false_positive_rate"]),
            f"{percent(row['recall'])} ({percent(row['recall_low'])} a "
            f"{percent(row['recall_high'])})"
            if row["comparable"]
            else "pocos fraudes",
        ]
        for row in rows
    ]


def report_markdown(facts: dict[str, Any]) -> str:
    """Write how the model decides and where it fails."""
    wrong, steady = facts["errors"], facts["stability"]
    importance = [
        [str(position), f"`{row['feature']}`", row["description"], row["group"],
         percent(row["share"])]
        for position, row in enumerate(facts["importance"], start=1)
    ]  # fmt: skip
    by_group = [
        [row["group"], ORIGIN_NAMES[row["origin"]], number(row["features"]), percent(row["share"])]
        for row in facts["groups"]
    ]
    outcome = [
        [
            OUTCOME_NAMES[name],
            number(wrong[name]["transactions"]),
            f"{number(wrong[name]['median_amount'])} USD",
            percent(wrong[name]["median_probability"]),
        ]
        for name in OUTCOME_NAMES
        if wrong[name]["transactions"]
    ]
    segments = [
        [band["group"], number(band["transactions"]), number(band["frauds"]),
         percent(band["recall"]), percent(band["precision"])]
        for band in facts["amounts"]
    ]  # fmt: skip
    examples = "\n\n".join(
        f"""### {EXAMPLES[name]}

Operación {facts["examples"][name]["transaction_id"]}, de
{number(facts["examples"][name]["amount"], 2)} USD. Probabilidad:
{percent(facts["examples"][name]["probability"])}.

![Cómo se llega a la predicción](../figures/explain/waterfall_{name}.png)"""
        for name in facts["examples"]
    )
    compared = "\n\n".join(
        f"""### {title}

{
            table(
                [
                    "Grupo",
                    "Operaciones",
                    "Fraude",
                    "Prob. media",
                    "Con alerta",
                    "Falsos positivos",
                    "Fraudes detectados (95 %)",
                ],
                _group_table(result["groups"]),
            )
        }"""
        for title, result in facts["fairness"].items()
    )
    variants = [
        [
            {"seed": "Otra semilla", "earlier": "Cuatro semanas menos"}[name],
            number(row["importance_correlation"], 2),
            percent(row["shared_top_features"]),
            percent(row["shared_reasons"]),
            percent(row["shared_groups"]),
            percent(row["same_main_group"]),
            percent(row["median_probability_change"]),
        ]
        for name, row in steady["variants"].items()
    ]
    weekly = ", ".join(number(value, 2) for value in steady["weeks"].values())
    return f"""# Explicabilidad y errores

> Generado con `uv run bankguard explain-report`. No editar a mano.

Todo se mide en la partición de prueba, con {CAPACITY} revisiones diarias. Las contribuciones son
valores SHAP: indican cuánto sube o baja el riesgo cada variable. **Explican qué hace el modelo, no
la causa del fraude.**

## Qué variables pesan más

Peso: parte del tamaño medio de las contribuciones.

![Resumen de las contribuciones](../figures/explain/summary.png)

{table(["", "Variable", "Significado", "Grupo", "Peso"], importance)}

Variables parecidas se reparten el mérito entre ellas, así que la suma por grupo es más fiable:

{table(["Grupo", "Origen", "Variables", "Peso"], by_group)}

Las variables sin significado publicado, del proveedor o anónimas, suman el
{percent(facts["opaque_share"])} del peso.

## Por qué se marca una operación concreta

Los ejemplos se eligen con una regla fija, no a mano. Se parte de la predicción media del modelo; en
naranja, lo que aumenta el riesgo y, en azul, lo que lo reduce.

{examples}

## Errores

{table(["Resultado", "Operaciones", "Importe mediano", "Probabilidad mediana"], outcome)}

- De los fraudes no detectados, {number(wrong["missed"]["below_median_risk"])} tienen un riesgo
  inferior al de la mitad de las operaciones: el modelo no ve nada raro en ellos.
- Otros {number(wrong["missed"]["found_with_double_capacity"])} se habrían encontrado con el doble
  de revisiones: solo faltó capacidad.

Contribución media de cada grupo de variables según el resultado:

![Contribuciones según el resultado](../figures/explain/errors.png)

{table(["Importe", "Operaciones", "Fraudes", "Detectados", "Precisión"], segments)}

## Diferencias entre grupos

El dataset **no tiene atributos protegidos**, así que esto no demuestra que el modelo sea justo con
las personas. Compara tipos de operación. Se agrupan los valores con menos de
{groups.MIN_TRANSACTIONS} operaciones, y la detección solo se compara con {
        groups.MIN_FRAUDS
    } fraudes o
más.

![Fraudes detectados en cada grupo](../figures/explain/groups.png)

{compared}

## Estabilidad de las explicaciones

El mismo modelo se entrena otra vez, con otra semilla y con cuatro semanas menos de datos. Las tres
primeras columnas comparan la importancia global y las cinco razones principales de cada alerta; las
dos siguientes, los grupos.

{
        table(
            [
                "Modelo",
                "Correlación de importancias",
                f"{stability.TOP_FEATURES} principales en común",
                f"{stability.TOP_REASONS} razones en común",
                f"{stability.TOP_GROUPS} grupos en común",
                "Mismo grupo principal",
                "Cambio mediano de probabilidad",
            ],
            variants,
        )
    }

Correlación entre la importancia de cada semana de prueba y la del periodo completo: {weekly}.
"""


def model_card(facts: dict[str, Any], tested: dict[str, Any]) -> str:
    """Write the summary of the model for whoever has to use or approve it."""
    choice, test, at = tested["choice"], tested["test"], facts["alerts"]
    gaps = [
        [title, _points(result["recall_gap"]), _points(result["false_positive_gap"])]
        for title, result in facts["fairness"].items()
    ]
    settings = [[f"`{name}`", number(value, 4) if isinstance(value, float) else number(value)]
                for name, value in tested["parameters"].items()]  # fmt: skip
    reliability = [
        [number(row["transactions"]), percent(row["predicted"]), percent(row["observed"])]
        for row in test["reliability"]
    ]
    top = test["reliability"][-1]
    return f"""# Model Card: BANKGUARD, probabilidad de fraude

> Generada con `uv run bankguard explain-report`. No editar a mano.

## Resumen

| | |
| --- | --- |
| Tipo | {MODEL_NAMES[choice["model"]]}, calibración {METHOD_NAMES[choice["calibration"]].lower()} |
| Salida | Probabilidad de que una operación sea fraude, de 0 a 1 |
| Entrada | {tested["features"]} variables de la operación y del historial anterior a ella |
| Entrenado con | {number(tested["learnt"]["transactions"])} operaciones, semanas {
        tested["learnt"]["weeks"][0]
    } a {tested["learnt"]["weeks"][1]} de IEEE-CIS |
| Quién la mantiene | El autor del repositorio, sin un equipo de validación independiente |
| Huella del modelo | `{tested["model_sha256"][:16]}` |
| Huella de los datos | `{tested["features_fingerprint"][:16]}` |
| Estado | Demostración educativa. No validado para uso real |

## Uso previsto

- **Para qué:** ordenar operaciones para que un analista revise primero las de mayor riesgo.
- **Quién decide:** siempre una persona. El modelo no bloquea operaciones.
- **Para qué no:** denegar servicios, evaluar la solvencia, juzgar a un cliente o actuar sin
  revisión. Tampoco para datos distintos de los de entrenamiento sin volver a validarlo.

## Datos

- **Origen:** IEEE-CIS Fraud Detection, público y anónimo. No contiene nombres ni direcciones
  completas.
- **Orden temporal:** el modelo aprende del pasado y se prueba con semanas posteriores, con una de
  separación. Ninguna variable usa operaciones futuras ni etiquetas de fraude anteriores.
- **Selección:** se conservan {tested["features"]} de {len(FEATURES)} variables, con reglas fijadas
  antes de la prueba. Ver el [análisis de variables](reports/feature_analysis.md).

## Rendimiento

Partición de prueba: semanas {tested["tested_weeks"][0]} a {tested["tested_weeks"][1]},
{number(test["transactions"])} operaciones y {number(test["frauds"])} fraudes que no influyeron en
ninguna decisión.

| Métrica | Valor |
| --- | --- |
| PR-AUC (intervalo 95 %) | {number(test["pr_auc"], 3)} ({number(test["low"], 3)} a {
        number(test["high"], 3)
    }) |
| PR-AUC de un orden al azar | {number(test["frauds"] / test["transactions"], 3)} |
| ROC-AUC | {number(test["roc_auc"], 3)} |
| Precisión con {CAPACITY} revisiones al día | {percent(at["precision"])} |
| Fraudes detectados con {CAPACITY} revisiones al día | {percent(at["recall"])} |
| Importe detectado con {CAPACITY} revisiones al día | {percent(at["amount_recall"])} |
| Falsos positivos con {CAPACITY} revisiones al día | {percent(at["false_positive_rate"])} |
| Probabilidad media predicha y tasa real | {percent(test["calibration"]["mean_predicted"])} y {
        percent(test["calibration"]["mean_observed"])
    } |

## Qué significa la probabilidad

Operaciones de la prueba, ordenadas por la probabilidad que da el modelo:

{table(["Operaciones", "Predicho", "Fraude real"], reliability)}

La media es correcta, pero **las probabilidades más altas están infladas**: donde el modelo dice
de media un {percent(top["predicted"])}, el fraude real es del {percent(top["observed"])}. Un
«100 %» en pantalla es un redondeo, no una certeza. No afecta al orden de las revisiones, pero sí a
un cálculo de dinero en ese tramo. No se ha corregido porque se vio en la prueba, y ajustarlo con
ella la invalidaría.

## Diferencias entre grupos

Distancia entre el grupo mejor y el peor, solo entre los que tienen fraudes suficientes. No hay
atributos protegidos en los datos: **la equidad entre personas no se puede evaluar.**

{table(["Comparación", "Fraudes detectados", "Falsos positivos"], gaps)}

## Limitaciones

- El {
        percent(facts["opaque_share"])
    } del peso de las decisiones procede de variables cuyo significado
  no publica el proveedor. Se pueden medir, pero no auditar.
- Los datos son de una sola empresa de pagos en línea, de unos seis meses, y no indican país ni año.
- Con {CAPACITY} revisiones diarias se escapa el {
        percent(1 - at["recall"])
    } de los fraudes. El modelo no
  sustituye a otros controles.
- Detecta peor el fraude sin datos del dispositivo y el del producto W.
- Las etiquetas pueden tener errores y no se sabe cuándo se confirmó cada fraude.
- El cliente es una aproximación: el dataset no lo identifica.
- El fraude cambia. El rendimiento debe vigilarse y el modelo, reentrenarse.

## Vigilancia y vuelta atrás

- `bankguard monitor` compara los datos y las predicciones nuevas con los de un periodo de
  referencia. Ver la [vigilancia](reports/monitoring.md).
- El rendimiento solo se juzga con etiquetas suficientes. Sin ellas, la respuesta es «no se puede
  saber».
- `bankguard models` muestra las versiones guardadas y `bankguard activate-model` activa otra.
- Si el modelo se para, quedan las reglas del almacén, que no dependen de él.

## Ajustes

{table(["Ajuste", "Valor"], settings)}

Más detalle en [Explicabilidad y errores](reports/explainability.md), [Modelo
final](reports/final_model.md) y [Gobernanza](governance.md).
"""


def build_report(settings: Settings) -> list[Path]:
    """Explain the final model and return the files written.

    Raises:
        DataError: If its published evaluation is of another model.
    """
    directory = settings.artifacts_dir / "final"
    model, manifest = load_model(directory)
    path = settings.processed_dir / IEEE_CIS.name / FEATURES_FILE
    findings = settings.project_root / "docs" / "reports" / "final_findings.json"
    current = json.loads((path.parent / MANIFEST).read_text(encoding="utf-8"))
    tested = json.loads(findings.read_text(encoding="utf-8")) if findings.is_file() else {}
    if (tested.get("model_sha256"), manifest["features_fingerprint"]) != (
        manifest["model_sha256"],
        current["content_fingerprint"],
    ):
        raise DataError("The final model is not current. Run: bankguard train-final")

    features, labels, metadata = load_partition(path, "test", model.selection)
    is_fraud = labels.to_numpy() == 1
    amount = features["amount"].to_numpy(dtype=np.float64)
    day = (metadata["event_second"] // SECONDS_PER_DAY).to_numpy()
    probability = model.probability(features)
    alert = metrics.daily_alerts(day, probability, CAPACITY)
    outcome = errors.outcomes(is_fraud, alert)

    directory = settings.artifacts_dir / "explain"
    contributions = saved(model, manifest["model_sha256"], features, directory)
    importance = contributions.importance()
    share = importance / importance.sum()
    by_group = share.groupby(GROUPS).sum().sort_values(ascending=False)
    sizes = pd.Series(contributions.names).map(GROUPS).value_counts()
    variants = stability.retrained(
        model,
        manifest["model_sha256"],
        path,
        settings.project_root,
        directory,
        manifest["seed"],
    )
    alerted = features[alert]
    reference = Contributions(contributions.values[alert], contributions.base, contributions.names)
    compared = {
        title: groups.compare(groups.group_labels(features[name]), is_fraud, alert, probability)
        for name, title in groups.COMPARED.items()
        if name in features
    }
    examples = _pick(outcome, probability)
    facts: dict[str, Any] = _rounded(
        {
            "model_sha256": manifest["model_sha256"],
            "importance": [
                {
                    "feature": name,
                    "description": DESCRIPTIONS[str(name)],
                    "group": GROUPS[str(name)],
                    "share": value,
                }
                for name, value in share.head(SHOWN).items()
            ],
            "groups": [
                {"group": name, "origin": ORIGINS[str(name)], "features": int(sizes[name]),
                 "share": value}
                for name, value in by_group.items()
            ],
            "opaque_share": float(share[[not interpretable(str(n)) for n in share.index]].sum()),
            "alerts": metrics.at_alerts(is_fraud, alert)
            | {"amount_recall": amount[alert & is_fraud].sum() / amount[is_fraud].sum()},
            "errors": errors.describe(
                is_fraud,
                alert,
                metrics.daily_alerts(day, probability, 2 * CAPACITY),
                amount,
                probability,
            ),
            "amounts": sorted(
                groups.compare(errors.amount_bands(amount), is_fraud, alert, probability)["groups"],
                key=lambda row: [name for _, name in errors.AMOUNTS].index(row["group"]),
            ),
            "fairness": compared,
            "stability": {
                "variants": {
                    name: stability.compare(reference, Explainer(other).explain(alerted))
                    for name, other in variants.items()
                },
                "weeks": stability.over_time(contributions, metadata["event_second"]
                                             // (7 * SECONDS_PER_DAY)),
            },
            "examples": {
                name: {
                    "transaction_id": int(metadata["TransactionID"].iloc[row]),
                    "amount": amount[row],
                    "probability": probability[row],
                    "reasons": reasons(contributions, row, features),
                }
                for name, row in examples.items()
            },
        }
    )  # fmt: skip

    top = [str(name) for name in importance.head(SHOWN).index]
    chosen = np.sort(
        np.random.default_rng(manifest["seed"]).choice(
            len(features), min(SAMPLE, len(features)), replace=False
        )
    )
    columns = [contributions.names.index(name) for name in top]
    average = errors.average_reasons(contributions, outcome)
    main_groups = average.abs().max(axis=1).sort_values(ascending=False).index[:10]
    overall = metrics.at_alerts(is_fraud, alert)["recall"]
    drawn = {
        "summary": figures.beeswarm(
            contributions.values[np.ix_(chosen, columns)],
            _shades(features, top)[chosen],
            [label(name) for name in top],
        ),
        "errors": figures.contribution_bars(
            {
                OUTCOME_NAMES[name]: average.loc[main_groups, name]
                for name in errors.OUTCOMES[:3]
                if name in average
            }
        ),
        "groups": figures.detection_by_group(
            {
                title: [row for row in result["groups"] if row["comparable"]]
                for title, result in compared.items()
            },
            overall,
        ),
        **{
            f"waterfall_{name}": _waterfall(contributions, row, features)
            for name, row in examples.items()
        },
    }
    texts = {
        "explainability.md": report_markdown(facts),
        "explain_findings.json": json.dumps(facts, indent=2, ensure_ascii=False) + "\n",
        "../MODEL_CARD.md": model_card(facts, tested),
    }
    return [path.resolve() for path in write(settings, texts, drawn, folder="explain")]
