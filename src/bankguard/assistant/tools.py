"""The only things that the assistant can do. All of them read; none changes anything."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bankguard.core.config import Settings
from bankguard.core.exceptions import BankGuardError, NotFoundError
from bankguard.services.explanations import Explanations
from bankguard.services.queries import Answer, Queries, Segment, Status

# Limits that the language model cannot be forced to respect: they are checked here.
_UNSUPPORTED = {"title", "default", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"}


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoArguments(_Arguments):
    """A tool without options."""


class SegmentArguments(_Arguments):
    """Options of ``fraud_by_segment``."""

    segment: Segment = Field(description="Característica por la que se agrupan las operaciones")


class RiskiestArguments(_Arguments):
    """Options of ``riskiest_transactions``."""

    count: Literal[1, 3, 5, 10, 20] = Field(description="Cuántas operaciones")
    day: int | None = Field(ge=0, le=400, description="Día relativo, o null para todos")
    status: Status = Field(description="Estado simulado de la revisión; 'any' para cualquiera")


class TransactionArguments(_Arguments):
    """Options of ``explain_transaction``."""

    transaction_id: int = Field(ge=1, le=2**31 - 1, description="Identificador de la operación")


class FeaturesArguments(_Arguments):
    """Options of ``important_features``."""

    count: Literal[5, 10, 20] = Field(description="Cuántas variables")


class ThresholdArguments(_Arguments):
    """Options of ``simulate_threshold``."""

    threshold_percent: float = Field(
        ge=0.1, le=99.9, description="Probabilidad desde la que se avisa, en %, de 0,1 a 99,9"
    )


class CapacityArguments(_Arguments):
    """Options of ``simulate_capacity``."""

    daily_reviews: int = Field(ge=1, le=3000, description="Revisiones al día, de 1 a 3000")


class Services:
    """What the tools use."""

    def __init__(self, settings: Settings) -> None:
        """Prepare the queries and the model. Nothing is loaded until it is needed."""
        self.queries = Queries(settings.database)
        self.explanations = Explanations(settings)

    def explain(self, transaction_id: int) -> Answer:
        """Return a transaction with its reasons, calculated now if they are not stored."""
        result = self.queries.transaction(transaction_id)
        if result.get("period") == "test" and not result["reasons"]:
            result["reasons"] = self.explanations.explain(transaction_id, 5)["reasons"]
        elif result.get("period") is not None and not result["reasons"]:
            result["notes"].append(
                "No hay factores: solo se explican las operaciones del periodo de prueba."
            )
        return result


@dataclass(frozen=True)
class Tool:
    """An authorised action, with its description for the language model."""

    name: str
    description: str
    arguments: type[_Arguments]
    run: Callable[[Services, Any], Answer]

    def definition(self) -> dict[str, Any]:
        """Return the definition in the format of the Claude API."""
        schema = self.arguments.model_json_schema()
        properties = {
            name: _supported(value) for name, value in schema.get("properties", {}).items()
        }
        return {
            "name": self.name,
            "description": self.description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        }


def _supported(schema: dict[str, Any]) -> dict[str, Any]:
    result = {name: value for name, value in schema.items() if name not in _UNSUPPORTED}
    if "anyOf" in result:
        result["anyOf"] = [_supported(option) for option in result["anyOf"]]
    return result


TOOLS = (
    Tool(
        "platform_overview",
        "Totales de los datos (operaciones, fraudes, importes), periodos en los que se evaluó el "
        "modelo, niveles de riesgo y avisos sobre lo que es simulado. Úsala para preguntas "
        "generales o para saber qué hay disponible.",
        NoArguments,
        lambda services, _: services.queries.overview(),
    ),
    Tool(
        "fraud_by_segment",
        "Operaciones, fraudes, tasa e importe defraudado de cada categoría de una característica: "
        "producto, tarjeta, dispositivo, proveedor de email, hora, tramo de importe o semana. "
        "Usa todo el histórico con etiquetas.",
        SegmentArguments,
        lambda services, chosen: services.queries.fraud_by_segment(chosen.segment),
    ),
    Tool(
        "riskiest_transactions",
        "Operaciones con mayor probabilidad de fraude según el modelo, en el periodo de prueba "
        "(días 161 a 182), con sus tres factores principales. Se puede elegir un día o un estado "
        "de revisión.",
        RiskiestArguments,
        lambda services, chosen: services.queries.riskiest(chosen.count, chosen.day, chosen.status),
    ),
    Tool(
        "explain_transaction",
        "Datos de una operación, probabilidad que le da el modelo y los cinco factores (SHAP) que "
        "más influyeron. Úsala para saber por qué una operación es sospechosa o no.",
        TransactionArguments,
        lambda services, chosen: services.explain(chosen.transaction_id),
    ),
    Tool(
        "important_features",
        "Variables que más pesan en el modelo, de media, y qué parte del peso no tiene significado "
        "publicado.",
        FeaturesArguments,
        lambda services, chosen: services.queries.important_features(chosen.count),
    ),
    Tool(
        "model_performance",
        "Calidad del modelo por periodo y por semana: PR-AUC, precisión, detección, falsos "
        "positivos y estabilidad (PSI). Úsala para saber cómo ha evolucionado.",
        NoArguments,
        lambda services, _: services.queries.performance(),
    ),
    Tool(
        "simulate_threshold",
        "Qué habría pasado en el periodo de prueba avisando desde una probabilidad dada: alertas, "
        "fraudes detectados y perdidos, falsas alarmas y coste simulado, comparado con 100 "
        "revisiones al día. No cambia nada en el sistema.",
        ThresholdArguments,
        lambda services, chosen: services.queries.simulate(
            threshold_percent=chosen.threshold_percent
        ),
    ),
    Tool(
        "simulate_capacity",
        "Lo mismo que simulate_threshold, pero revisando cada día un número fijo de operaciones.",
        CapacityArguments,
        lambda services, chosen: services.queries.simulate(daily_reviews=chosen.daily_reviews),
    ),
)
_BY_NAME = {tool.name: tool for tool in TOOLS}


@dataclass(frozen=True)
class Outcome:
    """What a tool returned: a result, or the reason why there is none."""

    content: str
    data: Answer | None

    @property
    def is_error(self) -> bool:
        """Whether the tool could not answer."""
        return self.data is None


def execute(services: Services, name: str, arguments: object) -> Outcome:
    """Run an authorised tool. Failures are answers too, without internal details."""
    tool = _BY_NAME.get(name)
    if tool is None:
        return Outcome(f"La herramienta '{name}' no existe.", None)
    try:
        chosen = tool.arguments.model_validate(arguments)
        data = tool.run(services, chosen)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, error['loc']))}: {error['msg']}"
            for error in exc.errors(include_input=False, include_url=False)
        )
        return Outcome(f"Argumentos no válidos. {problems}", None)
    except NotFoundError as exc:
        return Outcome(f"No existe: {exc}", None)
    except BankGuardError:
        return Outcome("La consulta no está disponible ahora mismo.", None)
    return Outcome(json.dumps(data, ensure_ascii=False, default=str), data)
