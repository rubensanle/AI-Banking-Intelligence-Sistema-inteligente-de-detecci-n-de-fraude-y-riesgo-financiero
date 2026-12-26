"""Questions that the platform can answer about its data and its model.

Each function runs one predefined query with the read-only role. Users, and the assistant,
only choose values from closed lists or numbers, which travel as parameters and never as SQL.
Every answer says what it is made of: data, results of the model or simulation.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Literal, get_args

import psycopg
from psycopg.rows import dict_row

from bankguard.core.config import DatabaseSettings
from bankguard.core.exceptions import NotFoundError, WarehouseError
from bankguard.warehouse.database import connect

Answer = dict[str, Any]
Segment = Literal[
    "product",
    "card type",
    "card network",
    "device type",
    "operating system",
    "purchaser email provider",
    "hour of day",
    "amount",
    "week",
]
Period = Literal["test", "validation", "period_3", "period_2"]
Status = Literal["any", "Pendiente", "En revisión", "Fraude confirmado", "Descartada"]
SEGMENTS: tuple[Segment, ...] = get_args(Segment)

DATA = "Datos del dataset IEEE-CIS, públicos y anónimos."
MODEL = "Resultados del modelo sobre operaciones que no había visto al aprender."
SIMULATION = (
    "Simulación. Los costes son supuestos de configs/economics.yaml, no datos ni ahorros reales."
)
REFERENCE_CAPACITY = 100
TIMEOUT_MS = 15_000
MAX_LISTED = 20

# These two are not in the aggregated table.
_AMOUNTS = """
    SELECT band AS category, count(*) AS transactions, count(*) FILTER (WHERE is_fraud) AS frauds,
           sum(amount) FILTER (WHERE is_fraud) AS fraud_amount
    FROM (
        SELECT is_fraud, amount,
               CASE WHEN amount < 50 THEN '0-50 USD' WHEN amount < 200 THEN '50-200 USD'
                    WHEN amount < 500 THEN '200-500 USD' ELSE '500 USD o más' END AS band
        FROM marts.fct_transactions WHERE is_fraud IS NOT NULL
    ) AS banded
    GROUP BY band ORDER BY min(amount)
"""
_WEEKS = """
    SELECT 'semana ' || d.week_number AS category, sum(a.transactions) AS transactions,
           sum(a.frauds) AS frauds, sum(a.fraud_amount) AS fraud_amount
    FROM marts.agg_daily AS a INNER JOIN marts.dim_day AS d USING (day_number)
    WHERE a.frauds IS NOT NULL
    GROUP BY d.week_number ORDER BY d.week_number
"""
_SEGMENTS = """
    SELECT category, transactions, frauds, fraud_amount FROM marts.agg_segments
    WHERE segment = %(segment)s
    ORDER BY frauds::numeric / transactions DESC, category
    LIMIT 30
"""


def _plain(value: Any) -> Any:  # noqa: ANN401
    return float(value) if isinstance(value, Decimal) else value


def _percent(part: float, whole: float) -> float | None:
    return round(100 * float(part) / float(whole), 2) if whole else None


class Queries:
    """The authorised queries, over one database."""

    def __init__(self, database: DatabaseSettings) -> None:
        """Keep the connection settings. Each query opens its own connection."""
        self._database = database

    def _run(self, query: str, values: Mapping[str, object] | None = None) -> list[Answer]:
        try:
            with connect(self._database, "reader") as connection:
                connection.read_only = True
                connection.execute(f"SET statement_timeout = {TIMEOUT_MS}".encode())
                with connection.cursor(row_factory=dict_row) as cursor:
                    rows = cursor.execute(query.encode(), values).fetchall()
        except psycopg.Error as exc:
            # The detail stays in the exception chain: it may describe the database.
            raise WarehouseError("The query failed. Are the marts built?") from exc
        return [{name: _plain(value) for name, value in row.items()} for row in rows]

    def overview(self) -> Answer:
        """Describe the data, the periods of the model and what is simulated."""
        totals = self._run(
            "SELECT count(*) AS transactions, count(*) FILTER (WHERE is_fraud) AS frauds, "
            "sum(amount) AS amount, sum(amount) FILTER (WHERE is_fraud) AS fraud_amount, "
            "min(day_number) AS first_day, max(day_number) AS last_day "
            "FROM marts.fct_transactions WHERE is_fraud IS NOT NULL"
        )[0]
        periods = self._run(
            "SELECT period, period_name, use, first_day, last_day "
            "FROM marts.dim_period ORDER BY period_order"
        )
        levels = self._run(
            "SELECT risk_level, minimum_probability, action FROM marts.dim_risk ORDER BY risk_order"
        )
        for level in levels:
            level["minimum_probability_percent"] = 100 * level.pop("minimum_probability")
        return {
            "nature": DATA,
            "transactions": totals["transactions"],
            "frauds": totals["frauds"],
            "fraud_rate_percent": _percent(totals["frauds"], totals["transactions"]),
            "amount_usd": round(totals["amount"]),
            "fraud_amount_usd": round(totals["fraud_amount"]),
            "days": [totals["first_day"], totals["last_day"]],
            "model_periods": periods,
            "risk_levels": levels,
            "notes": [
                "Los días son relativos: el dataset no publica fechas.",
                "Los códigos de producto (C, H, R, S, W) no tienen significado publicado.",
                "El estado de las revisiones es simulado: nadie ha investigado las operaciones.",
                "El modelo solo propone un orden de revisión. No bloquea operaciones.",
            ],
        }

    def fraud_by_segment(self, segment: Segment) -> Answer:
        """Compare the fraud rate of the categories of a segment."""
        if segment not in SEGMENTS:
            raise NotFoundError(f"Unknown segment. Available: {', '.join(SEGMENTS)}")
        query = {"amount": _AMOUNTS, "week": _WEEKS}.get(segment, _SEGMENTS)
        rows = self._run(query, {"segment": segment})
        return {
            "nature": DATA,
            "segment": segment,
            "categories": [
                {
                    "category": row["category"],
                    "transactions": row["transactions"],
                    "frauds": row["frauds"],
                    "fraud_rate_percent": _percent(row["frauds"], row["transactions"]),
                    "fraud_amount_usd": round(row["fraud_amount"] or 0),
                }
                for row in rows
            ],
            "notes": [
                "Todas las operaciones con etiqueta, no solo las del periodo de prueba.",
                "Una tasa alta no demuestra la causa ni permite juzgar a una persona.",
            ],
        }

    def riskiest(self, count: int, day: int | None = None, status: Status = "any") -> Answer:
        """List the transactions of the test period with most risk."""
        rows = self._run(
            """
            SELECT transaction_id, day_number AS day, round(amount, 2) AS amount_usd,
                   round(100 * probability::numeric, 1) AS probability_percent, risk_level,
                   simulated_status, main_reasons
            FROM marts.fct_scores
            WHERE period = 'test' AND (%(day)s::integer IS NULL OR day_number = %(day)s)
              AND (%(status)s = 'any' OR simulated_status = %(status)s)
            ORDER BY probability DESC, transaction_id
            LIMIT %(count)s
            """,
            {"day": day, "status": status, "count": min(max(count, 1), MAX_LISTED)},
        )
        return {
            "nature": MODEL,
            "transactions": rows,
            "notes": [
                "Periodo de prueba: días 161 a 182." if not rows else "Solo el periodo de prueba.",
                "El estado de revisión es simulado.",
            ],
        }

    def transaction(self, transaction_id: int) -> Answer:
        """Return the data, the prediction and the stored reasons of a transaction.

        Raises:
            NotFoundError: If it does not exist.
        """
        rows = self._run(
            """
            SELECT t.transaction_id, t.day_number AS day, t.hour_of_day AS hour,
                   round(t.amount, 2) AS amount_usd, t.product_code AS product, c.card_type,
                   d.device_type, t.is_fraud, s.period, s.risk_level, s.daily_rank,
                   round(100 * s.probability::numeric, 1) AS probability_percent,
                   s.is_alert, s.simulated_status
            FROM marts.fct_transactions AS t
            INNER JOIN marts.dim_card AS c USING (card_key)
            INNER JOIN marts.dim_device AS d USING (device_key)
            LEFT JOIN marts.fct_scores AS s USING (transaction_id)
            WHERE t.transaction_id = %(id)s
            """,
            {"id": transaction_id},
        )
        if not rows:
            raise NotFoundError(f"There is no transaction {transaction_id}")
        row = rows[0]
        label = {True: "fraude", False: "legítima", None: "sin etiqueta"}[row.pop("is_fraud")]
        result: Answer = {"nature": f"{DATA} {MODEL}", "real_label": label, **row}
        if row["period"] is None:
            result["notes"] = [
                "El modelo no la ha evaluado: "
                + (
                    "no tiene etiqueta con la que comprobar el resultado."
                    if label == "sin etiqueta"
                    else "es de las semanas con las que aprendió."
                )
            ]
            return result
        result["reasons"] = self._run(
            "SELECT position, label, feature_group AS group, interpretable, value, contribution, "
            "CASE WHEN contribution > 0 THEN 'sube' ELSE 'baja' END AS effect "
            "FROM marts.fct_reasons WHERE transaction_id = %(id)s ORDER BY position",
            {"id": transaction_id},
        )
        result["notes"] = [
            "Los factores explican al modelo, no demuestran que haya fraude.",
            "La contribución está en log-odds: positiva sube el riesgo, negativa lo baja.",
            "Los factores no interpretables son códigos del proveedor sin significado publicado.",
            "La etiqueta real se conoció después. El modelo no la usa.",
            "El estado de revisión es simulado.",
        ]
        return result

    def important_features(self, count: int) -> Answer:
        """List what weighs most in the model, on average."""
        rows = self._run(
            "SELECT label, description, feature_group AS group, interpretable, "
            "round(100 * weight, 2) AS weight_percent "
            "FROM marts.dim_feature ORDER BY weight DESC, feature LIMIT %(count)s",
            {"count": min(max(count, 1), MAX_LISTED)},
        )
        hidden = self._run(
            "SELECT round(100 * sum(weight) FILTER (WHERE NOT interpretable), 1) AS share "
            "FROM marts.dim_feature"
        )[0]["share"]
        return {
            "nature": MODEL,
            "features": rows,
            "weight_without_published_meaning_percent": hidden,
            "notes": [
                "El peso es el tamaño medio de las contribuciones SHAP en el periodo de prueba.",
                "Peso no significa causa.",
            ],
        }

    def performance(self) -> Answer:
        """Return the quality of the model in each period and in each week."""
        periods = self._run(
            """
            SELECT p.period, p.period_name, p.use, round(p.pr_auc, 3) AS pr_auc,
                   round(p.pr_auc_low, 3) AS pr_auc_low, round(p.pr_auc_high, 3) AS pr_auc_high,
                   round(p.roc_auc, 3) AS roc_auc,
                   round(100 * c."precision", 1) AS precision_percent,
                   round(100 * c.recall, 1) AS recall_percent,
                   round(100 * c.false_positive_rate, 1) AS false_positive_rate_percent
            FROM marts.dim_period AS p
            INNER JOIN marts.agg_capacities AS c USING (period)
            WHERE c.daily_capacity = %(capacity)s
            ORDER BY p.period_order
            """,
            {"capacity": REFERENCE_CAPACITY},
        )
        weeks = self._run(
            "SELECT week_number AS week, period, transactions, round(pr_auc, 3) AS pr_auc, "
            "round(psi, 3) AS psi, "
            "round(100 * recall, 1) AS recall_percent, "
            'round(100 * "precision", 1) AS precision_percent '
            "FROM marts.agg_model_weeks ORDER BY week_number"
        )
        return {
            "nature": MODEL,
            "daily_reviews": REFERENCE_CAPACITY,
            "periods": periods,
            "weeks": weeks,
            "notes": [
                "PR-AUC: calidad del orden. 1 es perfecto; el azar, la tasa de fraude.",
                "PSI: cambio de las puntuaciones respecto a validación. Se vigila desde 0,1.",
                "La última semana solo tiene un día.",
            ],
        }

    def simulate(
        self, *, threshold_percent: float | None = None, daily_reviews: int | None = None
    ) -> Answer:
        """Say what would happen in the test period with another rule to create alerts.

        Give one of the two: a minimum probability, or a number of reviews each day.
        """
        if (threshold_percent is None) == (daily_reviews is None):
            raise ValueError("Give a threshold or a number of reviews, not both")
        if threshold_percent is None:
            result = self._alerts("daily_rank <= %(value)s", daily_reviews or 0)
            rule = f"{daily_reviews} revisiones al día"
        else:
            result = self._alerts("probability >= %(value)s", threshold_percent / 100)
            rule = f"avisar desde una probabilidad del {threshold_percent:g} %"
        return {
            "nature": f"{MODEL} {SIMULATION}",
            "rule": rule,
            "result": result,
            "reference_rule": f"{REFERENCE_CAPACITY} revisiones al día",
            "reference": self._alerts("daily_rank <= %(value)s", REFERENCE_CAPACITY),
            "notes": [
                "Periodo de prueba, con las etiquetas reales.",
                "El coste relativo compara con no revisar nada (100 %). Menos es mejor.",
                "Es una comparación histórica, no una previsión ni un cambio en el sistema.",
            ],
        }

    def _alerts(self, condition: str, value: float) -> Answer:
        row = self._run(
            f"""
            SELECT count(*) AS transactions, count(DISTINCT day_number) AS days,
                   count(*) FILTER (WHERE is_fraud) AS frauds,
                   count(*) FILTER (WHERE {condition}) AS alerts,
                   count(*) FILTER (WHERE {condition} AND is_fraud) AS found,
                   sum(amount) FILTER (WHERE is_fraud) AS fraud_amount,
                   coalesce(sum(amount) FILTER (WHERE {condition} AND is_fraud), 0) AS found_amount
            FROM marts.fct_scores WHERE period = 'test'
            """,
            {"value": value},
        )[0]
        false_alarms = row["alerts"] - row["found"]
        costs = []
        for scenario in self._run("SELECT * FROM marts.dim_scenario ORDER BY scenario"):
            loss = row["fraud_amount"] + scenario["fraud_fee"] * row["frauds"]
            reviewed = row["found_amount"] + scenario["fraud_fee"] * row["found"]
            total = (
                loss
                - scenario["recovered_share"] * reviewed
                + scenario["review_cost"] * row["alerts"]
                + scenario["false_alarm_cost"] * false_alarms
            )
            costs.append(
                {
                    "scenario": scenario["scenario_name"],
                    "simulated_cost_usd": round(total),
                    "relative_cost_percent": _percent(total, loss),
                }
            )
        return {
            "alerts": row["alerts"],
            "alerts_per_day": round(row["alerts"] / row["days"], 1),
            "frauds_found": row["found"],
            "frauds_missed": row["frauds"] - row["found"],
            "false_alarms": false_alarms,
            "precision_percent": _percent(row["found"], row["alerts"]),
            "recall_percent": _percent(row["found"], row["frauds"]),
            "amount_found_percent": _percent(row["found_amount"], row["fraud_amount"]),
            "false_positive_rate_percent": _percent(
                false_alarms, row["transactions"] - row["frauds"]
            ),
            "simulated_costs": costs,
        }
