"""Result of the final model in the reserved period, written as a document."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.ingest import MANIFEST
from bankguard.data.store import open_store
from bankguard.eda import figures
from bankguard.eda.baseline_report import MODEL_NAMES, _rounded
from bankguard.eda.markdown import number, percent, table
from bankguard.eda.selection_report import (
    METHOD_NAMES,
    STRATEGY_NAMES,
    capacities_table,
    policies_table,
    scenarios_table,
    thresholds_table,
    without_review,
    write,
)
from bankguard.features.build import FEATURES_FILE
from bankguard.models import metrics, selection
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.calibration import Calibrator
from bankguard.models.economics import BASE, Economics
from bankguard.models.evaluate import CAPACITY
from bankguard.models.rules import rule_alerts
from bankguard.models.validation import FOLDS, VALIDATION


def report_markdown(facts: dict[str, Any]) -> str:
    """Write the final evaluation."""
    choice, learnt = facts["choice"], facts["learnt"]
    periods = [("Validación", facts["validation"]), ("Prueba", facts["test"])]
    ordering = [
        [
            name,
            number(period["transactions"]),
            percent(period["frauds"] / period["transactions"]),
            number(period["pr_auc"], 3),
            f"{number(period['low'], 3)} a {number(period['high'], 3)}",
            number(period["roc_auc"], 3),
        ]
        for name, period in periods
    ]
    probabilities = [
        [
            name,
            number(quality["brier"], 4),
            number(quality["log_loss"], 4),
            percent(quality["calibration_error"]),
            percent(quality["mean_predicted"]),
            percent(quality["mean_observed"]),
        ]
        for name, period in periods
        for quality in [period["calibration"]]
    ]
    capacity = {row["capacity"]: row for row in facts["capacities"]}[CAPACITY]
    rules, same = facts["rules"], facts["as_many_as_rules"]
    return f"""# Modelo final

> Generado con `uv run bankguard train-final`. No editar a mano.

La elección está en `configs/final_model.json` y se tomó con los datos de
[Selección del modelo final](model_selection.md), antes de abrir la partición de prueba.

## Qué se ha entrenado

- **Modelo:** {MODEL_NAMES[choice["model"]]} con los ajustes de `configs/tuned_parameters.json`.
- **Aprende de:** {STRATEGY_NAMES[choice["strategy"]].lower()}, semanas {learnt["weeks"][0]} a
  {learnt["weeks"][1]}: {number(learnt["transactions"])} operaciones y {number(learnt["frauds"])}
  fraudes. Queda una semana de separación.
- **Calibración:** {METHOD_NAMES[choice["calibration"]].lower()}, aprendida con las predicciones de
  validación de un modelo que no había visto ese periodo.
- **Se prueba con:** semanas {facts["tested_weeks"][0]} a {facts["tested_weeks"][1]}
  ({facts["test"]["days"]} días).

## Resultado

{
        table(
            ["Periodo", "Operaciones", "Fraude", "PR-AUC", "Intervalo 95 %", "ROC-AUC"],
            ordering,
        )
    }

En validación, el modelo aprende de las semanas 0 a {FOLDS[-1].last_learnt}. El periodo de prueba no
influyó en ninguna decisión.

## Probabilidades

{
        table(
            [
                "Periodo",
                "Brier",
                "Pérdida log.",
                "Error",
                "Media predicha",
                "Media real",
            ],
            probabilities,
        )
    }

![Probabilidad predicha y fraude observado](../figures/models/final_reliability.png)

## Alertas en el periodo de prueba

Con {CAPACITY} revisiones diarias se detecta el {percent(capacity["recall"])} de los fraudes y el
{percent(capacity["amount_recall"])} de su importe, con una precisión del
{percent(capacity["precision"])}.

![Fraudes de cada día y detectados con {CAPACITY} revisiones](../figures/models/final_days.png)

Las reglas de la FASE 2 generan {number(rules["alerts"])} alertas y detectan el
{percent(rules["recall"])} de los fraudes. Con las mismas alertas, el modelo detecta el
{percent(same["recall"])}.

{thresholds_table(facts["thresholds"])}

## Coste simulado

**Los costes son supuestos** de `configs/economics.yaml`. Porcentajes respecto a no revisar nada.

{capacities_table(facts["capacities"], without_review(facts["policies"]))}

Políticas en el escenario base, en miles de USD simulados durante el periodo de prueba. El umbral se
aprende en validación.

{policies_table(facts["policies"][BASE])}

{scenarios_table(facts["policies"])}
"""


def build_report(settings: Settings) -> list[Path]:
    """Evaluate the final model and return the files written.

    Raises:
        DataError: If the final model is not trained with the current features.
    """
    directory, processed = (
        settings.artifacts_dir / "final",
        settings.processed_dir / IEEE_CIS.name,
    )
    candidates_dir = settings.artifacts_dir / "candidates"
    if not (directory / MANIFEST).is_file():
        raise DataError("The final model does not exist. Run: bankguard train-final")
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    current = json.loads((processed / MANIFEST).read_text(encoding="utf-8"))
    if manifest["features_fingerprint"] != current["content_fingerprint"]:
        raise DataError("The features have changed. Run: bankguard train-final")

    choice, path = manifest["choice"], processed / FEATURES_FILE
    name = choice["model"] + ("" if choice["strategy"] == "all" else f"+{choice['strategy']}")
    with open_store(IEEE_CIS, settings.interim_dir / IEEE_CIS.name) as store:
        rules = rule_alerts(store)
    scores = pd.read_parquet(candidates_dir / PREDICTIONS_FILE)
    earlier = selection.describe(
        path,
        scores[scores["candidate"] == name].rename(columns={"score": name}),
        rules,
    )
    validation = selection.with_probability(earlier, name, choice["calibration"])[VALIDATION]
    # The thresholds of the test period are learnt with the probabilities of the final model,
    # whose calibration comes from the whole validation period.
    fitted = Calibrator.fit(
        choice["calibration"],
        validation["is_fraud"].to_numpy(dtype=bool),
        validation[name].to_numpy(dtype=np.float64),
    )
    previous = validation.assign(probability=fitted.apply(validation[name].to_numpy()))
    test = selection.describe(path, pd.read_parquet(directory / PREDICTIONS_FILE), rules)
    is_fraud = test["is_fraud"].to_numpy(dtype=bool)
    probability = test["probability"].to_numpy(dtype=np.float64)
    rule_alert = test["rule_alert"].to_numpy(dtype=bool)
    scenarios = Economics.read(settings.project_root)
    facts: dict[str, Any] = _rounded(
        {
            **{
                key: manifest[key]
                for key in (
                    "features_fingerprint",
                    "model_sha256",
                    "choice",
                    "parameters",
                    "features",
                    "learnt",
                    "tested_weeks",
                )
            },
            "validation": selection.summary(validation, manifest["seed"]),
            "test": selection.summary(test, manifest["seed"]),
            "rules": metrics.at_alerts(is_fraud, rule_alert),
            "as_many_as_rules": metrics.at_alerts(
                is_fraud, metrics.top_alerts(probability, int(rule_alert.sum()))
            ),
            "thresholds": selection.thresholds(test),
            "capacities": selection.capacities(test, scenarios),
            "policies": selection.policies(previous, test, scenarios),
        }
    )
    alert = metrics.daily_alerts(test["day"].to_numpy(), probability, CAPACITY)
    daily = (
        test.assign(found=alert & is_fraud).groupby("day")[["is_fraud", "found"]].sum().astype(int)
    )
    drawn = {
        "final_reliability": figures.reliability(
            {
                "Validación": facts["validation"]["reliability"],
                "Prueba": facts["test"]["reliability"],
            }
        ),
        "final_days": figures.daily_results(
            daily.index.to_numpy(), daily["found"], daily["is_fraud"]
        ),
    }
    texts = {
        "final_model.md": report_markdown(facts),
        "final_findings.json": json.dumps(facts, indent=2, ensure_ascii=False) + "\n",
    }
    return write(settings, texts, drawn)


def measured_final(settings: Settings) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the manifest of the final model and its published result, to register them."""
    path = settings.project_root / "docs" / "reports" / "final_findings.json"
    return (
        json.loads((settings.artifacts_dir / "final" / MANIFEST).read_text(encoding="utf-8")),
        json.loads(path.read_text(encoding="utf-8"))["test"],
    )
