"""Spanish number format and Markdown tables of the generated reports."""


def number(value: float, decimals: int = 0) -> str:
    """Format a number with a decimal comma."""
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def percent(value: float) -> str:
    """Format a proportion as a percentage with one decimal."""
    if 0 < value < 0.0005:
        return "< 0,1 %"  # A plain 0,0 % would suggest that there are none.
    return f"{number(value * 100, 1)} %"


def table(header: list[str], rows: list[list[str]]) -> str:
    """Build a Markdown table."""
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)
