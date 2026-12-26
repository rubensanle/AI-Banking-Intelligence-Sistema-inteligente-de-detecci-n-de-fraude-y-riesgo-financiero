"""Evidence to choose the final model, written as a document with its figures."""

import json
from pathlib import Path
from typing import Any

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.ingest import MANIFEST
from bankguard.data.store import open_store
from bankguard.eda import figures
from bankguard.eda.baseline_report import MODEL_NAMES, _rounded, _span
from bankguard.eda.markdown import number, percent, table
from bankguard.features.build import FEATURES_FILE
from bankguard.models import candidates, selection
from bankguard.models.baselines import PREDICTIONS_FILE
from bankguard.models.calibration import METHODS
from bankguard.models.economics import BASE, Economics
from bankguard.models.evaluate import CAPACITY
from bankguard.models.rules import rule_alerts
from bankguard.models.selection import BLEND, REFERENCE
from bankguard.models.validation import FOLDS, VALIDATION

STRATEGY_NAMES = {
    "all": "Todo el pasado",
    "recent": f"Últimas {candidates.RECENT_WEEKS} semanas",
    "decay": f"Peso a la mitad cada {candidates.HALF_LIFE_WEEKS} semanas",
    "weights": "Más peso al fraude (raíz)",
    "undersampling": "Submuestreo (5 a 1)",
}
METHOD_NAMES = {"none": "Sin calibrar", "sigmoid": "Sigmoide", "isotonic": "Isotónica"}
SCENARIO_NAMES = {
    "base": "Base",
    "expensive_review": "Revisión cara",
    "high_friction": "Fricción alta",
    "partial_recovery": "Recuperación parcial",
}
POLICY_NAMES = {
    "none": "No revisar nada",
    "rules": "Reglas de la FASE 2",
    "threshold": "Umbral de menor coste",
    "benefit": "Beneficio esperado positivo",
    "capacity_by_probability": f"{CAPACITY} al día por probabilidad",
    "capacity_by_benefit": f"{CAPACITY} al día por beneficio esperado",
}


def scenario_name(name: str) -> str:
    """Return the Spanish name of a scenario, or its identifier if it has none."""
    return SCENARIO_NAMES.get(name, name)


def assumptions_table(scenarios: dict[str, dict[str, float]]) -> str:
    """Describe the assumptions of each scenario."""
    header = ["Escenario", "Revisar una alerta", "Falsa alarma", "Gestión de un fraude",
              "Pérdida evitada al revisar"]  # fmt: skip
    return table(
        header,
        [
            [
                scenario_name(name),
                f"{number(values['review_cost'])} USD",
                f"{number(values['false_alarm_cost'])} USD",
                f"{number(values['fraud_fee'])} USD",
                percent(values["recovered_share"]),
            ]
            for name, values in scenarios.items()
        ],
    )


def policies_table(result: dict[str, Any]) -> str:
    """Compare the policies of a scenario."""
    header = ["Política", "Alertas al día", "Precisión", "Fraudes", "Importe", "Revisión",
              "Falsas alarmas", "Fraude no evitado", "Total", "Frente a no revisar"]  # fmt: skip
    rows = []
    for name, cell in result["policies"].items():
        cost = cell["cost"]
        rows.append(
            [
                POLICY_NAMES[name],
                number(cell["alerts_per_day"]),
                percent(cell["precision"]) if cell["alerts"] else "",
                percent(cell["recall"]),
                percent(cell["amount_recall"]),
                *(number(cost[part] / 1000, 1) for part in ("review", "false_alarms")),
                number((cost["missed_fraud"] + cost["unrecovered"]) / 1000, 1),
                number(cost["total"] / 1000, 1),
                percent(cost["total"] / cost["without_review"]),
            ]
        )
    return table(header, rows)


def scenarios_table(results: dict[str, Any]) -> str:
    """Compare the relative cost of each policy in every scenario."""
    names = [name for name in POLICY_NAMES if name != "none"]
    return table(
        ["Política", *(scenario_name(name) for name in results)],
        [
            [
                POLICY_NAMES[name],
                *(
                    percent(cost["total"] / cost["without_review"])
                    for result in results.values()
                    for cost in [result["policies"][name]["cost"]]
                ),
            ]
            for name in names
        ],
    )


def thresholds_table(rows: list[dict[str, Any]]) -> str:
    """Describe the alerts of each fixed threshold."""
    return table(
        ["Umbral", "Alertas al día", "Precisión", "Fraudes", "Importe", "Falsos positivos"],
        [
            [
                percent(row["threshold"]),
                number(row["alerts_per_day"]),
                percent(row["precision"]),
                percent(row["recall"]),
                percent(row["amount_recall"]),
                percent(row["false_positive_rate"]),
            ]
            for row in rows
        ],
    )


def capacities_table(rows: list[dict[str, Any]], without_review: dict[str, float]) -> str:
    """Describe the alerts and the relative cost of each daily capacity."""
    return table(
        ["Alertas al día", "Precisión", "Fraudes", "Importe",
         *(scenario_name(name) for name in without_review)],
        [
            [
                number(row["capacity"]),
                percent(row["precision"]),
                percent(row["recall"]),
                percent(row["amount_recall"]),
                *(percent(row["cost"][name] / cost) for name, cost in without_review.items()),
            ]
            for row in rows
        ],
    )  # fmt: skip


def without_review(results: dict[str, Any]) -> dict[str, float]:
    """Return the cost of not reviewing anything in each scenario."""
    return {n: r["policies"]["none"]["cost"]["without_review"] for n, r in results.items()}


def _comparison(measured: dict[str, Any], labels: dict[str, str]) -> str:
    def cells(name: str) -> list[str]:
        result = measured[name]
        folds = [
            number(result["folds"][fold.name], 3) if fold.name in result["folds"] else ""
            for fold in FOLDS
        ]
        gain = "" if name in (REFERENCE,) else _span(result["gain_low"], result["gain_high"])
        return [labels[name], *folds, gain, percent(result["at_capacity"]["recall"])]

    header = ["Modelo", "1", "2", "3", "Validación", "Diferencia (95 %)", f"Fraudes con {CAPACITY}"]
    return table(header, [cells(name) for name in labels])


def report_markdown(facts: dict[str, Any]) -> str:
    """Write the evidence."""
    strongest = facts["strongest"]
    searches = facts["searches"]
    settings = [
        [MODEL_NAMES[model], f"`{name}`", number(value, 4) if isinstance(value, float) else
         number(value)]
        for model, found in searches.items()
        for name, value in found["parameters"].items()
    ]  # fmt: skip
    search_rows = [
        [
            MODEL_NAMES[model],
            number(found["trials"]),
            number(found["pruned"]),
            number(found["minutes"]),
            number(found["first"], 4),
            number(found["fast"], 4),
            number(found["best"], 4),
        ]
        for model, found in searches.items()
    ]
    models = {REFERENCE: "LightGBM de la FASE 4"} | {
        name: f"{MODEL_NAMES[name]} optimizado" for name in candidates.TUNED
    }
    models[BLEND] = "Media de los dos"
    strategies = {strongest: STRATEGY_NAMES["all"]} | {
        f"{strongest}+{name}": STRATEGY_NAMES[name] for name in candidates.STRATEGIES
    }
    strategies |= {
        f"{strongest}+seed{n}": f"Otra semilla ({n})" for n in range(1, candidates.EXTRA_SEEDS + 1)
    }
    calibrated = [
        [
            METHOD_NAMES[method],
            {fold.name: f"Periodo {i}" for i, fold in enumerate(FOLDS, 1)}[fold]
            if fold != VALIDATION
            else "Validación",
            number(values["brier"], 4),
            number(values["log_loss"], 4),
            percent(values["calibration_error"]),
            percent(values["mean_predicted"]),
            percent(values["mean_observed"]),
        ]
        for fold in [fold.name for fold in FOLDS[1:]]
        for method in METHODS
        for values in [facts["calibration"][method][fold]]
    ]
    return f"""# Selección del modelo final

> Generado con `uv run bankguard selection-report`. No editar a mano.

Todo lo que sigue usa los periodos anteriores a la prueba. La partición de prueba se abre después,
con la decisión ya tomada: ver [Modelo final](final_model.md).

## Búsqueda de ajustes

Optuna prueba combinaciones y las puntúa con la PR-AUC media de los tres periodos anteriores a
validación. La primera prueba son los ajustes de la FASE 4. *Rápida* es el mejor resultado con pasos
grandes; *Final*, con los mismos ajustes y pasos más pequeños, si mejora.

{
        table(
            ["Modelo", "Pruebas", "Interrumpidas", "Minutos", "Primera", "Rápida", "Final"],
            search_rows,
        )
    }

![Resultado de cada prueba](../figures/models/search.png)

{table(["Modelo", "Ajuste", "Valor"], settings)}

## Comparación de modelos

PR-AUC en cada periodo. La diferencia es la de validación respecto al LightGBM de la FASE 4.

{_comparison(facts["models"], models)}

## Estrategias de entrenamiento

{MODEL_NAMES[strongest]} optimizado, cambiando solo de qué aprende. La diferencia es respecto a la
primera fila. Las otras semillas miden cuánto cambia el resultado por azar.

{_comparison(facts["strategies"], strategies)}

## Calibración

La corrección se aprende en un periodo y se mide en el siguiente. En Brier, pérdida logarítmica y
error, menos es mejor. *Error* es la distancia media entre la probabilidad predicha y la tasa real.

{
        table(
            [
                "Método",
                "Se mide en",
                "Brier",
                "Pérdida log.",
                "Error",
                "Media predicha",
                "Media real",
            ],
            calibrated,
        )
    }

![Probabilidad predicha y fraude observado en validación](../figures/models/reliability.png)

## Umbrales

{MODEL_NAMES[strongest]} con calibración {METHOD_NAMES[facts["method"]].lower()}, en validación. El
umbral es una probabilidad.

{thresholds_table(facts["thresholds"])}

## Capacidad y coste

**Los costes son supuestos** de `configs/economics.yaml`, no datos. Sirven para comparar políticas,
no para estimar ahorros reales.

{assumptions_table(facts["assumptions"])}

Coste simulado en validación según las alertas revisadas cada día, respecto a no revisar nada:

{capacities_table(facts["capacities"], without_review(facts["policies"]))}

![Fraude detectado y coste según la capacidad](../figures/models/capacity.png)

## Políticas de alerta

Escenario base, en miles de USD simulados durante las tres semanas de validación. El umbral se
aprende en el periodo 3.

{policies_table(facts["policies"][BASE])}

Coste respecto a no revisar nada en cada escenario:

{scenarios_table(facts["policies"])}
"""


def _search_facts(found: dict[str, Any]) -> dict[str, Any]:
    trials = found["trials"]
    return {
        "trials": len(trials),
        "pruned": sum(trial["state"] == "pruned" for trial in trials),
        "minutes": sum(trial["seconds"] for trial in trials) / 60,
        "first": trials[0]["pr_auc"],
        "fast": next(iter(found["rates"].values()))["pr_auc"],
        "best": found["result"]["pr_auc"],
        "parameters": found["parameters"],
    }


def write(
    settings: Settings, texts: dict[str, str], drawn: dict[str, Any], folder: str = "models"
) -> list[Path]:
    """Write the documents and figures of a report about models."""
    docs = settings.project_root / "docs"
    figures_dir, reports_dir = docs / "figures" / folder, docs / "reports"
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, figure in drawn.items():
        written.append(figures_dir / f"{name}.png")
        figure.savefig(written[-1], dpi=170, metadata={"Software": None})
    for name, text in texts.items():
        written.append(reports_dir / name)
        written[-1].write_text(text, encoding="utf-8", newline="\n")
    return written


def build_report(settings: Settings) -> list[Path]:
    """Evaluate the candidates and return the files written.

    Raises:
        DataError: If the models are not tuned or trained, or used other features.
    """
    tuning, trained = settings.artifacts_dir / "tuning", settings.artifacts_dir / "candidates"
    baselines_dir = settings.artifacts_dir / "baselines"
    processed = settings.processed_dir / IEEE_CIS.name
    if not all((path / MANIFEST).is_file() for path in (trained, baselines_dir)):
        raise DataError("The candidates are not trained. Run: bankguard train-candidates")
    manifest = json.loads((trained / MANIFEST).read_text(encoding="utf-8"))
    current = json.loads((processed / MANIFEST).read_text(encoding="utf-8"))
    if manifest["features_fingerprint"] != current["content_fingerprint"]:
        raise DataError("The features have changed. Run: bankguard train-candidates")
    searches = {
        model: json.loads((tuning / f"{model}.json").read_text(encoding="utf-8"))
        for model in candidates.TUNED
    }

    with open_store(IEEE_CIS, settings.interim_dir / IEEE_CIS.name) as store:
        rules = rule_alerts(store)
    judged = selection.judged_transactions(
        processed / FEATURES_FILE,
        trained / PREDICTIONS_FILE,
        baselines_dir / PREDICTIONS_FILE,
        rules,
    )
    strongest, seed = manifest["strongest"], manifest["seed"]
    names = [str(name) for name in judged if str(name).startswith(f"{strongest}+")]
    calibration = selection.calibrations(judged, strongest)
    earlier = [fold.name for fold in FOLDS[1:-1]]
    # Chosen with the earlier periods, like the model. Validation only confirms it.
    method = min(
        METHODS, key=lambda name: sum(calibration[name][fold]["log_loss"] for fold in earlier)
    )
    periods = selection.with_probability(judged, strongest, method)
    validation, previous = periods[VALIDATION], periods[earlier[-1]]
    scenarios = Economics.read(settings.project_root)
    facts: dict[str, Any] = _rounded(
        {
            "features_fingerprint": manifest["features_fingerprint"],
            "strongest": strongest,
            "method": method,
            "searches": {model: _search_facts(found) for model, found in searches.items()},
            "models": selection.compare(
                judged, [REFERENCE, *candidates.TUNED, BLEND], REFERENCE, seed
            ),
            "strategies": selection.compare(judged, [strongest, *names], strongest, seed),
            "calibration": calibration,
            "thresholds": selection.thresholds(validation),
            "assumptions": {name: values.model_dump() for name, values in scenarios.items()},
            "capacities": selection.capacities(validation, scenarios),
            "policies": selection.policies(previous, validation, scenarios),
        }
    )
    rows, base = facts["capacities"], without_review(facts["policies"])
    drawn = {
        "search": figures.search_progress(
            {MODEL_NAMES[m]: [t["pr_auc"] for t in f["trials"]] for m, f in searches.items()}
        ),
        "reliability": figures.reliability(
            {METHOD_NAMES[name]: calibration[name]["reliability"] for name in METHODS}
        ),
        "capacity": figures.by_capacity(
            [row["capacity"] for row in rows],
            {
                "Fraudes": [row["recall"] for row in rows],
                "Importe": [row["amount_recall"] for row in rows],
                "Precisión": [row["precision"] for row in rows],
            },
            {
                scenario_name(name): [row["cost"][name] / cost for row in rows]
                for name, cost in base.items()
            },
        ),
    }
    texts = {
        "model_selection.md": report_markdown(facts),
        "selection_findings.json": json.dumps(facts, indent=2, ensure_ascii=False) + "\n",
    }
    return write(settings, texts, drawn)


def measured_candidates(settings: Settings) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the manifest of the candidates and their published results, to register them."""
    path = settings.artifacts_dir / "candidates" / MANIFEST
    facts = json.loads(
        (settings.project_root / "docs/reports/selection_findings.json").read_text("utf-8")
    )
    return json.loads(path.read_text(encoding="utf-8")), facts["models"] | facts["strategies"]
