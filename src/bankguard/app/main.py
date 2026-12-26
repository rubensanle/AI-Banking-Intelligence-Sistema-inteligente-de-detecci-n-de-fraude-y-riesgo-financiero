"""Web interface: ask the assistant, look into a transaction and simulate alerts.

Run it with ``uv run bankguard app``. It has no access to the database, the model or the
credentials of the language model: everything goes through the API.
"""

import json
import os
from typing import Any

import httpx2 as httpx
import pandas as pd
import streamlit as st

API = os.environ.get("BANKGUARD_API_URL", "http://127.0.0.1:8000")
TOKEN = os.environ.get("BANKGUARD_API__TOKEN", "")
EXAMPLES = (
    "¿Qué producto tiene más fraude?",
    "¿Qué operaciones tienen más riesgo?",
    "Explica la operación 3571633",
    "¿Cómo evoluciona el modelo?",
    "¿Qué variables influyen más?",
    "¿Y si avisamos desde el 10 %?",
)
TOOL_NAMES = {
    "platform_overview": "Resumen de la plataforma",
    "fraud_by_segment": "Fraude por característica",
    "riskiest_transactions": "Operaciones de mayor riesgo",
    "explain_transaction": "Explicación de una operación",
    "important_features": "Variables más importantes",
    "model_performance": "Rendimiento del modelo",
    "simulate_threshold": "Simulación del umbral",
    "simulate_capacity": "Simulación de la capacidad",
}


def call(method: str, path: str, **options: Any) -> dict[str, Any] | None:  # noqa: ANN401
    """Call the API. Problems are shown to the person, and there is no result."""
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    try:
        response = httpx.request(method, API + path, headers=headers, timeout=300, **options)
    except httpx.HTTPError:
        st.error(f"La API no responde en {API}. Ejecuta: uv run bankguard serve")
        return None
    if response.is_success:
        result: dict[str, Any] = response.json()
        return result
    messages = {
        401: "La API pide un token: define BANKGUARD_API__TOKEN.",
        404: "No existe o la conversación ha caducado.",
        409: "La conversación es demasiado larga. Empieza otra.",
        422: "La petición no es válida.",
        429: "Demasiadas preguntas. Espera un minuto.",
        503: "El servicio no está disponible. El asistente necesita credenciales de Claude.",
    }
    st.error(messages.get(response.status_code, "La API ha fallado."))
    return None


def _safe(text: str) -> str:
    """Avoid that an amount in dollars is taken for a formula."""
    return text.replace("$", "\\$")


def _number(value: float, decimals: int = 1, sign: str = "") -> str:
    """Write a number the Spanish way."""
    text = f"{value:{sign},.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def _reasons_chart(reasons: list[dict[str, Any]]) -> dict[str, Any]:
    """Describe the bars of the reasons, with their whole names and Spanish numbers."""
    rows = [
        {
            "factor": reason["label"],
            "contribution": float(reason["contribution"]),
            "effect": "Sube el riesgo" if reason["contribution"] > 0 else "Baja el riesgo",
        }
        for reason in reasons
    ]
    effects = {"domain": ["Sube el riesgo", "Baja el riesgo"], "range": ["#f47230", "#257de0"]}
    return {
        "data": {"values": rows},
        "mark": {"type": "bar", "tooltip": True},
        "height": {"step": 34},
        "encoding": {
            "y": {
                "field": "factor",
                "type": "nominal",
                "sort": None,
                "title": None,
                "axis": {"labelLimit": 420},
            },
            "x": {
                "field": "contribution",
                "type": "quantitative",
                "title": "Contribución (log-odds)",
            },
            "color": {
                "field": "effect",
                "type": "nominal",
                "title": None,
                "scale": effects,
                "legend": {"orient": "bottom"},
            },
        },
        "config": {
            "locale": {
                "number": {
                    "decimal": ",",
                    "thousands": ".",
                    "grouping": [3],
                    "currency": ["", " USD"],
                }
            }
        },
    }


def _show_reply(reply: dict[str, Any]) -> None:
    st.markdown(_safe(reply["answer"]))
    if reply["unverified_figures"]:
        figures = "; ".join(reply["unverified_figures"])
        st.warning(f"No te fíes de estas cifras: no aparecen en ninguna consulta. {_safe(figures)}")
    if reply["tools"]:
        with st.expander(f"Consultas utilizadas: {len(reply['tools'])}"):
            for step in reply["tools"]:
                st.markdown(f"**{TOOL_NAMES.get(step['tool'], step['tool'])}**")
                st.json(step["arguments"], expanded=False)
                if step["is_error"]:
                    st.caption(step["result"])
                else:
                    st.json(json.loads(step["result"]), expanded=False)
    st.caption(f"Modelo: {reply['model']}. Registro: {reply['trace']}")


def chat() -> None:
    """Ask the assistant."""
    st.title("Pregunta al analista")
    st.caption("Responde solo con consultas a la plataforma. No decide sobre operaciones.")
    history: list[dict[str, Any]] = st.session_state.setdefault("history", [])
    question = None
    if not history:
        columns = st.columns(2)
        for position, example in enumerate(EXAMPLES):
            if columns[position % 2].button(example, width="stretch"):
                question = example
    elif st.button("Nueva conversación"):
        st.session_state["history"] = []
        st.rerun()
    for turn in history:
        st.chat_message("user").markdown(_safe(turn["question"]))
        with st.chat_message("assistant"):
            _show_reply(turn["reply"])
    question = st.chat_input("Escribe una pregunta sobre el fraude o el modelo") or question
    if not question:
        return
    st.chat_message("user").markdown(_safe(question))
    with st.chat_message("assistant"):
        body = {
            "question": question,
            "conversation": history[-1]["reply"]["conversation"] if history else None,
        }
        with st.spinner("Consultando la plataforma..."):
            reply = call("POST", "/assistant/ask", json=body)
        if reply:
            history.append({"question": question, "reply": reply})
            st.rerun()


def transactions() -> None:
    """Look into a transaction."""
    st.title("Investigar una operación")
    st.caption("Periodo de prueba. El estado de las revisiones es simulado.")
    listed = call("GET", "/transactions", params={"count": 20})
    if listed is None:
        return
    table = pd.DataFrame(listed["transactions"])
    st.dataframe(
        table[["transaction_id", "day", "amount_usd", "probability_percent", "risk_level",
               "simulated_status"]],
        hide_index=True,
        column_config={
            "transaction_id": st.column_config.NumberColumn("Operación", format="%d"),
            "day": "Día",
            "amount_usd": st.column_config.NumberColumn("Importe (USD)", format="localized"),
            "probability_percent": st.column_config.NumberColumn("Riesgo (%)", format="localized"),
            "risk_level": "Nivel",
            "simulated_status": "Estado simulado",
        },
    )  # fmt: skip
    first = int(table["transaction_id"].iloc[0])
    identifier = st.number_input("Identificador", min_value=1, value=first, step=1, format="%d")
    found = call("GET", f"/transactions/{identifier}")
    if found is None:
        return
    risk = found.get("probability_percent")
    columns = st.columns(4)
    columns[0].metric("Riesgo", "Sin evaluar" if risk is None else f"{_number(risk)} %")
    columns[1].metric("Nivel", found.get("risk_level") or "Sin evaluar")
    columns[2].metric("Importe (USD)", _number(found["amount_usd"], 2))
    columns[3].metric("Etiqueta real", found["real_label"].capitalize())
    if found.get("reasons"):
        st.subheader("Por qué el modelo le da ese riesgo")
        st.vega_lite_chart(_reasons_chart(found["reasons"]), width="stretch")
    for note in found["notes"]:
        st.caption(note)


def simulation() -> None:
    """Compare ways of creating alerts."""
    st.title("Simular las alertas")
    st.caption("Los costes son supuestos. Mover el control no cambia nada en el sistema.")
    by_threshold = st.radio(
        "Avisar", ["Desde una probabilidad", "Un número fijo al día"], horizontal=True
    )
    if by_threshold == "Desde una probabilidad":
        percent = st.slider("Probabilidad mínima (%)", 1, 99, 20)
        result = call("GET", "/simulation/threshold", params={"percent": percent})
    else:
        reviews = st.slider("Revisiones al día", 25, 1000, 150, step=25)
        result = call("GET", "/simulation/capacity", params={"daily_reviews": reviews})
    if result is None:
        return
    now, reference = result["result"], result["reference"]
    names = {
        "alerts_per_day": "Alertas al día",
        "precision_percent": "Precisión (%)",
        "recall_percent": "Detección (%)",
        "amount_found_percent": "Importe (%)",
    }
    for column, (key, name) in zip(st.columns(4), names.items(), strict=True):
        value, before = now[key], reference[key]
        if value is None:
            column.metric(name, "Sin alertas")
        else:
            change = _number(value - before, sign="+")
            column.metric(name, _number(value), change, delta_color="off")
    st.caption(
        f"Debajo, la diferencia con {result['reference_rule']}. Precisión: alertas que son "
        "fraude. Detección: fraudes con alerta. Importe: dinero defraudado con alerta."
    )
    costs = pd.DataFrame(
        {
            "Costes supuestos": [cost["scenario"] for cost in now["simulated_costs"]],
            result["rule"].capitalize(): [
                cost["relative_cost_percent"] for cost in now["simulated_costs"]
            ],
            result["reference_rule"]: [
                cost["relative_cost_percent"] for cost in reference["simulated_costs"]
            ],
        }
    )
    st.subheader("Coste simulado (100 = no revisar nada)")
    decimals = st.column_config.NumberColumn(format="localized")
    st.dataframe(costs, hide_index=True, column_config=dict.fromkeys(costs.columns[1:], decimals))


def main() -> None:
    """Show the chosen page."""
    st.set_page_config(page_title="BANKGUARD", layout="wide")
    st.sidebar.info(
        "Demostración educativa con datos públicos y anónimos. No es una solución bancaria "
        "certificada ni sirve para decidir sobre clientes."
    )
    st.navigation(
        [
            st.Page(chat, title="Analista", default=True),
            st.Page(transactions, title="Operaciones"),
            st.Page(simulation, title="Simulación"),
        ]
    ).run()


if __name__ == "__main__":
    main()
