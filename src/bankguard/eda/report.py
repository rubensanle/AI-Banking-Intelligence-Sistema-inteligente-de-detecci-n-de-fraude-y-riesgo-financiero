"""Generation of the figures, the findings and the documents of the analysis.

Everything here comes from the data: no figure is written by hand. The findings
file is the reference against which the numbers quoted in the prose are tested.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from matplotlib.figure import Figure

from bankguard.core.config import Settings
from bankguard.data.catalog import (
    CARD_COLUMNS,
    COUNT_COLUMNS,
    DELTA_COLUMNS,
    IDENTITY_COLUMNS,
    IEEE_CIS,
    MATCH_COLUMNS,
)
from bankguard.data.store import open_store
from bankguard.eda import figures, profiling

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Analysis:
    """All the measurements of the exploratory analysis."""

    overview: dict[str, Any]
    duplicates: dict[str, int]
    anomalies: dict[str, Any]
    entities: dict[str, Any]
    profile: pd.DataFrame
    blocks: pd.DataFrame
    deciles: pd.DataFrame
    hours: pd.DataFrame
    weeks: pd.DataFrame
    products: pd.DataFrame
    cards: pd.DataFrame
    identity: pd.DataFrame
    devices: pd.DataFrame
    emails: pd.DataFrame
    after_fraud: pd.DataFrame
    after_fraud_card: pd.DataFrame
    auc: pd.DataFrame
    correlation: pd.DataFrame
    redundant: list[str]
    amounts: tuple[Any, Any]

    @property
    def fraud_rate(self) -> float:
        """Overall fraud rate of the training split."""
        return float(self.overview["train"]["fraud_rate"])


def analyse(connection: profiling.Connection) -> Analysis:
    """Run every measurement. Takes under a minute on a laptop."""
    profiling.prepare(connection)
    amounts = connection.execute("SELECT TransactionAmt, isFraud FROM labelled").fetchnumpy()
    is_fraud = amounts["isFraud"] == 1
    logger.info("Profiling columns")
    profile = _merged_profile(connection)
    blocks = profiling.vesta_missing_blocks(connection)
    logger.info("Measuring relevance and redundancy")
    auc = profiling.univariate_auc(connection)
    correlation = profiling.vesta_correlation(connection)
    return Analysis(
        overview=profiling.overview(connection),
        duplicates=profiling.duplicates(connection),
        anomalies=profiling.anomalies(connection),
        entities=profiling.entity_summary(connection),
        profile=profile,
        blocks=blocks,
        deciles=profiling.fraud_rate_by_amount_decile(connection),
        hours=profiling.fraud_rate_by(connection, "hour", order_by="segment"),
        weeks=profiling.fraud_rate_by(connection, "week", order_by="segment"),
        products=profiling.fraud_rate_by(connection, "ProductCD"),
        cards=profiling.fraud_rate_by(connection, "card6"),
        identity=profiling.fraud_rate_by(connection, "has_identity"),
        devices=profiling.fraud_rate_by(connection, "DeviceType"),
        emails=profiling.fraud_rate_by(connection, "P_emaildomain"),
        after_fraud=profiling.fraud_rate_after_fraud(connection),
        after_fraud_card=profiling.fraud_rate_after_fraud(connection, "card1"),
        auc=auc,
        correlation=correlation,
        redundant=profiling.redundant_columns(correlation),
        amounts=(
            amounts["TransactionAmt"][~is_fraud],
            amounts["TransactionAmt"][is_fraud],
        ),
    )


def _merged_profile(connection: profiling.Connection) -> pd.DataFrame:
    parts = []
    for table in ("transaction", "identity"):
        train = profiling.column_profile(connection, f"train_{table}")
        test = profiling.column_profile(connection, f"test_{table}")
        merged = train.merge(
            test[["column", "missing"]], on="column", how="left", suffixes=("_train", "_test")
        )
        merged.insert(0, "table", table)
        # The key is already listed with the transactions.
        parts.append(merged if table == "transaction" else merged.iloc[1:])
    return pd.concat(parts, ignore_index=True)


def build_figures(analysis: Analysis) -> dict[str, Figure]:
    """Draw every figure of the report."""
    rate = analysis.fraud_rate
    business = analysis.profile[
        (analysis.profile["table"] == "transaction")
        & ~analysis.profile["column"].str.match(r"V\d+")
        & (analysis.profile["column"] != "isFraud")
    ]
    cards = analysis.cards[analysis.cards["segment"].isin(["debit", "credit"])]
    devices = analysis.devices.dropna(subset="segment")
    emails = analysis.emails.dropna(subset="segment").head(6)
    weeks = analysis.weeks[analysis.weeks["segment"] < analysis.weeks["segment"].max()]
    return {
        "missing_train_test": figures.missing_train_test(business),
        "amount_distribution": figures.amount_distribution(*analysis.amounts),
        "amount_deciles": figures.amount_deciles(analysis.deciles, rate),
        "fraud_by_hour": figures.over_time(
            analysis.hours, rate, "Hora del día según el reloj del dataset"
        ),
        # The last week is incomplete, so its volume would look like a fall.
        "fraud_by_week": figures.over_time(weeks, rate, "Semana desde el inicio del dataset"),
        "fraud_by_segment": figures.segments(
            {
                "Producto": (analysis.products["segment"].tolist(), analysis.products),
                "Tipo de tarjeta": (
                    cards["segment"].map({"debit": "Débito", "credit": "Crédito"}).tolist(),
                    cards,
                ),
                "Datos de identidad": (
                    analysis.identity["segment"].map({True: "Con", False: "Sin"}).tolist(),
                    analysis.identity,
                ),
                "Dispositivo": (
                    devices["segment"].map({"desktop": "Ordenador", "mobile": "Móvil"}).tolist(),
                    devices,
                ),
                "Email del comprador": (emails["segment"].tolist(), emails),
            },
            rate,
        ),
        "fraud_after_fraud": figures.after_fraud(analysis.after_fraud, rate),
        "strongest_columns": figures.strongest_columns(analysis.auc),
        "vesta_correlation": figures.correlation_matrix(analysis.correlation),
    }


def collect_findings(analysis: Analysis) -> dict[str, Any]:
    """Gather the numbers that the documentation is allowed to quote."""

    def rates(frame: pd.DataFrame, key: str = "segment") -> dict[str, float]:
        labels = frame[key].astype(object).where(frame[key].notna(), "missing")
        return dict(zip(labels.map(str), frame["fraud_rate"].round(6), strict=True))

    profile = analysis.profile
    transactions = profile[profile["table"] == "transaction"]
    shift = (transactions["missing_test"] - transactions["missing_train"]).abs()
    return {
        "overview": analysis.overview,
        "duplicates": analysis.duplicates,
        "anomalies": analysis.anomalies,
        "entities": analysis.entities,
        "missing": {
            "transaction_columns": len(transactions),
            "over_half": int((transactions["missing_train"] > 0.5).sum()),
            "complete": int((transactions["missing_train"] == 0).sum()),
            "vesta_blocks": len(analysis.blocks),
            "largest_shift": {
                str(transactions.loc[i, "column"]): round(float(shift.loc[i]), 4)
                for i in shift[~transactions["column"].str.match(r"V\d+")].nlargest(5).index
            },
        },
        "fraud_rate": {
            "product": rates(analysis.products),
            "card_type": rates(analysis.cards),
            "identity": rates(analysis.identity),
            "device": rates(analysis.devices),
            "email": rates(analysis.emails.head(12)),
            "hour": rates(analysis.hours),
            "week": rates(analysis.weeks),
            "amount_decile": rates(analysis.deciles, "decile"),
            "after_fraud": rates(analysis.after_fraud, "since_last_fraud"),
            "after_fraud_same_card": rates(analysis.after_fraud_card, "since_last_fraud"),
        },
        "top_decile_fraud_amount_share": float(analysis.deciles["fraud_amount_share"].iloc[-1]),
        "strongest_columns": dict(
            zip(analysis.auc["column"].head(20), analysis.auc["auc"].head(20).round(4), strict=True)
        ),
        "vesta_redundant": len(analysis.redundant),
    }


# Meaning of each family. "Dataset" was checked here; "Atribuida" is the usual public
# description, which has not been contrasted with the official Kaggle page.
_FAMILIES: list[tuple[Callable[[str], bool], str, str, str]] = [
    (lambda c: c == "TransactionID", "Clave", "Identificador único de la operación", "Dataset"),
    (lambda c: c == "isFraud", "Objetivo", "1 si la operación se etiquetó como fraude", "Dataset"),
    (
        lambda c: c == "TransactionDT",
        "Tiempo",
        "Segundos desde una fecha de referencia no publicada",
        "Dataset",
    ),
    (lambda c: c == "TransactionAmt", "Importe", "Importe de la operación, en USD", "Atribuida"),
    (lambda c: c == "ProductCD", "Producto", "Código de producto, sin significado", "Dataset"),
    (lambda c: c in CARD_COLUMNS, "Tarjeta", "Atributos anonimizados de la tarjeta", "Atribuida"),
    (lambda c: c.startswith("addr"), "Dirección", "Zona y país codificados", "Atribuida"),
    (lambda c: c.startswith("dist"), "Distancia", "Distancia entre ubicaciones", "Atribuida"),
    (
        lambda c: c.endswith("emaildomain"),
        "Email",
        "Dominio del comprador (P) o del destinatario (R)",
        "Atribuida",
    ),
    (lambda c: c in COUNT_COLUMNS, "Recuentos (C)", "Recuento de elementos ligados", "Atribuida"),
    (
        lambda c: c == "D9",
        "Diferencias (D)",
        "Hora del día dividida entre 24 (coincide con TransactionDT)",
        "Dataset",
    ),
    (lambda c: c in DELTA_COLUMNS, "Diferencias (D)", "Días entre dos eventos", "Atribuida"),
    (lambda c: c in MATCH_COLUMNS, "Coincidencias (M)", "Coincidencia de datos", "Atribuida"),
    (lambda c: c in IDENTITY_COLUMNS, "Identidad", "Red, navegador o huella digital", "Atribuida"),
    (lambda c: c.startswith("Device"), "Dispositivo", "Tipo o modelo de dispositivo", "Dataset"),
    (lambda c: c.startswith("V"), "Vesta (V)", "Variable derivada por Vesta", "Atribuida"),
]


def data_dictionary(profile: pd.DataFrame) -> pd.DataFrame:
    """Add family, description and origin of the description to each column."""

    def describe(column: str) -> tuple[str, str, str]:
        return next((f, d, o) for matches, f, d, o in _FAMILIES if matches(column))

    described = pd.DataFrame(
        [describe(column) for column in profile["column"]],
        columns=["family", "description", "origin"],
        index=profile.index,
    )
    result = pd.concat([profile, described], axis=1)
    result[["missing_train", "missing_test"]] = result[["missing_train", "missing_test"]].round(4)
    return result[
        [
            *("table", "column", "family", "type"),
            *("missing_train", "missing_test", "distinct"),
            *("description", "origin"),
        ]
    ]


def _number(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def _percent(value: float) -> str:
    if 0 < value < 0.0005:
        return "< 0,1 %"  # A plain 0,0 % would suggest that there are none.
    return f"{value * 100:.1f} %".replace(".", ",")


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def quality_markdown(analysis: Analysis) -> str:
    """Write the data quality report."""
    train, test = analysis.overview["train"], analysis.overview["test"]
    duplicates, anomalies = analysis.duplicates, analysis.anomalies
    findings = collect_findings(analysis)["missing"]
    manifest = _table(
        ["Tabla", "Filas", "Columnas"],
        [[t.name, _number(t.expected_rows or 0), str(len(t.columns))] for t in IEEE_CIS.tables],
    )
    issues = _table(
        ["Hallazgo", "Medida", "Tratamiento propuesto"],
        [
            [
                "`test_identity` nombra sus columnas `id-01` en lugar de `id_01`",
                "38 columnas",
                "Corregido en la ingesta",
            ],
            [
                "Columnas de operaciones con más de la mitad de valores ausentes",
                f"{findings['over_half']} de {findings['transaction_columns']}",
                "Conservar la ausencia como información; decidir en la FASE 3",
            ],
            [
                "Filas idénticas salvo el identificador",
                _number(duplicates["exact_rows"]),
                "Conservar: pueden ser operaciones reales repetidas",
            ],
            [
                "Grupos de operaciones iguales salvo fecha y etiqueta",
                f"{_number(duplicates['repeated_groups'])} grupos, "
                f"{_number(duplicates['repeated_rows'])} filas",
                "Conservar; vigilar que no se repartan al azar entre particiones",
            ],
            [
                "De ellos, grupos con etiquetas contradictorias",
                _number(duplicates["conflicting_groups"]),
                "Aceptar como ruido de etiquetado",
            ],
            [
                "Diferencias de días (D) negativas",
                f"{_number(anomalies['negative_delta_rows'])} filas",
                "Tratar como anómalas en la FASE 3",
            ],
            [
                "Importe máximo",
                _number(train["max_amount"]),
                "Usar transformación logarítmica; no eliminar",
            ],
            [
                "Importes con más de dos decimales en el producto C",
                _percent(anomalies["sub_cent_share_product_c"]),
                "Compatible con cambio de divisa; usar como hipótesis",
            ],
            [
                "Operaciones de test con una tarjeta (`card1`) no vista en train",
                _percent(test["new_card_share"]),
                "No depender del identificador de tarjeta",
            ],
        ],
    )
    blocks = _table(
        ["Columnas", "Cantidad", "Ausentes"],
        [
            [
                f"{row['columns'][0]} a {row['columns'][-1]}",
                str(row["size"]),
                _percent(row["missing"]),
            ]
            for row in analysis.blocks.to_dict("records")
        ],
    )
    return f"""# Informe de calidad de datos: IEEE-CIS

> Generado con `uv run bankguard eda-report`. No editar a mano.

## Tablas

{manifest}

Train cubre {_number(train["days"])} días y test {_number(test["days"])}, con
{_number(analysis.overview["gap_days"])} días de separación entre ambos.

## Controles superados en la ingesta

- Nombres, orden y tipo de todas las columnas, y número de filas esperado.
- `TransactionID` es único en cada tabla.
- Toda fila de identidad tiene su operación.
- Ninguna operación aparece en train y en test, y todo test es posterior a train.
- Importes y fechas positivos, y categorías dentro de su dominio.

## Hallazgos

{issues}

## Bloques de ausencia de las variables V

Las columnas de cada bloque faltan exactamente en las mismas filas. Los nombres muestran la primera
y la última columna; un bloque puede no incluir todas las intermedias.

{blocks}

![Valores ausentes en train y test](../figures/eda/missing_train_test.png)
"""


def dictionary_markdown(dictionary: pd.DataFrame) -> str:
    """Write the readable dictionary. V columns are summarised; the CSV has them all."""
    detail = dictionary[dictionary["family"] != "Vesta (V)"]
    rows = [
        [
            f"`{row['column']}`",
            row["family"],
            row["type"],
            _percent(row["missing_train"]),
            "no existe" if pd.isna(row["missing_test"]) else _percent(row["missing_test"]),
            _number(row["distinct"]),
            row["description"],
            row["origin"],
        ]
        for row in detail.to_dict("records")
    ]
    header = ["Columna", "Familia", "Tipo", "Ausentes train", "Ausentes test", "Distintos"]
    table = _table([*header, "Descripción", "Origen"], rows)
    return f"""# Diccionario de datos: IEEE-CIS

> Generado con `uv run bankguard eda-report`. No editar a mano.

La columna **Origen** indica cuánto se puede confiar en cada descripción:

- **Dataset:** comprobada con los propios datos.
- **Atribuida:** es la descripción pública habitual, pero no se ha contrastado con la página oficial
  de Kaggle. Debe tratarse como orientativa.

Las variables V1 a V339 se resumen en el [informe de calidad](reports/data_quality.md). El detalle
de todas las columnas está en [data_dictionary.csv](data_dictionary.csv).

{table}
"""


def build_report(settings: Settings) -> list[Path]:
    """Regenerate every output of the analysis and return the files written."""
    docs = settings.project_root / "docs"
    figures_dir, reports_dir = docs / "figures" / "eda", docs / "reports"
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    with open_store(IEEE_CIS, settings.interim_dir / IEEE_CIS.name) as connection:
        analysis = analyse(connection)

    written = []
    for name, figure in build_figures(analysis).items():
        path = figures_dir / f"{name}.png"
        # Without metadata, the same data always produces the same file.
        figure.savefig(path, dpi=170, metadata={"Software": None})
        written.append(path)

    dictionary = data_dictionary(analysis.profile)
    findings = json.dumps(collect_findings(analysis), indent=2, ensure_ascii=False)
    texts = {
        reports_dir / "data_quality.md": quality_markdown(analysis),
        reports_dir / "eda_findings.json": findings + "\n",
        docs / "data_dictionary.md": dictionary_markdown(dictionary),
        docs / "data_dictionary.csv": dictionary.to_csv(index=False, lineterminator="\n"),
    }
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
