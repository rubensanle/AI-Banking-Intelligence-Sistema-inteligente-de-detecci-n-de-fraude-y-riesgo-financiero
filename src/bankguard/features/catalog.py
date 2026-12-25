"""Definition of every variable offered to the models.

The catalog decides what a model may see. Identifiers, the raw time, the
approximate customer and the label are metadata: they are never features.
"""

from dataclasses import dataclass
from typing import Literal

from bankguard.data.catalog import (
    COUNT_COLUMNS,
    DELTA_COLUMNS,
    IDENTITY_COLUMNS,
    IEEE_CIS,
    MATCH_COLUMNS,
    VESTA_COLUMNS,
)

Kind = Literal["numeric", "categorical"]

# Basic: data that any bank has. Own: calculated here. Provider: calculated by the provider of
# the dataset, without a published formula.
ORIGINS = {
    "Operación": "basic",
    "Email": "basic",
    "Dispositivo": "basic",
    "Importe": "own",
    "Tiempo": "own",
    "Cliente": "own",
    "Tarjeta": "own",
    "Uso del dispositivo": "own",
    "Frecuencia": "own",
    "Ausencia": "own",
    "Identidad anónima": "provider",
    "Recuentos C": "provider",
    "Diferencias D": "provider",
    "Coincidencias M": "provider",
    "Vesta V": "provider",
}

METADATA = ("TransactionID", "client", "event_second", "history_days", "partition", "is_fraud")


@dataclass(frozen=True)
class Feature:
    """One variable. ``expression`` is empty when ``features.sql`` calculates it."""

    name: str
    group: str
    description: str
    expression: str = ""
    kind: Kind = "numeric"


def _engineered(group: str, **descriptions: str) -> list[Feature]:
    return [Feature(name, group, text) for name, text in descriptions.items()]


def _source(names: list[str], group: str, description: str) -> list[Feature]:
    return [Feature(n, group, description, f'"{n}"') for n in names]


def _category(name: str, group: str, description: str, expression: str) -> Feature:
    return Feature(name, group, description, expression, "categorical")


def _missing(names: list[str]) -> str:
    return " + ".join(f'("{name}" IS NULL)::INT' for name in names)


_IDENTITY = IEEE_CIS.tables[3].columns
_IDENTITY_NUMBERS = [name for name in IDENTITY_COLUMNS if _IDENTITY[name] == "DOUBLE"]
# id_30, id_31 and id_33 have hundreds of versions: they are grouped below.
_IDENTITY_TEXT = [
    name
    for name in IDENTITY_COLUMNS
    if _IDENTITY[name] == "VARCHAR" and name not in {"id_30", "id_31", "id_33"}
]

_OS_FAMILY = """
CASE WHEN id_30 ILIKE 'windows%' THEN 'windows' WHEN id_30 ILIKE 'ios%' THEN 'ios'
     WHEN id_30 ILIKE 'mac%' THEN 'macos' WHEN id_30 ILIKE 'android%' THEN 'android'
     WHEN id_30 ILIKE 'linux%' THEN 'linux' WHEN id_30 IS NOT NULL THEN 'other' END
"""
# The order matters: "samsung browser" and "chrome for android" mention several names.
_BROWSER_FAMILY = """
CASE WHEN id_31 ILIKE '%edge%' THEN 'edge' WHEN id_31 ILIKE '%samsung%' THEN 'samsung'
     WHEN id_31 ILIKE '%opera%' THEN 'opera' WHEN id_31 ILIKE '%firefox%' THEN 'firefox'
     WHEN id_31 ILIKE '%chrome%' THEN 'chrome' WHEN id_31 ILIKE '%safari%' THEN 'safari'
     WHEN id_31 ILIKE 'ie %' THEN 'internet explorer' WHEN id_31 IS NOT NULL THEN 'other' END
"""

FEATURES: tuple[Feature, ...] = (
    Feature("amount", "Operación", "Importe de la operación", "TransactionAmt"),
    *_engineered(
        "Importe",
        amount_cents="Parte decimal del importe",
        amount_sub_cent="1 si tiene más de dos decimales, compatible con cambio de divisa",
        amount_product_ratio_30d="Importe entre la media del mismo producto en 30 días",
    ),
    *_engineered(
        "Tiempo",
        hour="Hora del día, según el reloj del dataset",
        hour_sin="Hora como posición en un círculo (seno)",
        hour_cos="Hora como posición en un círculo (coseno)",
        weekday="Día dentro de un ciclo de siete; no se sabe cuál es lunes",
    ),
    *_engineered(
        "Cliente",
        client_count_1h="Operaciones del cliente en la hora anterior",
        client_count_24h="Operaciones del cliente en las 24 horas anteriores",
        client_count_7d="Operaciones del cliente en los 7 días anteriores",
        client_count_30d="Operaciones del cliente en los 30 días anteriores",
        client_amount_24h="Importe gastado por el cliente en las 24 horas anteriores",
        client_hours_since_previous="Horas desde su operación anterior, hasta 30 días",
        client_amount_mean_30d="Importe medio del cliente en 30 días",
        client_amount_max_30d="Importe máximo del cliente en 30 días",
        client_amount_ratio_30d="Importe entre el importe medio del cliente",
        client_amount_deviation_30d="Desviaciones típicas respecto a su media, con dos o más",
        client_same_amount_30d="Operaciones anteriores del cliente con el mismo importe",
        client_new_product="1 si el cliente no había usado ese producto en 30 días",
        client_new_device="1 si el cliente no había usado ese dispositivo en 30 días",
        client_new_email="1 si el cliente no había usado ese dominio de email en 30 días",
    ),
    *_engineered(
        "Tarjeta",
        card_count_1h="Operaciones de la tarjeta en la hora anterior",
        card_count_24h="Operaciones de la tarjeta en las 24 horas anteriores",
        card_clients_24h="Clientes distintos de la tarjeta en las 24 horas anteriores",
        card_hours_since_previous="Horas desde la operación anterior de la tarjeta",
        card_amount_ratio_30d="Importe entre el importe medio de la tarjeta en 30 días",
        card_new_address="1 si la tarjeta no había usado esa dirección en 30 días",
    ),
    *_engineered(
        "Uso del dispositivo",
        device_count_24h="Operaciones del dispositivo en las 24 horas anteriores",
        device_cards_24h="Tarjetas distintas del dispositivo en las 24 horas anteriores",
    ),
    *_engineered(
        "Frecuencia",
        card_share_30d="Parte de las operaciones de 30 días que son de esa tarjeta",
        address_share_30d="Parte de las operaciones de 30 días que son de esa dirección",
        email_share_30d="Parte de las operaciones de 30 días que son de ese dominio",
        device_share_30d="Parte de las operaciones de 30 días que son de ese dispositivo",
    ),
    *_engineered("Email", emails_match="1 si comprador y destinatario usan el mismo dominio"),
    _category("purchaser_email", "Email", "Dominio del comprador, corregido", "purchaser_email"),
    _category("recipient_email", "Email", "Dominio del destinatario, corregido", "recipient_email"),
    _category("product", "Operación", "Código de producto", "ProductCD"),
    _category("card_network", "Operación", "Red de la tarjeta", "card4"),
    _category(
        "card_type",
        "Operación",
        "Débito, crédito o cargo; vacío si es ambiguo",
        "nullif(card6, 'debit or credit')",
    ),
    *_source(["card2", "card3", "card5"], "Operación", "Atributo anonimizado"),
    Feature("country_code", "Operación", "País codificado", "addr2"),
    *_source(["dist1", "dist2"], "Operación", "Distancia entre ubicaciones; atribuido"),
    _category("device_type", "Dispositivo", "Ordenador o móvil", "DeviceType"),
    _category("os_family", "Dispositivo", "Familia del sistema operativo", _OS_FAMILY),
    _category("browser_family", "Dispositivo", "Familia del navegador", _BROWSER_FAMILY),
    Feature(
        "screen_pixels",
        "Dispositivo",
        "Píxeles de la pantalla",
        "try_cast(split_part(id_33, 'x', 1) AS DOUBLE) * try_cast(split_part(id_33, 'x', 2) "
        "AS DOUBLE)",
    ),
    *_source(_IDENTITY_NUMBERS, "Identidad anónima", "Atributo numérico anonimizado"),
    *(_category(n, "Identidad anónima", "Atributo anonimizado", n) for n in _IDENTITY_TEXT),
    Feature("has_identity", "Ausencia", "1 si hay datos de identidad", "has_identity::INT"),
    Feature("missing_deltas", "Ausencia", "Columnas D ausentes", _missing(DELTA_COLUMNS)),
    Feature("missing_matches", "Ausencia", "Columnas M ausentes", _missing(MATCH_COLUMNS)),
    *_source(COUNT_COLUMNS, "Recuentos C", "Recuento del proveedor; atribuido"),
    *(
        # A negative number of days since an event is impossible: it is treated as missing.
        Feature(
            n, "Diferencias D", "Días entre eventos; atribuido", f"CASE WHEN {n} >= 0 THEN {n} END"
        )
        for n in DELTA_COLUMNS
        if n != "D9"  # The hour of the day divided by 24, which `hour` already gives.
    ),
    *(
        Feature(
            n,
            "Coincidencias M",
            "1 si coinciden los datos",
            f"CASE {n} WHEN 'T' THEN 1 WHEN 'F' THEN 0 END",
        )
        for n in MATCH_COLUMNS
        if n != "M4"
    ),
    _category("M4", "Coincidencias M", "Tipo de coincidencia", "M4"),
    *_source(VESTA_COLUMNS, "Vesta V", "Variable derivada por Vesta"),
)

# Columns read only to calculate other features, or left out on purpose.
NOT_OFFERED = {
    "TransactionID": "Clave de la operación",
    "TransactionDT": "Un modelo memorizaría el periodo",
    "isFraud": "Es el objetivo",
    "card1": "Identifica la tarjeta; se usan su historial y su frecuencia",
    "addr1": "Identifica la zona; se usa su frecuencia",
    "D9": "Equivale a la hora del día",
    "DeviceInfo": "Miles de modelos; se usan su historial y su frecuencia",
    "id_30": "Versiones; se agrupan en la familia del sistema",
    "id_31": "Versiones; se agrupan en la familia del navegador",
    "id_33": "Texto; se convierte en píxeles",
}
