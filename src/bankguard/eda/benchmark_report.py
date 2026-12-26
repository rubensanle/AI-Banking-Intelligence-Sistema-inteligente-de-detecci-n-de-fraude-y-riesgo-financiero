"""Contrast with independent data, written as a document."""

import json
from pathlib import Path
from statistics import mean
from typing import Any

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import CREDIT_CARD, PAYSIM
from bankguard.data.ingest import ingest
from bankguard.data.store import open_store
from bankguard.eda.baseline_report import MODEL_NAMES
from bankguard.eda.markdown import number, percent, table
from bankguard.models import benchmark
from bankguard.models.validation import VALIDATION

TREATMENT_NAMES = {"weights": "Pesos", "undersampling": "Submuestreo"}


def _rounded(facts: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(
        json.dumps(facts), parse_float=lambda text: round(float(text), 4)
    )
    return result


def verdict(low: float, high: float) -> str:
    """Say what an interval of the difference allows to conclude."""
    if low > 0:
        return "Mejora"
    return "Empeora" if high < 0 else "No se distingue"


def _gain(cell: dict[str, float]) -> str:
    low, high = cell["gain_low"], cell["gain_high"]
    return f"{verdict(low, high)} ({number(low, 3)} a {number(high, 3)})"


def report_markdown(facts: dict[str, Any], reference: dict[str, Any]) -> str:
    """Write the contrast, next to the results of the reference models with the main dataset."""
    card, paysim, models = facts["credit_card"], facts["paysim"], facts["models"]
    guarded = facts["lightgbm_without_light_leaves"]
    fraud_rate = number(card["fraud_rate"] * 100, 2)  # One decimal says too little here.
    comparison = []
    for name, measured in models.items():
        plain = measured["treatments"]["none"]
        comparison.append(
            [
                MODEL_NAMES[name],
                number(reference["models"][name]["folds"][VALIDATION]["pr_auc"], 3),
                number(plain["pr_auc"], 3),
                f"{number(plain['pr_auc_low'], 3)} a {number(plain['pr_auc_high'], 3)}",
                number(plain["at_capacity"]["true_positives"]),
            ]
        )
    imbalance = [
        [
            MODEL_NAMES[name],
            title,
            _gain(reference["variants"][f"{name}+{treatment}"]),
            _gain(measured["treatments"][treatment]),
        ]
        for name, measured in models.items()
        for treatment, title in TREATMENT_NAMES.items()
    ]
    splits = [
        [
            MODEL_NAMES[name],
            number(measured["treatments"]["none"]["pr_auc"], 3),
            number(mean(measured["random_split_pr_auc"]), 3),
            f"{number(min(measured['random_split_pr_auc']), 3)} a "
            f"{number(max(measured['random_split_pr_auc']), 3)}",
        ]
        for name, measured in models.items()
    ]
    quiet, busy = paysim["quietest_day"], paysim["busiest_day"]
    return f"""# Contraste con otros datos

> Generado con `uv run bankguard benchmark`. No editar a mano.

Dos datasets que no se mezclan con IEEE-CIS ni cambian el modelo final. Sirven para saber si las
conclusiones sobre el método se repiten con otros datos.

## Credit Card Fraud Detection

Pagos reales de tarjetas europeas durante dos días. Las variables V1 a V28 están transformadas y no
se pueden interpretar.

- **Contenido:** {number(card["transactions"])} operaciones. Se apartan {number(card["copies"])}
  copias exactas y quedan {number(card["frauds"])} fraudes, el {fraud_rate} %.
- **Cómo se valida:** se aprende del primer día ({number(card["learnt"]["frauds"])} fraudes) y se
  juzga el segundo ({number(card["judged"]["frauds"])} fraudes).
- **Modelos:** los cuatro de referencia, con el mismo código y los mismos ajustes que en IEEE-CIS.

### Comparación de modelos

PR-AUC de cada modelo sin tratar el desbalanceo. Las cifras de un dataset no se comparan con las del
otro: cambian el problema y la tasa de fraude.

{
        table(
            [
                "Modelo",
                "IEEE-CIS",
                "Tarjetas",
                "Intervalo 95 %",
                f"Fraudes en las {benchmark.CAPACITY} primeras",
            ],
            comparison,
        )
    }

### ¿Ayuda equilibrar las clases?

Diferencia de PR-AUC respecto al mismo modelo sin tratar, con su intervalo del 95 %.

{table(["Modelo", "Tratamiento", "IEEE-CIS", "Tarjetas"], imbalance)}

**Por qué LightGBM es distinto.** Sus ajustes de partida permiten hojas con un peso casi nulo. Con
tan poco fraude, eso lo desestabiliza. Con el límite que XGBoost usa de serie, y sin equilibrar, su
PR-AUC pasa de {number(models["lightgbm"]["treatments"]["none"]["pr_auc"], 3)} a
{number(guarded["pr_auc"], 3)}. Frente a esa versión:

{
        table(
            ["Tratamiento", "Diferencia de PR-AUC"],
            [[title, _gain(guarded[name])] for name, title in TREATMENT_NAMES.items()],
        )
    }

Esta prueba se decidió después de ver el resultado anterior. Lo explica, pero no lo confirma con
datos nuevos.

### ¿Cuánto engaña una partición al azar?

Los mismos modelos con las operaciones repartidas al azar en dos grupos del mismo tamaño que los dos
días. Se repite {benchmark.SHUFFLES} veces.

{table(["Modelo", "Orden temporal", "Al azar, media", "Al azar, rango"], splits)}

## PaySim

**Datos sintéticos:** los escribió un simulador de dinero móvil. No se entrena ningún modelo con
ellos, y este es el motivo:

- Son {number(paysim["transactions"])} operaciones y {number(paysim["frauds"])} fraudes.
- Una sola condición, vaciar la cuenta de origen en una transferencia o una retirada, marca
  {number(paysim["emptied"])} operaciones. **El {percent(paysim["rule_precision"])} son fraude**, y
  así se detecta el {percent(paysim["rule_recall"])} de los fraudes.
- Los fraudes de cada día van de {number(paysim["daily_frauds"][0])} a
  {number(paysim["daily_frauds"][1])}, haya la actividad que haya: {number(busy["frauds"])} de
  {number(busy["transactions"])} operaciones el día más activo y {number(quiet["frauds"])} de
  {number(quiet["transactions"])} el más tranquilo.

Un modelo obtendría cifras casi perfectas por aprender cómo está escrito el simulador, no por
detectar fraude.

## Límites

- Dos días no permiten separar una semana entre aprender y juzgar, como en IEEE-CIS.
- Con {number(card["judged"]["frauds"])} fraudes para juzgar, los intervalos son anchos. Además,
  remuestrean horas y no recogen la variación entre entrenamientos.
- Los ajustes son los de partida. No se concluye que un algoritmo sea mejor que otro.
"""


def build_report(settings: Settings) -> list[Path]:
    """Validate both datasets, repeat the comparison and return the files written.

    Raises:
        DataError: If a file is missing or the reference models are not evaluated.
    """
    reports = settings.project_root / "docs" / "reports"
    reference = reports / "baseline_findings.json"
    if not reference.is_file():
        raise DataError("The reference models are not evaluated. Run: bankguard baseline-report")
    for dataset in (CREDIT_CARD, PAYSIM):
        ingest(dataset, settings.raw_dir / dataset.name, settings.interim_dir / dataset.name)

    with open_store(PAYSIM, settings.interim_dir / PAYSIM.name) as store:
        paysim = benchmark.describe_paysim(store)
    with open_store(CREDIT_CARD, settings.interim_dir / CREDIT_CARD.name) as store:
        sample, copies = benchmark.load_credit_card(store)
    facts = _rounded(
        {
            "credit_card": benchmark.describe_credit_card(sample, copies),
            "models": benchmark.compare_methods(sample, settings.random_seed),
            "lightgbm_without_light_leaves": benchmark.explain_lightgbm(
                sample, settings.random_seed
            ),
            "paysim": paysim,
        }
    )
    texts = {
        "benchmark.md": report_markdown(facts, json.loads(reference.read_text(encoding="utf-8"))),
        "benchmark_findings.json": json.dumps(facts, indent=2, ensure_ascii=False) + "\n",
    }
    for name, text in texts.items():
        (reports / name).write_text(text, encoding="utf-8", newline="\n")
    return [reports / name for name in texts]
