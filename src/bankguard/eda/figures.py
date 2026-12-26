"""Static figures of the exploratory analysis.

Each function receives data already measured by ``profiling`` and returns a
Matplotlib figure. Labels are in Spanish because the figures go into the report.
"""

from collections.abc import Callable, Sequence
from functools import wraps
from typing import Any

import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, PercentFormatter
from numpy.typing import NDArray

# Validated for colour-blind readers; each hue always means the same thing.
LEGITIMATE, FRAUD = "#257de0", "#f47230"
TRAIN, TEST = "#00b894", "#6a4ce2"
SINGLE = LEGITIMATE
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
SEQUENTIAL = LinearSegmentedColormap.from_list("blues", ["#ffffff", "#84b9f3", "#0e3d7e"])
# Values of a feature, from low to high. Neither end means fraud.
_LOW_HIGH = LinearSegmentedColormap.from_list("low_high", ["#9dc8f7", "#6a4ce2", "#2a1a66"])

STYLE: Any = {
    "figure.facecolor": "white",
    "figure.constrained_layout.use": True,
    "font.size": 9,
    "text.color": INK,
    "axes.labelcolor": MUTED,
    "axes.titlesize": 10,
    "axes.titlelocation": "left",
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.edgecolor": GRID,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "legend.frameon": False,
}
_THOUSANDS = FuncFormatter(lambda value, _: f"{value:,.0f}".replace(",", "."))


_TWO_DECIMALS = FuncFormatter(lambda value, _: f"{value:.2f}".replace(".", ","))
_ONE_DECIMAL = FuncFormatter(lambda value, _: f"{value:.1f}".replace(".", ","))


def _percent(value: float, decimals: int = 1) -> str:
    return f"{value * 100:.{decimals}f} %".replace(".", ",")


def _styled[**P](draw: Callable[P, Figure]) -> Callable[P, Figure]:
    """Apply the common style while a figure is drawn, without changing global state."""

    @wraps(draw)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> Figure:
        with mpl.rc_context(STYLE):
            return draw(*args, **kwargs)

    return wrapper


def _figure(
    rows: int = 1, columns: int = 1, *, size: tuple[float, float]
) -> tuple[Figure, list[Axes]]:
    figure = Figure(figsize=size)
    return figure, np.atleast_1d(np.asarray(figure.subplots(rows, columns))).ravel().tolist()


def _rate_bars(axis: Axes, labels: Sequence[str], frame: pd.DataFrame, overall: float) -> None:
    """Draw horizontal fraud rates with their interval and the overall rate."""
    positions = np.arange(len(frame))
    axis.barh(positions, frame["fraud_rate"], height=0.55, color=SINGLE)
    axis.hlines(positions, frame["ci_low"], frame["ci_high"], color=INK, linewidth=1)
    axis.axvline(overall, color=MUTED, linewidth=1)
    for position, rate, high in zip(positions, frame["fraud_rate"], frame["ci_high"], strict=True):
        # Below the average, the label goes after the reference line to avoid crossing it.
        start = max(high, overall) if rate < overall else high
        axis.annotate(
            _percent(rate), (start, position), xytext=(5, 0), textcoords="offset points",
            va="center",
        )  # fmt: skip
    axis.set_yticks(positions, labels, color=INK)
    # Room for at least five rows, so that two bars do not look heavier than five.
    axis.set_ylim(max(len(frame), 5) - 0.5, -0.5)
    axis.set_xticks([])
    axis.spines["bottom"].set_visible(False)
    axis.set_xlim(0, float(frame["ci_high"].max()) * 1.22)


@_styled
def missing_train_test(profile: pd.DataFrame) -> Figure:
    """Compare the share of missing values of each business column in both splits."""
    data = profile[(profile[["missing_train", "missing_test"]] > 0.05).any(axis=1)]
    data = data.sort_values("missing_train")
    figure, (axis,) = _figure(size=(6.6, 0.185 * len(data) + 0.9))
    positions = np.arange(len(data))
    low = data[["missing_train", "missing_test"]].min(axis=1)
    high = data[["missing_train", "missing_test"]].max(axis=1)
    axis.hlines(positions, low, high, color="#bdbdbd", linewidth=2, zorder=1)
    for column, colour, label in (
        ("missing_train", TRAIN, "Train"),
        ("missing_test", TEST, "Test"),
    ):
        axis.scatter(
            data[column], positions, s=34, color=colour, edgecolor="white", label=label, zorder=2
        )
    axis.set_yticks(positions, data["column"].tolist(), color=INK, fontsize=8)
    axis.set_ylim(-0.8, len(data) - 0.2)
    axis.set_xlim(-0.02, 1.02)
    axis.xaxis.set_major_formatter(PercentFormatter(1, symbol=" %"))
    axis.grid(axis="x")
    axis.set_xlabel("Valores ausentes")
    axis.legend(loc="lower right")
    return figure


@_styled
def amount_distribution(legitimate: NDArray[np.float64], fraud: NDArray[np.float64]) -> Figure:
    """Compare the shape of the amounts of both classes on a logarithmic scale."""
    figure, (axis,) = _figure(size=(6.6, 2.9))
    bins = np.geomspace(1, 10_000, 45).tolist()
    for values, colour, label in (
        (legitimate, LEGITIMATE, "Legítimas"),
        (fraud, FRAUD, "Fraude"),
    ):
        weights = np.full(values.size, 1 / values.size)
        axis.hist(
            values, bins=bins, weights=weights, histtype="step", linewidth=2, color=colour,
            label=label,
        )  # fmt: skip
    axis.set_xscale("log")
    axis.xaxis.set_major_formatter(_THOUSANDS)
    axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0, symbol=" %"))
    axis.grid(axis="y")
    axis.set_xlabel("Importe de la operación (escala logarítmica)")
    axis.set_ylabel("Operaciones de cada clase")
    axis.legend(loc="upper right")
    return figure


@_styled
def amount_deciles(deciles: pd.DataFrame, overall: float) -> Figure:
    """Show that the fraud rate and the money at stake follow different patterns."""
    figure, (left, right) = _figure(1, 2, size=(6.6, 3.2))
    labels = [
        f"{low:,.0f}-{high:,.0f}".replace(",", ".")
        for low, high in zip(deciles["lowest"], deciles["highest"], strict=True)
    ]
    _rate_bars(left, labels, deciles, overall)
    left.set_title("Tasa de fraude")
    positions = np.arange(len(deciles))
    right.barh(positions, deciles["fraud_amount_share"], height=0.55, color=FRAUD)
    for position, share in zip(positions, deciles["fraud_amount_share"], strict=True):
        right.annotate(
            _percent(share), (share, position), xytext=(4, 0), textcoords="offset points",
            va="center",
        )  # fmt: skip
    right.set_yticks([])
    right.set_ylim(left.get_ylim())  # Both panels share the rows.
    right.set_xticks([])
    right.spines["bottom"].set_visible(False)
    right.set_xlim(0, float(deciles["fraud_amount_share"].max()) * 1.22)
    right.set_title("Parte del importe defraudado")
    return figure


@_styled
def over_time(frame: pd.DataFrame, overall: float, label: str) -> Figure:
    """Show volume and fraud rate against time, each one on its own axis."""
    figure, (top, bottom) = _figure(2, 1, size=(6.6, 3.9))
    x = frame["segment"].to_numpy(dtype=float)
    top.bar(x, frame["transactions"], width=0.7, color="#9dc8f7")
    top.yaxis.set_major_formatter(_THOUSANDS)
    top.set_title("Operaciones")
    bottom.fill_between(x, frame["ci_low"], frame["ci_high"], color=SINGLE, alpha=0.18, linewidth=0)
    bottom.plot(x, frame["fraud_rate"], color=SINGLE, linewidth=2)
    bottom.axhline(overall, color=MUTED, linewidth=1)
    bottom.yaxis.set_major_formatter(PercentFormatter(1, decimals=0, symbol=" %"))
    bottom.set_ylim(0, float(frame["ci_high"].max()) * 1.08)
    bottom.set_title(
        f"Tasa de fraude e intervalo del 95 % (línea gris: media, {_percent(overall)})"
    )
    bottom.set_xlabel(label)
    for axis in (top, bottom):
        axis.grid(axis="y")
        axis.set_xlim(x[0] - 0.7, x[-1] + 0.7)
        axis.set_xticks(x[::3], [f"{value:.0f}" for value in x[::3]])
    return figure


@_styled
def segments(panels: dict[str, tuple[list[str], pd.DataFrame]], overall: float) -> Figure:
    """Show the fraud rate of several segmentations, one panel each."""
    rows = (len(panels) + 1) // 2
    figure, axes = _figure(rows, 2, size=(6.6, 2.15 * rows))
    for axis, (title, (labels, frame)) in zip(axes, panels.items(), strict=False):
        _rate_bars(axis, labels, frame, overall)
        axis.set_title(title)
    for axis in axes[len(panels) :]:
        axis.set_visible(False)
    return figure


@_styled
def after_fraud(frame: pd.DataFrame, overall: float) -> Figure:
    """Show the fraud rate by time since the last labelled fraud."""
    figure, (axis,) = _figure(size=(6.6, 2.5))
    _rate_bars(axis, frame["since_last_fraud"].tolist(), frame, overall)
    return figure


@_styled
def strongest_columns(auc: pd.DataFrame, count: int = 20) -> Figure:
    """Show the numeric columns that order fraud best on their own."""
    data = auc.head(count)
    figure, (axis,) = _figure(size=(6.6, 0.2 * count + 0.8))
    positions = np.arange(len(data))
    axis.hlines(positions, 0.5, data["auc"], color="#9dc8f7", linewidth=2)
    axis.scatter(data["auc"], positions, s=38, color=SINGLE, zorder=2)
    axis.axvline(0.5, color=MUTED, linewidth=1)
    labels = [
        f"{name}  ({coverage * 100:.0f} %)"
        for name, coverage in zip(data["column"], data["coverage"], strict=True)
    ]
    axis.set_yticks(positions, labels, color=INK, fontsize=8)
    axis.invert_yaxis()
    axis.set_xlim(0.2, 0.8)
    axis.grid(axis="x")
    axis.xaxis.set_major_formatter(_ONE_DECIMAL)
    axis.set_xlabel("AUC de la variable por sí sola; entre paréntesis, filas con dato")
    return figure


@_styled
def relevant_features(measures: pd.DataFrame, count: int = 25) -> Figure:
    """Show the features that order the frauds of a later period best."""
    data = measures.head(count)
    figure, (axis,) = _figure(size=(6.6, 0.2 * count + 0.8))
    positions = np.arange(len(data))
    axis.hlines(positions, 0.5, data["later_auc"], color="#9dc8f7", linewidth=2)
    axis.scatter(data["later_auc"], positions, s=38, color=SINGLE, zorder=2)
    axis.set_yticks(positions, data["feature"].tolist(), color=INK, fontsize=8)
    axis.invert_yaxis()
    axis.set_xlim(0.5, max(0.75, float(data["later_auc"].max()) + 0.02))
    axis.grid(axis="x")
    axis.xaxis.set_major_formatter(_TWO_DECIMALS)
    axis.set_xlabel("AUC en un periodo posterior, con lo aprendido en el anterior")
    return figure


@_styled
def contribution(sets: pd.DataFrame, labels: Sequence[str]) -> Figure:
    """Compare what each set of features achieves, with its interval."""
    figure, (axis,) = _figure(size=(6.6, 2.5))
    positions = np.arange(len(sets))
    axis.barh(positions, sets["pr_auc"], height=0.55, color=SINGLE)
    axis.hlines(positions, sets["pr_auc_low"], sets["pr_auc_high"], color=INK, linewidth=1)
    for position, value, high in zip(positions, sets["pr_auc"], sets["pr_auc_high"], strict=True):
        axis.annotate(
            f"{value:.3f}".replace(".", ","), (high, position), xytext=(5, 0),
            textcoords="offset points", va="center",
        )  # fmt: skip
    axis.set_yticks(positions, labels, color=INK)
    axis.invert_yaxis()
    axis.set_xlim(0, float(sets["pr_auc_high"].max()) * 1.15)
    axis.set_xticks([])
    axis.spines["bottom"].set_visible(False)
    axis.set_title("PR-AUC e intervalo del 95 %")
    return figure


@_styled
def correlation_matrix(correlation: pd.DataFrame) -> Figure:
    """Show the block structure of the V columns."""
    figure, (axis,) = _figure(size=(5.2, 4.5))
    image = axis.imshow(correlation.to_numpy(), cmap=SEQUENTIAL, vmin=0, vmax=1)
    axis.set_facecolor(GRID)
    ticks = [0, 49, 99, 149, 199, 249, 299, 338]
    names = [str(correlation.columns[tick]) for tick in ticks]
    axis.set_xticks(ticks, names, fontsize=8)
    axis.set_yticks(ticks, names, fontsize=8)
    axis.spines[:].set_visible(False)
    bar = figure.colorbar(image, ax=axis, shrink=0.7, format=_ONE_DECIMAL)
    bar.set_label("Correlación absoluta")
    bar.outline.set_visible(False)
    return figure


@_styled
def precision_recall(
    curves: dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]],
    rules: tuple[float, float],
) -> Figure:
    """Draw one panel per model. The others stay behind in grey to compare them."""
    figure, axes = _figure(2, 2, size=(6.6, 5.2))
    for axis, title in zip(axes, curves, strict=True):
        for name, (precision, recall) in curves.items():
            # The extreme left is noise: a handful of alerts decides the precision.
            shown = recall >= 0.01
            highlighted = name == title
            axis.plot(
                recall[shown], precision[shown], linewidth=2 if highlighted else 1,
                color=SINGLE if highlighted else "#c4c4c4", zorder=3 if highlighted else 2,
            )  # fmt: skip
        axis.scatter(*rules, s=42, color=FRAUD, edgecolor="white", zorder=4)
        axis.annotate("Reglas", rules, xytext=(0, 7), textcoords="offset points", ha="center")
        axis.set_title(title)
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1.02)
        axis.grid()
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    for axis in axes[2:]:
        axis.set_xlabel("Fraudes detectados")
    for axis in axes[::2]:
        axis.set_ylabel("Precisión")
    return figure


@_styled
def confusion_matrices(models: dict[str, dict[str, Any]]) -> Figure:
    """Show the four counts of each model. The shade is the share of its row."""
    figure, axes = _figure(1, len(models), size=(6.6, 2.1))
    for axis, (name, cell) in zip(axes, models.items(), strict=True):
        counts = np.array(
            [
                [cell["true_positives"], cell["false_negatives"]],
                [cell["false_positives"], cell["true_negatives"]],
            ]
        )
        shares = counts / counts.sum(axis=1, keepdims=True)
        axis.imshow(shares, cmap=SEQUENTIAL, vmin=0, vmax=1)
        for (row, column), count in np.ndenumerate(counts):
            axis.text(
                column, row, f"{count:,}".replace(",", "."), ha="center", va="center",
                color="white" if shares[row, column] > 0.6 else INK,
            )  # fmt: skip
        axis.set_xticks([0, 1], ["Alerta", "Sin alerta"])
        axis.set_yticks([0, 1], ["Fraude", "Legítima"] if axis is axes[0] else ["", ""])
        axis.spines["bottom"].set_visible(False)
        axis.set_title(name, fontsize=9)
    return figure


@_styled
def detected_by_segment(segments: dict[str, list[dict[str, Any]]]) -> Figure:
    """Show the share of frauds detected in each group, and how many there are."""
    figure, axes = _figure((len(segments) + 1) // 2, 2, size=(6.6, 4.4))
    for axis, (title, rows) in zip(axes, segments.items(), strict=False):
        shown = [row for row in rows if row["frauds"]]
        positions = np.arange(len(shown))
        axis.barh(positions, [row["recall"] for row in shown], height=0.55, color=SINGLE)
        for position, row in zip(positions, shown, strict=True):
            axis.annotate(
                f"{_percent(row['recall'], 0)} de {row['frauds']:,}".replace(",", "."),
                (row["recall"], position), xytext=(5, 0), textcoords="offset points", va="center",
            )  # fmt: skip
        axis.set_yticks(positions, [row["segment"] for row in shown], color=INK)
        axis.set_ylim(max(len(shown), 5) - 0.5, -0.5)
        axis.set_xlim(0, 1.3)
        axis.set_xticks([])
        axis.spines["bottom"].set_visible(False)
        axis.set_title(title)
    return figure


def _lines(axis: Axes, series: dict[str, tuple[Any, Any, str]]) -> None:
    """Draw several lines, each one named at its right end."""
    for x, y, color in series.values():
        axis.plot(x, y, color=color, linewidth=2, marker="o", markersize=4)
    bottom, top = axis.get_ylim()
    height = -np.inf
    # From the lowest to the highest, leaving room for each name.
    for name, (x, y, _) in sorted(series.items(), key=lambda item: item[1][1][-1]):
        height = max(float(y[-1]), height + 0.055 * (top - bottom))
        axis.annotate(
            name, (x[-1], height), xytext=(7, 0), textcoords="offset points", va="center", color=INK
        )


@_styled
def search_progress(searches: dict[str, list[float | None]]) -> Figure:
    """Show the result of each trial and the best one so far."""
    figure, axes = _figure(1, len(searches), size=(6.6, 2.6))
    known = [value for values in searches.values() for value in values if value is not None]
    for axis, (name, values) in zip(axes, searches.items(), strict=True):
        found = np.array([np.nan if value is None else value for value in values])
        trial = np.arange(1, len(found) + 1)
        axis.scatter(trial, found, s=18, color="#9dc8f7", zorder=2)
        axis.plot(trial, np.fmax.accumulate(found), color=SINGLE, linewidth=2, zorder=3)
        axis.set_ylim(min(known) - 0.003, max(known) + 0.003)
        axis.yaxis.set_major_formatter(_TWO_DECIMALS)
        axis.set_title(name)
        axis.set_xlabel("Prueba")
        axis.grid(axis="y")
    axes[0].set_ylabel("PR-AUC media")
    return figure


@_styled
def reliability(panels: dict[str, list[dict[str, float]]]) -> Figure:
    """Compare predicted and observed fraud. On the diagonal, both are the same."""
    figure, axes = _figure(1, len(panels), size=(6.6, 2.9))
    for axis, (name, groups) in zip(axes, panels.items(), strict=True):
        predicted = [group["predicted"] for group in groups]
        observed = [group["observed"] for group in groups]
        axis.plot([0, 1], [0, 1], color=MUTED, linewidth=1, zorder=1)
        axis.plot(predicted, observed, color=SINGLE, linewidth=2, marker="o", markersize=5)
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1)
        axis.set_aspect("equal")
        axis.grid()
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.set_title(name)
        axis.set_xlabel("Probabilidad predicha")
    axes[0].set_ylabel("Fraude observado")
    return figure


@_styled
def by_capacity(
    capacity: Sequence[int], shares: dict[str, list[float]], costs: dict[str, list[float]]
) -> Figure:
    """Show what is detected and what it costs as the team reviews more alerts."""
    figure, (left, right) = _figure(1, 2, size=(6.6, 3.1))
    colors = [SINGLE, FRAUD, TRAIN, TEST]
    _lines(left, {n: (capacity, y, c) for (n, y), c in zip(shares.items(), colors, strict=False)})
    _lines(right, {n: (capacity, y, c) for (n, y), c in zip(costs.items(), colors, strict=False)})
    left.set_title("Qué se detecta")
    right.set_title("Coste simulado (sin revisar = 100 %)")
    for axis in (left, right):
        axis.set_xlabel("Alertas revisadas al día")
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid(axis="y")
        axis.set_ylim(bottom=0)
        axis.set_xlim(0, max(capacity) * 1.42)
        axis.set_xticks([0, 200, 400, 600, 800])
    return figure


@_styled
def daily_results(day: NDArray[np.int64], found: Any, frauds: Any) -> Figure:  # noqa: ANN401
    """Show the frauds of each day, and those among them that were detected."""
    figure, (axis,) = _figure(size=(6.6, 2.5))
    axis.bar(day, frauds, width=0.7, color="#c4c4c4", label="Fraudes")
    axis.bar(day, found, width=0.7, color=SINGLE, label="Detectados")
    axis.set_xlabel("Día")
    axis.grid(axis="y")
    axis.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, borderaxespad=0)
    return figure


@_styled
def beeswarm(
    values: NDArray[np.float64], shades: NDArray[np.float64], labels: Sequence[str]
) -> Figure:
    """Show the contributions of each feature (columns), one point per transaction.

    ``shades`` go from 0 to 1 with the value of the feature. Missing values are grey.
    """
    figure, (axis,) = _figure(size=(6.6, 0.33 * len(labels) + 0.9))
    generator = np.random.default_rng(0)
    limit = float(np.quantile(np.abs(values), 0.999))
    points: Any = None
    for position in range(len(labels)):
        x = np.clip(values[:, position], -limit, limit)
        counts, edges = np.histogram(x, bins=80)
        density = counts[np.clip(np.digitize(x, edges) - 1, 0, 79)] / counts.max()
        y = position + generator.uniform(-0.38, 0.38, len(x)) * np.sqrt(density)
        known = ~np.isnan(shades[:, position])
        axis.scatter(x[~known], y[~known], s=3, color="#c4c4c4", linewidth=0, rasterized=True)
        points = axis.scatter(
            x[known], y[known], s=3, c=shades[known, position], cmap=_LOW_HIGH, vmin=0, vmax=1,
            linewidth=0, rasterized=True,
        )  # fmt: skip
    axis.axvline(0, color=MUTED, linewidth=1, zorder=1)
    axis.set_yticks(range(len(labels)), labels, color=INK)
    axis.set_ylim(len(labels) - 0.5, -0.5)
    axis.set_xlabel("Contribución al riesgo (log-odds)")
    bar = figure.colorbar(points, ax=axis, aspect=30, pad=0.02, ticks=[0, 1])
    bar.ax.set_yticklabels(["Bajo", "Alto"])
    bar.set_label("Valor de la variable (gris: sin dato)", color=MUTED)
    bar.outline.set_visible(False)
    return figure


@_styled
def waterfall(steps: list[tuple[str, float]], base: float, start: str, end: str) -> Figure:
    """Show how each step moves the risk from the average to the prediction."""
    figure, (axis,) = _figure(size=(6.6, 0.34 * (len(steps) + 2) + 0.7))
    total = base
    axis.plot([base, base], [-0.4, 0.4], color=INK, linewidth=2)
    axis.annotate(start, (base, 0), xytext=(6, 0), textcoords="offset points", va="center")
    ends = [base]
    for position, (_, value) in enumerate(steps, start=1):
        color = FRAUD if value > 0 else SINGLE
        axis.barh(position, value, left=total, height=0.6, color=color)
        axis.plot([total, total], [position - 1, position + 0.3], color=GRID, linewidth=1, zorder=0)
        edge = max(total, total + value)
        axis.annotate(
            f"{value:+.2f}".replace(".", ","), (edge, position), xytext=(5, 0),
            textcoords="offset points", va="center",
        )  # fmt: skip
        total += value
        ends.append(total)
    last = len(steps) + 1
    axis.plot([total, total], [last - 0.4, last + 0.4], color=INK, linewidth=2)
    axis.annotate(end, (total, last), xytext=(6, 0), textcoords="offset points", va="center")
    axis.set_yticks(
        range(last + 1), ["Media del modelo", *(name for name, _ in steps), "Predicción"], color=INK
    )
    axis.set_ylim(last + 0.6, -0.6)
    span = max(ends) - min(ends)
    axis.set_xlim(min(ends) - 0.05 * span, max(ends) + 0.32 * span)
    axis.set_xlabel("Riesgo (log-odds)")
    axis.xaxis.set_major_formatter(_ONE_DECIMAL)
    axis.grid(axis="x")
    return figure


@_styled
def contribution_bars(panels: dict[str, pd.Series]) -> Figure:
    """Show the mean contribution of each group of features, one panel per outcome."""
    figure, axes = _figure(1, len(panels), size=(6.6, 3.9))
    limit = max(float(values.abs().max()) for values in panels.values()) * 1.35
    for axis, (title, values) in zip(axes, panels.items(), strict=True):
        positions = np.arange(len(values))
        colors = [FRAUD if value > 0 else SINGLE for value in values]
        axis.barh(positions, values, height=0.6, color=colors)
        axis.axvline(0, color=MUTED, linewidth=1)
        axis.set_yticks(positions, values.index if axis is axes[0] else [""] * len(values))
        axis.tick_params(axis="y", labelcolor=INK)
        axis.set_ylim(len(values) - 0.5, -0.5)
        axis.set_xlim(-limit, limit)
        axis.xaxis.set_major_formatter(_ONE_DECIMAL)
        axis.set_title(title)
        axis.grid(axis="x")
    axes[len(axes) // 2].set_xlabel("Contribución media al riesgo (log-odds)")
    return figure


@_styled
def detection_by_group(panels: dict[str, list[dict[str, Any]]], overall: float) -> Figure:
    """Show the frauds detected in each group with their interval."""
    figure, axes = _figure((len(panels) + 1) // 2, 2, size=(6.6, 1.9 * ((len(panels) + 1) // 2)))
    for axis, (title, rows) in zip(axes, panels.items(), strict=False):
        positions = np.arange(len(rows))
        axis.hlines(
            positions, [row["recall_low"] for row in rows], [row["recall_high"] for row in rows],
            color="#9dc8f7", linewidth=4,
        )  # fmt: skip
        axis.scatter([row["recall"] for row in rows], positions, s=36, color=SINGLE, zorder=3)
        axis.axvline(overall, color=MUTED, linewidth=1, zorder=1)
        axis.set_yticks(positions, [row["group"] for row in rows], color=INK)
        axis.set_ylim(max(len(rows), 4) - 0.5, -0.5)
        axis.set_xlim(0, 1)
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid(axis="x")
        axis.set_title(title)
    for axis in axes[len(panels) :]:
        axis.set_visible(False)
    return figure


@_styled
def prediction_weeks(
    week: Sequence[int],
    change: Sequence[float],
    mean: Sequence[float],
    reference: float,
    warning: float,
) -> Figure:
    """Show how the probabilities of each week move away from the reference period."""
    figure, (left, right) = _figure(1, 2, size=(6.6, 2.7))
    left.bar(week, change, width=0.75, color=SINGLE)
    left.axhline(warning, color=FRAUD, linewidth=1.2)
    left.annotate("Aviso", (min(week), warning), xytext=(0, 3), textcoords="offset points")
    left.set_ylim(0, max(*change, warning) * 1.2)
    left.yaxis.set_major_formatter(_TWO_DECIMALS)
    left.set_title("Cambio de las predicciones (PSI)")
    # Weeks without data are left empty, not joined with a line.
    every = range(min(week), max(week) + 1)
    known = dict(zip(week, mean, strict=True))
    right.plot(
        every,
        [known.get(value, np.nan) for value in every],
        color=SINGLE,
        linewidth=2,
        marker="o",
        markersize=3,
    )
    right.axhline(reference, color=MUTED, linewidth=1.2)
    right.annotate(
        "Prueba", (max(week), reference), xytext=(0, 3), textcoords="offset points", ha="right"
    )
    right.set_ylim(0, max(*mean, reference) * 1.2)
    right.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    right.set_title("Probabilidad media de fraude")
    for axis in (left, right):
        axis.set_xlabel("Semana")
        axis.grid(axis="y")
    return figure


@_styled
def moved_features(values: dict[str, float], warning: float, stop: float) -> Figure:
    """Show the features whose distribution has moved most."""
    figure, (axis,) = _figure(size=(6.6, 0.26 * len(values) + 0.7))
    axis.barh(list(values), list(values.values()), height=0.7, color=SINGLE)
    axis.invert_yaxis()
    for limit, name in ((warning, "Aviso"), (stop, "Parada")):
        axis.axvline(limit, color=FRAUD, linewidth=1.2)
        axis.annotate(
            name, (limit, 1), xycoords=("data", "axes fraction"), xytext=(0, 2),
            textcoords="offset points", ha="center",
        )  # fmt: skip
    axis.set_xlim(0, max(*values.values(), stop) * 1.1)
    axis.xaxis.set_major_formatter(_TWO_DECIMALS)
    axis.set_xlabel("PSI")
    axis.grid(axis="x")
    return figure
