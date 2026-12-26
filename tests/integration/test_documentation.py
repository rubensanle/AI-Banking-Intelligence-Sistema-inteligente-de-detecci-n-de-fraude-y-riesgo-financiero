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
# The only document that its author may keep out of Git.
INTERVIEW = "docs/guides/interview.md"


def read(path: str) -> str:
    return (REPOSITORY / path).read_text("utf-8")


def findings(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(read(f"docs/reports/{name}_findings.json"))
    return result


def english(text: str) -> str:
    """Write the figures of a Spanish text as in English."""
    return text.translate(str.maketrans(",.", ".,")).replace(" %", "%")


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
        REPOSITORY / "README.en.md",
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


def test_the_monitored_model_is_the_published_one() -> None:
    assert findings("monitoring")["model_sha256"] == findings("final")["model_sha256"]


def presentation_quotes() -> dict[str, list[str]]:
    """Return what each document has to say, with the current figures."""
    final, explained, monitored = findings("final"), findings("explain"), findings("monitoring")
    test, rules, alerts = final["test"], final["rules"], explained["alerts"]
    capacity = {row["capacity"]: row for row in final["capacities"]}
    without_review = final["policies"]["base"]["policies"]["rules"]["cost"]["without_review"]
    costs = {
        daily: percent(row["cost"]["base"] / without_review) for daily, row in capacity.items()
    }
    weak = next(row for row in explained["fairness"]["Producto"]["groups"] if row["group"] == "W")
    top = test["reliability"][-1]
    unlabelled = number(sum(block["transactions"] for block in monitored["blocks"][1:]))
    found, right = percent(alerts["recall"]), percent(alerts["precision"])
    missed, opaque = percent(1 - alerts["recall"]), percent(explained["opaque_share"])
    by_rules = percent(rules["recall"])
    as_many = percent(final["as_many_as_rules"]["recall"])
    predicted, observed = percent(top["predicted"]), percent(top["observed"])
    rows = [
        f"| {percent(rules['precision'])} | **{right}** |",
        f"| **{by_rules}** | {found} |",
        f"| {relative(final, 'rules')} | **{costs[100]}** |",
    ]
    return {
        "README.md": [
            *rows,
            f"{number(test['transactions'])} operaciones y {number(test['frauds'])} fraudes",
            f"detecta el {as_many}",
            f"PR-AUC es de {number(test['pr_auc'], 3)}",
            f"El {opaque} del peso",
            f"Se escapa el {missed}",
            unlabelled,
        ],
        "README.en.md": [
            *(english(row) for row in rows),
            f"{english(number(test['transactions']))} transactions and "
            f"{english(number(test['frauds']))} fraud cases",
            f"detects {english(as_many)}",
            f"PR-AUC is {english(number(test['pr_auc'], 3))}",
            f"{english(opaque)} of the model's weight",
            f"{english(missed)} of the fraud cases are missed",
            english(unlabelled),
        ],
        "docs/CASE_STUDY.md": [
            *(row.replace("**", "") for row in rows),
            f"detecta el {as_many}",
            f"del {costs[100]} al {costs[200]}",
            f"Se escapa el {missed}",
            f"El {opaque} del peso",
            f"({percent(weak['recall'])} de sus fraudes)",
            unlabelled,
        ],
        "docs/guides/demo.md": [
            f"el {percent(capacity[200]['recall'])} de los fraudes, en lugar del {found}",
            f"del {right} al {percent(capacity[200]['precision'])}",
            f"con el {missed} de los fraudes",
            f"el {opaque} del peso",
        ],
        INTERVIEW: [
            f"encuentra el {found}",
            f"llegar al {by_rules}",
            f"El {opaque} del peso",
            f"entre {number(test['low'], 3)} y {number(test['high'], 3)}",
            f"| {number(test['roc_auc'], 3)} |",
            f"| {found} y {right} |",
            f"| {as_many} frente a {by_rules} |",
            f"| {predicted} y {observed} |",
        ],
        "docs/MODEL_CARD.md": [
            f"un {predicted}, el fraude real es del {observed}",
        ],
    }


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "README.en.md",
        "docs/CASE_STUDY.md",
        "docs/guides/demo.md",
        "docs/MODEL_CARD.md",
        INTERVIEW,
    ],
)
def test_the_presentation_quotes_the_current_results(path: str) -> None:
    if path == INTERVIEW and not (REPOSITORY / path).exists():
        pytest.skip("The interview script is not in this copy of the repository")
    text = " ".join(read(path).replace("\n>", "\n").split())

    assert [quote for quote in presentation_quotes()[path] if quote not in text] == []


def test_the_readme_says_the_same_in_both_languages() -> None:
    texts = [read("README.md"), read("README.en.md")]
    # Without separators, because 8,8 % and 8.8% are the same figure.
    figures = [
        sorted(re.sub("[.,]", "", figure) for figure in re.findall(r"\d[\d.,]*", text))
        for text in texts
    ]
    links = [
        sorted(set(re.findall(r"\]\(([^)\s]+)", text)) - {"README.md", "README.en.md"})
        for text in texts
    ]

    assert "(README.en.md)" in texts[0].splitlines()[0]
    assert "(README.md)" in texts[1].splitlines()[0]
    assert figures[0] == figures[1]
    assert links[0] == links[1]


def test_the_demo_shows_the_published_examples() -> None:
    demo, report = (
        read("docs/guides/demo.md"),
        " ".join(read("docs/reports/explainability.md").split()),
    )
    examples = re.findall(r"\| `(\d+)` \| ([\d,]+ %) \|", demo)

    assert len(examples) == 3
    for identifier, probability in examples:
        assert re.search(
            rf"Operación {identifier}, de [\d,.]+ USD\. Probabilidad: {probability}", report
        )


def test_the_contrast_with_other_data_is_current() -> None:
    facts = findings("benchmark")
    card, paysim, models = facts["credit_card"], facts["paysim"], facts["models"]
    guarded, boosted = facts["lightgbm_without_light_leaves"], models["xgboost"]
    at_random = boosted["random_split_pr_auc"]
    names = {
        "logistic": "Regresión logística",
        "random_forest": "Random Forest",
        "lightgbm": "LightGBM",
        "xgboost": "XGBoost",
    }
    quoted = [
        *(
            f"| {title} | "
            + " | ".join(
                number(models[name]["treatments"][treatment]["pr_auc"], 3)
                for treatment in ("none", "weights", "undersampling")
            )
            + " |"
            for name, title in names.items()
        ),
        f"{number(card['transactions'])} pagos reales de dos días",
        f"un {number(card['fraud_rate'] * 100, 2)} % de fraude",
        f"sube a {number(guarded['pr_auc'], 3)} sin equilibrar",
        f"XGBoost, que pasaría de {number(boosted['treatments']['none']['pr_auc'], 3)} a "
        f"{number(sum(at_random) / len(at_random), 3)}",
        f"marca {number(paysim['emptied'])} operaciones, todas fraude",
        f"encuentra el {percent(paysim['rule_recall'])} del total",
        f"haya {number(paysim['busiest_day']['transactions'])} operaciones o "
        f"{number(paysim['quietest_day']['transactions'])}",
        f"{card['judged']['frauds']} fraudes de un solo día",
    ]

    assert [text for text in quoted if text not in chapter(10)] == []
    assert paysim["emptied"] == paysim["emptied_frauds"]
    # What the text concludes about balancing, once LightGBM is stable.
    for treatment in ("weights", "undersampling"):
        assert guarded[treatment]["gain_low"] <= 0
