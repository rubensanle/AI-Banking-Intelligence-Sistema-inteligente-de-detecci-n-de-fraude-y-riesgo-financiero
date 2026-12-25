"""Evaluation of the reference models, written as a document with its figures."""

import json
from pathlib import Path
from typing import Any

from sklearn.metrics import precision_recall_curve

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.ingest import MANIFEST
from bankguard.data.store import open_store
from bankguard.eda import figures
from bankguard.eda.markdown import number, percent, table
from bankguard.features.build import FEATURES_FILE
from bankguard.models import evaluate
from bankguard.models.baselines import MODELS, PREDICTIONS_FILE
from bankguard.models.rules import rule_alerts
from bankguard.models.validation import FOLDS, VALIDATION

MODEL_NAMES = {
    "logistic": "Regresión logística",
    "random_forest": "Random Forest",
    "lightgbm": "LightGBM",
    "xgboost": "XGBoost",
}
_IMBALANCE_NAMES = {
    "none": "Sin tratar",
    "weights": "Pesos",
    "undersampling": "Submuestreo",
}


def _rounded(facts: dict[str, Any]) -> dict[str, Any]:
    """Round every number, so that the file only changes if the results do."""
    result: dict[str, Any] = json.loads(
        json.dumps(facts), parse_float=lambda text: round(float(text), 4)
    )
    return result


def _span(low: float, high: float) -> str:
    return f"{number(low, 3)} a {number(high, 3)}"


def _alert_cells(measured: dict[str, Any]) -> list[str]:
    return [
        number(measured["alerts"]),
        percent(measured["precision"]),
        percent(measured["recall"]),
        percent(measured["amount_recall"]),
        percent(measured["false_positive_rate"]),
    ]


def report_markdown(facts: dict[str, Any]) -> str:
    """Write the comparison of the models."""
    models, decided, variants = facts["models"], facts["decisions"], facts["variants"]
    studied = facts["errors"]
    folds = [
        [
            "Validación" if fold.name == VALIDATION else f"Periodo {position}",
            f"0-{fold.last_learnt}",
            f"{fold.first_judged}-{fold.last_judged}",
            number(facts["folds"][fold.name]["transactions"]),
            percent(facts["folds"][fold.name]["fraud_rate"]),
        ]
        for position, fold in enumerate(FOLDS, start=1)
    ]
    comparison = [
        [
            MODEL_NAMES[name],
            *(number(models[name]["folds"][fold.name]["pr_auc"], 3) for fold in FOLDS),
            _span(models[name]["pr_auc_low"], models[name]["pr_auc_high"]),
            number(models[name]["folds"][VALIDATION]["roc_auc"], 3),
        ]
        for name in MODELS
    ]
    gains = [
        [
            f"{MODEL_NAMES[name]} frente a {MODEL_NAMES[reference]}",
            _span(models[name]["gain_low"], models[name]["gain_high"]),
        ]
        for name, reference in evaluate.COMPARED_WITH.items()
    ]
    capacity = [
        [MODEL_NAMES[name], capacity, percent(cell["precision"]), percent(cell["recall"]),
         percent(cell["amount_recall"])]
        for name in MODELS
        for capacity, cell in decided["capacity"][name].items()
    ]  # fmt: skip
    threshold = [
        [
            MODEL_NAMES[name],
            number(cell["value"], 3),
            *_alert_cells(cell),
            number(cell["f1"], 3),
        ]
        for name, cell in decided["threshold"].items()
    ]
    against_rules = [
        ["Reglas de la FASE 2", *_alert_cells(decided["rules"])],
        *(
            [MODEL_NAMES[name], *_alert_cells(cell)]
            for name, cell in decided["as_many_as_rules"].items()
        ),
    ]
    imbalance = [
        [
            MODEL_NAMES[row["model"]],
            _IMBALANCE_NAMES[row["imbalance"]],
            number(row["pr_auc"][VALIDATION], 3),
            "" if row["imbalance"] == "none" else _span(row["gain_low"], row["gain_high"]),
            percent(row["mean_score"]),
            number(row["at_half"]["alerts"]),
            percent(row["at_half"]["precision"]),
            percent(row["at_half"]["recall"]),
        ]
        for row in sorted(
            (row for row in variants.values() if not row["full_history"]),
            key=lambda row: (list(MODELS).index(row["model"]), row["imbalance"] != "none"),
        )
    ]
    history = [
        [
            MODEL_NAMES[row["model"]],
            *(
                f"{number(models[row['model']]['folds'][fold]['pr_auc'], 3)} → {number(value, 3)}"
                for fold, value in row["pr_auc"].items()
            ),
            _span(row["gain_low"], row["gain_high"]),
        ]
        for row in variants.values()
        if row["full_history"]
    ]
    segments = [
        [title, row["segment"], number(row["transactions"]), number(row["frauds"]),
         number(row["alerts"]), percent(row["precision"]) if row["alerts"] else "",
         percent(row["recall"]) if row["frauds"] else ""]
        for title, rows in studied["segments"].items()
        for row in rows
    ]  # fmt: skip
    agreement = [
        [count, number(value)] for count, value in studied["frauds_found_by_models"].items()
    ]
    alert_header = ["Alertas", "Precisión", "Fraudes", "Importe", "Falsos positivos"]
    return f"""# Modelos de referencia

> Generado con `uv run bankguard baseline-report`. No editar a mano.

Cuatro modelos con ajustes fijos, sin optimizar. La partición de prueba no se ha abierto: se reserva
para evaluar una sola vez el modelo final.

## Cómo se valida

Cada modelo aprende con el pasado y se juzga con las tres semanas siguientes, dejando una de
separación.

{table(["Periodo", "Aprende (semanas)", "Se juzga", "Operaciones", "Fraude"], folds)}

La selección de variables usó las semanas 5 a 17, así que los tres primeros periodos pueden ser algo
optimistas. Validación no intervino en ella.

## Comparación

PR-AUC en cada periodo. El intervalo y el ROC-AUC son de validación. Un orden al azar tendría una
PR-AUC igual a la tasa de fraude.

{table(["Modelo", "1", "2", "3", "Validación", "Intervalo 95 %", "ROC-AUC"], comparison)}

![Precisión y fraudes detectados](../figures/models/precision_recall.png)

Diferencia de PR-AUC en validación. Si el intervalo incluye el cero, no se distingue del azar:

{table(["Comparación", "Intervalo 95 %"], gains)}

Los intervalos remuestrean días completos. No recogen la variación entre entrenamientos.

## Capacidad de revisión

Precision@K y Recall@K: el equipo revisa cada día las K operaciones con mayor puntuación. La
capacidad es un supuesto.

{table(["Modelo", "K", "Precision@K", "Recall@K", "Importe detectado"], capacity)}

![Matrices de confusión con {evaluate.CAPACITY} alertas diarias](../figures/models/confusion.png)

## Con un umbral fijo

El umbral es el de mejor F1 en el periodo 3 y se aplica sin cambios a validación.

{table(["Modelo", "Umbral", *alert_header, "F1"], threshold)}

## Frente a las reglas

Cada modelo genera tantas alertas como las reglas en el mismo periodo.

{table(["Sistema", *alert_header], against_rules)}

## Efecto del desbalanceo

*Pesos*: los fraudes pesan en conjunto lo mismo que las operaciones legítimas. *Submuestreo*: cinco
legítimas por cada fraude. La diferencia es de PR-AUC respecto al mismo modelo sin tratar. La tasa
real de fraude en validación es del {percent(facts["folds"][VALIDATION]["fraud_rate"])}.

{
        table(
            [
                "Modelo",
                "Tratamiento",
                "PR-AUC",
                "Diferencia",
                "Puntuación media",
                "Alertas con umbral 0,5",
                "Precisión",
                "Fraudes",
            ],
            imbalance,
        )
    }

## Primeros 30 días

PR-AUC con todas las operaciones y sin las que tienen el historial incompleto. La diferencia es la
de validación.

{table(["Modelo", "Periodo 2", "Periodo 3", "Validación", "Diferencia"], history)}

## Errores

Modelo estudiado: {MODEL_NAMES[studied["model"]]}, el mejor en los periodos anteriores a validación,
con {studied["capacity"]} alertas diarias.

{
        table(
            ["Grupo", "Valor", "Operaciones", "Fraudes", "Alertas", "Precisión", "Detectados"],
            segments,
        )
    }

![Fraudes detectados en cada grupo](../figures/models/errors.png)

- Fraudes no detectados: {number(studied["missed"])}. De ellos,
  {number(studied["missed_below_median_score"])} tienen una puntuación inferior a la mediana.
- Hay días con más fraudes que revisiones: ni un orden perfecto pasaría del
  {percent(studied["daily_recall_limit"])} de los fraudes.
- Falsas alarmas: {number(studied["false_alarms"])}. De ellas,
  {number(studied["false_alarms_of_clients_with_fraud"])} son de clientes aproximados con algún
  fraude etiquetado.

Fraudes según cuántos de los cuatro modelos los detectan:

{table(["Modelos", "Fraudes"], agreement)}
"""


def build_report(settings: Settings) -> list[Path]:
    """Evaluate the predictions already calculated, and return the files written.

    Raises:
        DataError: If the models have not been trained, or were trained with other features.
    """
    directory = settings.artifacts_dir / "baselines"
    processed = settings.processed_dir / IEEE_CIS.name
    if not (directory / MANIFEST).is_file():
        raise DataError("The reference models are not trained. Run: bankguard train-baselines")
    trained = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    current = json.loads((processed / MANIFEST).read_text(encoding="utf-8"))
    if trained["features_fingerprint"] != current["content_fingerprint"]:
        raise DataError("The features have changed. Run: bankguard train-baselines")

    path = processed / FEATURES_FILE
    with open_store(IEEE_CIS, settings.interim_dir / IEEE_CIS.name) as store:
        rules = rule_alerts(store)
    judged = evaluate.judged_transactions(path, directory / PREDICTIONS_FILE, rules)
    models = evaluate.compare_models(judged, trained["seed"])
    facts: dict[str, Any] = _rounded(
        {
            "features_fingerprint": trained["features_fingerprint"],
            "features": trained["features"],
            "folds": {
                name: {
                    "transactions": len(rows),
                    "frauds": int(rows["is_fraud"].sum()),
                    "fraud_rate": float(rows["is_fraud"].mean()),
                    "days": int(rows["day"].nunique()),
                }
                for name, rows in judged.groupby("fold")
            },
            "models": models,
            "decisions": evaluate.decisions(judged),
            "variants": evaluate.variants(judged, trained["seed"]),
            "errors": evaluate.errors(judged, path, evaluate.strongest(models)),
        }
    )

    validation = judged[judged["fold"] == VALIDATION]
    is_fraud = validation["is_fraud"].to_numpy()
    curves = {
        MODEL_NAMES[name]: precision_recall_curve(is_fraud, validation[name])[:2] for name in MODELS
    }
    decided = facts["decisions"]
    at_capacity = {
        MODEL_NAMES[name]: decided["capacity"][name][str(evaluate.CAPACITY)] for name in MODELS
    }
    drawn = {
        "precision_recall": figures.precision_recall(
            curves, (decided["rules"]["recall"], decided["rules"]["precision"])
        ),
        "confusion": figures.confusion_matrices(at_capacity),
        "errors": figures.detected_by_segment(facts["errors"]["segments"]),
    }

    docs = settings.project_root / "docs"
    figures_dir, reports_dir = docs / "figures" / "models", docs / "reports"
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, figure in drawn.items():
        written.append(figures_dir / f"{name}.png")
        figure.savefig(written[-1], dpi=170, metadata={"Software": None})
    texts = {
        "baseline_models.md": report_markdown(facts),
        "baseline_findings.json": json.dumps(facts, indent=2, ensure_ascii=False) + "\n",
    }
    for name, text in texts.items():
        written.append(reports_dir / name)
        written[-1].write_text(text, encoding="utf-8", newline="\n")
    return written
