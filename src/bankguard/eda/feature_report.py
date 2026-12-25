"""Relevance, stability and selection of the features, written as documents.

It only measures the training partition. The selection it writes is the one that the
models read, so changing it is a visible change in the repository.
"""

import json
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from bankguard.core.config import Settings
from bankguard.core.exceptions import DataError
from bankguard.data.catalog import IEEE_CIS
from bankguard.data.ingest import MANIFEST, quote_path
from bankguard.data.store import open_store
from bankguard.eda import figures
from bankguard.eda.markdown import number, percent, table
from bankguard.eda.profiling import client_agreement, wilson_interval
from bankguard.features import evaluate
from bankguard.features.build import FEATURES_FILE, HISTORY_DAYS
from bankguard.features.catalog import FEATURES, NOT_OFFERED, ORIGINS

_ORIGIN_NAMES = {"basic": "Básica", "own": "Propia", "provider": "Proveedor"}
_SET_NAMES = {
    "basic": "Básicas",
    "basic + own": "Básicas y propias",
    "basic + provider": "Básicas y del proveedor",
    "selected": "Todas las seleccionadas",
    "every candidate": "Todas las candidatas",
}
_CLIENT_NAMES = {
    "card1": "`card1`",
    "card1-card6, addr1": "`card1` a `card6` y `addr1`",
    "card1, addr1, first day": "`card1`, `addr1` y día de inicio (la elegida)",
    "card1, addr1, first day, email": "La anterior y el dominio de email",
}
_PARTITION_NAMES = {
    "train": "Entrenamiento",
    "gap": "Separación",
    "validation": "Validación",
    "test": "Prueba",
    "unlabelled": "Sin etiqueta",
}

# Upper limits (exclusive) and labels of the groups of each behaviour pattern.
_PATTERNS: dict[str, tuple[str, list[tuple[float, str]], str]] = {
    "Operaciones del cliente en 24 h": (
        "client_count_24h",
        [(1, "Ninguna"), (2, "1"), (5, "2 a 4"), (float("inf"), "5 o más")],
        "",
    ),
    "Desde su operación anterior": (
        "client_hours_since_previous",
        [(1, "< 1 hora"), (24, "1-24 horas"), (168, "1-7 días"), (float("inf"), "7-30 días")],
        "Ninguna en 30 días",
    ),
    "Mismo importe en 30 días": (
        "client_same_amount_30d",
        [(1, "Ninguno"), (2, "1 vez"), (float("inf"), "2 o más")],
        "",
    ),
    "Importe frente a su media": (
        "client_amount_ratio_30d",
        [
            (0.5, "< 0,5 veces"),
            (0.95, "0,5 a 0,95"),
            (1.05, "Similar"),
            (2, "1,05 a 2"),
            (float("inf"), "2 o más"),
        ],
        "",
    ),
    "Dispositivo": (
        "client_new_device",
        [(1, "Ya usado"), (float("inf"), "Nuevo")],
        "",
    ),
    "Dirección de la tarjeta": (
        "card_new_address",
        [(1, "Ya usada"), (float("inf"), "Nueva")],
        "",
    ),
}


def behaviour_patterns(path: Path) -> tuple[dict[str, tuple[list[str], pd.DataFrame]], float]:
    """Measure the fraud rate by behaviour, and the overall one.

    Only training transactions with 30 complete days of history.
    """
    rows = f"{quote_path(path)} WHERE partition = 'train' AND history_days = {HISTORY_DAYS}"
    panels = {}
    with duckdb.connect() as connection:
        overall = connection.execute(f"SELECT avg(is_fraud::INT) FROM {rows}").fetchone()
        for title, (feature, limits, missing) in _PATTERNS.items():
            cases = " ".join(
                f"WHEN {feature} < '{limit}'::DOUBLE THEN {i}"
                for i, (limit, _) in enumerate(limits)
            )
            frame = connection.execute(
                f"""
                SELECT CASE WHEN {feature} IS NULL THEN {len(limits)} {cases} ELSE {len(limits) - 1}
                       END AS position,
                       count(*) AS transactions, sum(is_fraud::INT)::BIGINT AS frauds,
                       avg(is_fraud::INT) AS fraud_rate
                FROM {rows} GROUP BY position ORDER BY position
                """
            ).df()
            labels = [*(label for _, label in limits), missing]
            frame["label"] = [labels[int(position)] for position in frame["position"]]
            frame = frame[frame["label"] != ""].reset_index(drop=True)
            frame["ci_low"], frame["ci_high"] = wilson_interval(
                frame["frauds"], frame["transactions"]
            )
            panels[title] = (frame["label"].tolist(), frame)
    return panels, float(overall[0]) if overall else 0.0


def dictionary(measures: pd.DataFrame) -> pd.DataFrame:
    """Join the definition of each feature with its measures."""
    definitions = pd.DataFrame(
        [
            {
                "feature": f.name,
                "origin": _ORIGIN_NAMES[ORIGINS[f.group]],
                "description": f.description,
            }
            for f in FEATURES
        ]
    )
    joined = measures.merge(definitions, on="feature", validate="one_to_one")
    columns = ["coverage", "later_auc", "shift_train", "shift_validation", "shift_unlabelled"]
    joined[columns] = joined[columns].round(4)
    return joined[
        ["feature", "group", "origin", "kind", "description", *columns, "selected", "reason"]
    ]


def findings(
    manifest: dict[str, Any],
    measures: pd.DataFrame,
    sets: pd.DataFrame,
    patterns: dict[str, tuple[list[str], pd.DataFrame]],
    clients: dict[str, float],
) -> dict[str, Any]:
    """Gather the numbers that the documentation is allowed to quote."""
    excluded = measures.loc[~measures["selected"], "reason"]
    return {
        "content_fingerprint": manifest["content_fingerprint"],
        "partitions": manifest["partitions"],
        "client_agreement": {name: round(share, 4) for name, share in clients.items()},
        "candidates": len(measures),
        "selected": int(measures["selected"].sum()),
        "excluded": excluded.str.replace(r"^equivale a .*", "equivale a otra", regex=True)
        .value_counts()
        .sort_index()
        .to_dict(),
        "by_origin": {
            origin: {"candidates": len(chosen), "selected": int(chosen.sum())}
            for origin, chosen in measures.groupby(measures["group"].map(ORIGINS))["selected"]
        },
        "contribution": sets.round(4).set_index("set").to_dict(orient="index"),
        "later_auc": measures[measures["group"] != "Vesta V"]
        .set_index("feature")["later_auc"]
        .round(4)
        .to_dict(),
        "largest_shift_unlabelled": measures[measures["selected"]]
        .nlargest(5, "shift_unlabelled")
        .set_index("feature")["shift_unlabelled"]
        .round(4)
        .to_dict(),
        "patterns": {
            title: dict(zip(labels, frame["fraud_rate"].round(6), strict=True))
            for title, (labels, frame) in patterns.items()
        },
    }


def dictionary_markdown(described: pd.DataFrame) -> str:
    """Write the readable dictionary. The V are summarised; the CSV has them all."""
    rows = [
        [
            f"`{row['feature']}`",
            row["origin"],
            row["group"],
            row["description"],
            percent(row["coverage"]),
            number(row["later_auc"], 3),
            number(row["shift_train"], 3),
            "Sí" if row["selected"] else f"No: {row['reason']}",
        ]
        for row in described[described["group"] != "Vesta V"].to_dict("records")
    ]
    vesta = described[described["group"] == "Vesta V"]
    left_out = [[f"`{name}`", reason] for name, reason in NOT_OFFERED.items()]
    header = ["Variable", "Origen", "Grupo", "Descripción", "Con dato", "AUC posterior", "Cambio"]
    return f"""# Diccionario de variables

> Generado con `uv run bankguard feature-report`. No editar a mano.

- **Origen.** *Básica*: la tiene cualquier entidad. *Propia*: calculada en este proyecto.
  *Proveedor*: llega ya calculada y sin fórmula publicada.
- **AUC posterior.** Capacidad para ordenar el fraude en un periodo posterior con lo aprendido en
  uno anterior. 0,5 equivale al azar.
- **Cambio.** Índice de estabilidad de población entre ambos periodos. Más de 0,25 es un cambio
  importante.

Todas las ventanas terminan un segundo antes de la operación y abarcan {HISTORY_DAYS} días como
máximo.

{table([*header, "Se usa"], rows)}

De las {len(vesta)} variables V se usan {int(vesta["selected"].sum())}. El detalle de todas está en
[feature_dictionary.csv](feature_dictionary.csv).

## Columnas que no se ofrecen al modelo

{table(["Columna", "Motivo"], left_out)}
"""


def report_markdown(facts: dict[str, Any], sets: pd.DataFrame) -> str:
    """Write the analysis of relevance and stability."""
    partitions = [
        [
            _PARTITION_NAMES[name],
            f"{part['first_day']}-{part['last_day']}",
            number(part["rows"]),
            "desconocido" if name == "unlabelled" else number(part["frauds"]),
        ]
        for name, part in facts["partitions"].items()
    ]
    comparison = [
        [
            _SET_NAMES[row["set"]],
            str(row["features"]),
            number(row["pr_auc"], 3),
            f"{number(row['pr_auc_low'], 3)} a {number(row['pr_auc_high'], 3)}",
            f"{number(row['gain_low'], 3)} a {number(row['gain_high'], 3)} sobre "
            f"«{_SET_NAMES[row['compared_with']]}»"
            if row["compared_with"]
            else "",
            number(row["roc_auc"], 3),
        ]
        for row in sets.to_dict("records")
    ]
    clients = [
        [_CLIENT_NAMES[name], percent(share)] for name, share in facts["client_agreement"].items()
    ]
    excluded = [[reason, str(count)] for reason, count in facts["excluded"].items()]
    moved = [
        [f"`{name}`", number(shift, 3)] for name, shift in facts["largest_shift_unlabelled"].items()
    ]
    learn, judge = evaluate.LEARN_WEEKS, evaluate.JUDGE_WEEKS
    return f"""# Análisis de variables

> Generado con `uv run bankguard feature-report`. No editar a mano.

Las decisiones usan solo la partición de entrenamiento: se aprende en las semanas {learn[0]} a
{learn[1]} y se juzga en las {judge[0]} a {judge[1]}. Validación y prueba no intervienen.

## Particiones

{table(["Partición", "Días", "Operaciones", "Fraudes"], partitions)}

La separación reúne dos semanas sueltas, una antes de validación y otra antes de prueba.

## Cliente aproximado

`D3` se comporta como los días desde la operación anterior del cliente. La tabla muestra en cuántas
operaciones coincide con los días calculados según cada aproximación. No interviene la etiqueta.

{table(["Aproximación", "Coincide con D3"], clients)}

## Qué aporta cada origen

El mismo algoritmo, con ajustes fijos, aprende con cada conjunto. Sirve para comparar variables; no
es un modelo candidato ni una estimación de su rendimiento.

{table(["Conjunto", "Variables", "PR-AUC", "Intervalo 95 %", "Diferencia", "ROC-AUC"], comparison)}

![PR-AUC de cada conjunto](../figures/features/contribution.png)

Los intervalos y las diferencias son de PR-AUC y remuestrean días completos. Una diferencia cuyo
intervalo incluye el cero no se distingue del azar. La selección se hizo con este mismo periodo, lo
que puede favorecerla un poco.

## Variables más informativas

![AUC posterior de las variables no anónimas](../figures/features/relevance.png)

La ausencia también cuenta: las variables que dependen del dispositivo tienen dato en menos de una
de cada cinco operaciones, y buena parte de su AUC se debe a que tener ese dato ya es informativo.

## Patrones de comportamiento

![Tasa de fraude según el comportamiento](../figures/features/behaviour.png)

Operaciones de entrenamiento con {HISTORY_DAYS} días completos de historial. Son asociaciones, no
causas.

## Variables descartadas

{table(["Motivo", "Variables"], excluded)}

Quedan {facts["selected"]} de {facts["candidates"]}. La lista está en
[selected_features.json](../../configs/selected_features.json).

## Cambio en el periodo sin etiqueta

Las cinco variables seleccionadas que más cambian entre entrenamiento y el periodo sin etiqueta. No
influye en la selección; sirve para saber qué vigilar.

{table(["Variable", "Cambio"], moved)}
"""


def build_report(settings: Settings) -> list[Path]:
    """Measure and select the features, and return the files written.

    Raises:
        DataError: If the features have not been calculated.
    """
    directory = settings.processed_dir / IEEE_CIS.name
    if not (directory / MANIFEST).is_file():
        raise DataError("The features are not calculated. Run: bankguard features")
    path = directory / FEATURES_FILE
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))

    measures = evaluate.select(evaluate.measure(path), path)
    sets = evaluate.contribution(path, evaluate.feature_sets(measures))
    patterns, overall = behaviour_patterns(path)
    with open_store(IEEE_CIS, settings.interim_dir / IEEE_CIS.name) as store:
        clients = client_agreement(store)
    facts = findings(manifest, measures, sets, patterns, clients)
    described = dictionary(measures)

    docs = settings.project_root / "docs"
    figures_dir, reports_dir = docs / "figures" / "features", docs / "reports"
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    explained = measures[
        measures["selected"] & (measures["group"].map(ORIGINS) != "provider")
    ].sort_values("later_auc", ascending=False, kind="stable")
    drawn = {
        "contribution": figures.contribution(sets, [_SET_NAMES[name] for name in sets["set"]]),
        "relevance": figures.relevant_features(explained),
        "behaviour": figures.segments(patterns, overall),
    }
    written = [evaluate.as_selection(measures[measures["selected"]]).write(settings.project_root)]
    for name, figure in drawn.items():
        written.append(figures_dir / f"{name}.png")
        figure.savefig(written[-1], dpi=170, metadata={"Software": None})
    texts = {
        reports_dir / "feature_analysis.md": report_markdown(facts, sets),
        reports_dir / "feature_findings.json": json.dumps(facts, indent=2, ensure_ascii=False)
        + "\n",
        docs / "feature_dictionary.md": dictionary_markdown(described),
        docs / "feature_dictionary.csv": described.to_csv(index=False, lineterminator="\n"),
    }
    for target, text in texts.items():
        target.write_text(text, encoding="utf-8", newline="\n")
        written.append(target)
    return written
