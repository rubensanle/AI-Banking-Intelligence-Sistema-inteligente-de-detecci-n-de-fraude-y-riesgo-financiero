"""The prose must quote the current results of the last phases."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from bankguard.assistant.tools import TOOLS
from bankguard.eda.markdown import number, percent

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (REPOSITORY / path).read_text("utf-8")


def findings(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(read(f"docs/reports/{name}_findings.json"))
    return result


def chapter(number_: int) -> str:
    text = read("docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.md")
    start = text.index(f"\n# FASE {number_}")
    return text[start : text.index("\n# ", start + 3)]


def relative(final: dict[str, Any], policy: str, scenario: str = "base") -> str:
    cost = final["policies"][scenario]["policies"][policy]["cost"]
    return percent(cost["total"] / cost["without_review"])


def test_the_chapter_of_the_final_model_is_current() -> None:
    chosen, final = findings("selection"), findings("final")
    names = {
        "reference": "LightGBM de la FASE 4",
        "lightgbm": "LightGBM optimizado",
        "xgboost": "XGBoost optimizado",
        "blend": "Media de los dos",
    }
    policies = {
        "rules": "Reglas de la FASE 2",
        "threshold": "Umbral de menor coste",
        "benefit": "Beneficio esperado positivo",
        "capacity_by_probability": "100 al día por probabilidad",
        "capacity_by_benefit": "100 al día por beneficio esperado",
    }
    base = final["policies"]["base"]["policies"]
    quoted = [
        *(
            f"| {name} | "
            + " | ".join(number(value, 3) for value in chosen["models"][key]["folds"].values())
            + f" | {percent(chosen['models'][key]['at_capacity']['recall'])} |"
            for key, name in names.items()
        ),
        *(
            f"| {name} | {number(final[key]['transactions'])} | {number(final[key]['pr_auc'], 3)} "
            f"| {number(final[key]['low'], 3)} a {number(final[key]['high'], 3)} "
            f"| {number(final[key]['roc_auc'], 3)} |"
            for key, name in (("validation", "Validación"), ("test", "Prueba"))
        ),
        *(
            f"| {100 * cell['threshold']:.0f} % | {number(cell['alerts_per_day'])} "
            f"| {percent(cell['precision'])} | {percent(cell['recall'])} "
            f"| {percent(cell['false_positive_rate'])} |"
            for cell in final["thresholds"]
            if cell["threshold"] in (0.05, 0.1, 0.2, 0.5)
        ),
        *(
            f"| {name} | {number(base[key]['alerts_per_day'])} | {percent(base[key]['recall'])} "
            f"| {percent(base[key]['amount_recall'])} | {relative(final, key)} "
            f"| {relative(final, key, 'high_friction')} |"
            for key, name in policies.items()
        ),
        f"{number(final['rules']['alerts'])} alertas detecta el "
        f"{percent(final['as_many_as_rules']['recall'])} de los fraudes, en lugar del "
        f"{percent(final['rules']['recall'])}",
    ]

    assert [text for text in quoted if text not in chapter(5)] == []


def test_the_chapter_of_explanations_is_current() -> None:
    facts = findings("explain")
    product = {row["group"]: row for row in facts["fairness"]["Producto"]["groups"]}
    device = {row["group"]: row for row in facts["fairness"]["Dispositivo"]["groups"]}
    errors, stability = facts["errors"], facts["stability"]["variants"]
    seed, earlier = stability["seed"], stability["earlier"]
    quoted = [
        f"**El {percent(facts['opaque_share'])} del peso",
        *(
            f"| {name} | {number(errors[key]['transactions'])} "
            f"| {number(errors[key]['median_amount'])} USD "
            f"| {percent(errors[key]['median_probability'])} |"
            for key, name in (
                ("found", "Fraude detectado"),
                ("missed", "Fraude no detectado"),
                ("false_alarm", "Falsa alarma"),
            )
        ),
        f"**{errors['missed']['found_with_double_capacity']} de los fraudes",
        f"**{errors['missed']['below_median_risk']} parecen",
        f"se detecta el {percent(product['W']['recall'])} de los fraudes; del producto C, el "
        f"{percent(product['C']['recall'])}",
        f"el {percent(device['Sin dato']['recall'])}; con ordenador, el "
        f"{percent(device['desktop']['recall'])}",
        f"| Cinco razones en común | {percent(seed['shared_reasons'])} "
        f"| {percent(earlier['shared_reasons'])} |",
        f"| Mismo grupo principal | {percent(seed['same_main_group'])} "
        f"| {percent(earlier['same_main_group'])} |",
    ]

    assert [text for text in quoted if text not in chapter(6)] == []


def test_the_executive_report_is_current() -> None:
    final, explained = findings("final"), findings("explain")
    report = read("docs/reports/executive_report.md")
    cost = {
        row["capacity"]: percent(
            row["cost"]["base"]
            / final["policies"]["base"]["policies"]["rules"]["cost"]["without_review"]
        )
        for row in final["capacities"]
    }
    weak = next(row for row in explained["fairness"]["Producto"]["groups"] if row["group"] == "W")
    by_benefit = final["policies"]["base"]["policies"]["capacity_by_benefit"]
    quoted = [
        f"se detecta el {percent(explained['alerts']['recall'])} de los fraudes",
        f"| Alertas que son fraude | {percent(final['rules']['precision'])} "
        f"| {percent(explained['alerts']['precision'])} |",
        f"| {relative(final, 'rules')} | {cost[100]} |",
        f"del {cost[100]} al {cost[200]}",
        f"baja al {relative(final, 'capacity_by_benefit')}",
        f"({percent(by_benefit['recall'])})",
        f"solo detecta el {percent(weak['recall'])} de sus fraudes",
    ]

    assert [text for text in quoted if text not in " ".join(report.split())] == []
    assert f"del {cost[100]} al {cost[200]}" in chapter(7)


def test_the_chapter_of_the_assistant_is_current() -> None:
    facts, text = findings("assistant"), chapter(8)
    check = facts["check"]

    assert facts["tools"] == [tool.name for tool in TOOLS]
    assert f"en {number(check['figures'])} cifras correctas" in text
    assert check["false_alarms"] == 0
    for row in check["altered"]:
        if row["change"] in (0.01, 0.1, 0.5):
            shares = [row[key] / row["figures"] for key in ("noticed", "noticed_late")]
            cells = " | ".join(percent(share) for share in shares)
            assert f"| {100 * row['change']:.0f} % | {cells} |" in text
    for tool in TOOLS:
        assert f"| `{tool.name}` |" in text
    assert f"{facts['cases']} preguntas" in text
    # Nobody may present answers that have not been measured.
    assert (facts["live"] is None) == ("**Pendiente: las respuestas" in text)


def test_links_and_pictures_of_the_documents_exist() -> None:
    documents = [
        REPOSITORY / "README.md",
        REPOSITORY / "dashboard" / "README.md",
        *(REPOSITORY / "docs").rglob("*.md"),
    ]
    missing = [
        f"{document.name}: {target}"
        for document in documents
        for target in re.findall(
            r"\]\((?!https?:|#|mailto:)([^)#\s]+)", document.read_text("utf-8")
        )
        if not (document.parent / target).exists()
    ]

    assert missing == []


def test_the_chapter_of_monitoring_is_current() -> None:
    facts = findings("monitoring")
    tested, *new = facts["blocks"]
    last = new[-1]
    before, now = tested["data"]["products"]["W"], last["data"]["products"]["W"]
    year_before = last["data"]["products_year_before"]["W"]
    filled_before, filled_now = last["data"]["missing"]["D15"]
    days = [incident for block in new for incident in block["data"]["incidents"]]
    (lost,) = (incident for incident in days if incident["day"] == 274)
    unlabelled = number(sum(block["transactions"] for block in new))
    quoted = [
        f"El dataset incluye {unlabelled} operaciones",
        *(
            f"| {block['weeks'][0]} a {block['weeks'][1]} | {block['data']['over_stop']} "
            f"| {block['data']['over_stop_same_mix']} | {number(block['prediction']['psi'], 3)} "
            "| No se puede saber |"
            for block in new
        ),
        f"baja del {percent(before)} al {percent(now)}",
        f"estaba en el {percent(year_before)}",
        f"en el {percent(filled_before)} de las operaciones y ahora, en el {percent(filled_now)}",
        f"en el {percent(lost['share'])} de las operaciones",
        f"Hay {last['data']['over_stop']} variables con mucha deriva",
    ]

    assert [text for text in quoted if text not in chapter(9)] == []
    assert len(days) == 6
    assert "Seis días de este periodo" in chapter(9)
    assert {block["performance"]["level"] for block in new} == {"unknown"}
    assert {block["prediction"]["level"] for block in new} == {"normal"}
    assert f"con {unlabelled} operaciones posteriores" in read("README.md")


def test_the_monitored_model_is_the_published_one() -> None:
    assert findings("monitoring")["model_sha256"] == findings("final")["model_sha256"]
