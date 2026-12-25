"""The complete feature pipeline on artificial data, and its agreement with the real results."""

import json
import shutil
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from bankguard.core.config import Settings, load_settings
from bankguard.core.exceptions import BankGuardError, DataError
from bankguard.data.catalog import IEEE_CIS, SECONDS_PER_DAY, Dataset
from bankguard.data.ingest import MANIFEST, ingest, quote_path
from bankguard.data.store import open_store
from bankguard.eda.feature_report import build_report
from bankguard.eda.markdown import number, percent
from bankguard.features.build import FEATURES_FILE, build_features, compute
from bankguard.features.catalog import FEATURES, METADATA
from bankguard.features.preprocess import Selection, load_partition
from bankguard.warehouse.database import connect

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def half_year(
    synthetic_frames: dict[str, pd.DataFrame],
    small_dataset: Dataset,
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    """Ingest artificial transactions that cover every partition."""
    root = tmp_path_factory.mktemp("half_year")
    (root / "raw").mkdir()
    generator = np.random.default_rng(3)
    for name, frame in synthetic_frames.items():
        # The same rows several times, with other identifiers and times.
        copies = pd.concat([frame] * 8, ignore_index=True)
        first_id = int(frame["TransactionID"].iloc[0])
        copies["TransactionID"] = np.arange(first_id, first_id + len(copies))
        if "TransactionDT" in copies:
            start = 1 if name.startswith("train") else 213
            days = np.sort(generator.uniform(start, start + 181, len(copies)))
            copies["TransactionDT"] = (days * SECONDS_PER_DAY).astype(int)
        copies.to_csv(root / "raw" / f"{name}.csv", index=False)
    ingest(small_dataset, root / "raw", root / "interim")
    build_features(small_dataset, root / "interim", root / "processed")
    return root


def test_each_transaction_has_one_row_and_a_partition(half_year: Path) -> None:
    frame = pd.read_parquet(half_year / "processed" / FEATURES_FILE)

    assert list(frame.columns) == [*METADATA, *(feature.name for feature in FEATURES)]
    assert frame["TransactionID"].is_unique
    assert len(frame) == 2 * 8 * 240
    week = frame["event_second"] // (7 * SECONDS_PER_DAY)
    first = week.groupby(frame["partition"]).min().to_dict()
    last = week.groupby(frame["partition"]).max().to_dict()
    # At least one whole week between partitions, and the order is that of time.
    assert first["validation"] - last["train"] == 2
    assert first["test"] - last["validation"] == 2
    assert frame["is_fraud"].isna().equals(frame["partition"] == "unlabelled")


def test_the_result_is_reused_and_reproducible(half_year: Path, small_dataset: Dataset) -> None:
    arguments = (small_dataset, half_year / "interim", half_year / "processed")
    path = half_year / "processed" / FEATURES_FILE
    before = path.stat().st_mtime_ns

    first = build_features(*arguments)
    assert path.stat().st_mtime_ns == before

    second = build_features(*arguments, force=True)
    assert path.stat().st_mtime_ns > before
    assert second == first


def test_an_unlabelled_partition_cannot_train_a_model(half_year: Path) -> None:
    path, selection = half_year / "processed" / FEATURES_FILE, Selection(("amount",), ("product",))

    features, target, metadata = load_partition(path, "validation", selection)
    assert list(features) == ["amount", "product"]
    assert set(target) == {0, 1}
    assert len(features) == len(target) == len(metadata)
    for name in ("unlabelled", "unknown"):
        with pytest.raises(DataError, match=name):
            load_partition(path, name, selection)


def test_report_is_complete_and_the_selection_can_be_read(half_year: Path, project: Path) -> None:
    shutil.copytree(half_year / "processed", project / "data" / "processed" / IEEE_CIS.name)

    shutil.copytree(half_year / "interim", project / "data" / "interim" / IEEE_CIS.name)

    written = build_report(load_settings(project))

    assert all(path.is_file() for path in written)
    findings = json.loads((project / "docs/reports/feature_findings.json").read_text("utf-8"))
    dictionary = pd.read_csv(project / "docs" / "feature_dictionary.csv")
    selection = Selection.read(project)
    assert findings["candidates"] == len(dictionary) == len(FEATURES)
    assert findings["selected"] == len(selection.names) == dictionary["selected"].sum()
    assert dictionary["description"].notna().all()
    assert dictionary.loc[~dictionary["selected"], "reason"].notna().all()


def test_documentation_quotes_the_current_findings() -> None:
    """Every key figure of the prose must be the one in the generated findings."""
    facts = json.loads((REPOSITORY / "docs/reports/feature_findings.json").read_text("utf-8"))
    chapter = (REPOSITORY / "docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md").read_text("utf-8")
    adr = (REPOSITORY / "docs/adr/0005-leakage-rules.md").read_text("utf-8")
    sets, patterns, parts = facts["contribution"], facts["patterns"], facts["partitions"]
    rhythm, repeated = (
        patterns["Operaciones del cliente en 24 h"],
        patterns["Mismo importe en 30 días"],
    )
    own, added = sets["basic + own"], sets["selected"]
    quoted = [
        f"de {number(sets['basic']['pr_auc'], 3)} a {number(own['pr_auc'], 3)}",
        f"entre {number(own['gain_low'], 3)} y {number(own['gain_high'], 3)}",
        f"de {number(added['gain_low'], 3)} a {number(added['gain_high'], 3)} e incluye el cero",
        f"Con {facts['selected']} variables se obtiene {number(added['pr_auc'], 3)}",
        f"con las {facts['candidates']}, {number(sets['every candidate']['pr_auc'], 3)}",
        f"de {number(sets['every candidate']['roc_auc'], 3)} a {number(added['roc_auc'], 3)}",
        f"la tasa es del {percent(rhythm['Ninguna'])}; con cinco o más, del "
        f"{percent(rhythm['5 o más'])}",
        f"del {percent(repeated['Ninguno'])} al {percent(repeated['2 o más'])}",
        f"del {percent(patterns['Dispositivo']['Nuevo'])}, frente al "
        f"{percent(patterns['Dispositivo']['Ya usado'])}",
        *(
            f"| {name} | {counts['candidates']} | {counts['selected']} |"
            for name, counts in zip(
                ("Básicas", "Propias", "Proveedor"), facts["by_origin"].values(), strict=True
            )
        ),
        *(
            f"| {parts[name]['first_day']}-{parts[name]['last_day']} "
            f"| {number(parts[name]['rows'])} | {number(parts[name]['frauds'])} |"
            for name in ("train", "validation", "test")
        ),
        *(f"| {count} |" for count in facts["excluded"].values()),
    ]
    agreement = [f"| {percent(share)} |" for share in facts["client_agreement"].values()]

    assert [text for text in [*quoted, *agreement] if text not in chapter] == []
    assert [text for text in agreement if text not in adr] == []


@pytest.fixture
def real() -> Settings:
    settings = load_settings(REPOSITORY)
    if not (settings.processed_dir / IEEE_CIS.name / MANIFEST).is_file():
        pytest.skip("The real features are not calculated on this machine")
    return settings


@pytest.mark.data
def test_published_findings_belong_to_the_current_features(real: Settings) -> None:
    path = real.processed_dir / IEEE_CIS.name / MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    findings = json.loads((REPOSITORY / "docs/reports/feature_findings.json").read_text("utf-8"))

    assert findings["content_fingerprint"] == manifest["content_fingerprint"]
    assert findings["partitions"] == manifest["partitions"]


@pytest.mark.data
def test_real_features_do_not_change_when_the_future_is_removed(real: Settings) -> None:
    """Recalculate the first 60 days without the later ones and compare with the dataset."""
    cut = 60 * SECONDS_PER_DAY
    with open_store(IEEE_CIS, real.interim_dir / IEEE_CIS.name) as connection:
        connection.execute(
            f"CREATE VIEW transactions AS FROM train_transaction WHERE TransactionDT < {cut}"
        )
        connection.execute("CREATE VIEW identities AS FROM train_identity")
        compute(connection)
        engineered = [
            row[0]
            for row in connection.execute("DESCRIBE engineered").fetchall()
            if row[0] in {feature.name for feature in FEATURES} and row[1] != "VARCHAR"
        ]
        differences = " OR ".join(f"a.{n}::FLOAT IS DISTINCT FROM b.{n}" for n in engineered)
        path = quote_path(real.processed_dir / IEEE_CIS.name / FEATURES_FILE)
        compared = connection.execute(
            f"SELECT count(*), count(*) FILTER ({differences}) "
            f"FROM engineered AS a JOIN {path} AS b USING (TransactionID)"
        ).fetchone()

    assert len(engineered) > 30
    assert compared is not None
    assert compared[0] > 200_000
    assert compared[1] == 0


@pytest.mark.data
def test_client_history_agrees_with_the_warehouse(real: Settings) -> None:
    """The velocity rule of dbt and the feature are independent implementations."""
    query = (
        "SELECT day_number, count(*) FILTER (WHERE rule_velocity) "
        "FROM marts.fct_transactions GROUP BY 1 ORDER BY 1"
    )
    try:
        with connect(real.database, "reader") as connection:
            expected = connection.execute(query).fetchall()
    except BankGuardError as exc:
        pytest.skip(f"PostgreSQL is not available: {str(exc).splitlines()[0]}")
    path = quote_path(real.processed_dir / IEEE_CIS.name / FEATURES_FILE)
    with duckdb.connect() as database:
        actual = database.execute(
            f"SELECT event_second // {SECONDS_PER_DAY}, count(*) FILTER (client_count_1h >= 2) "
            f"FROM {path} GROUP BY 1 ORDER BY 1"
        ).fetchall()

    assert actual == expected
