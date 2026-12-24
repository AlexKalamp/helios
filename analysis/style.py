"""One look for all report figures."""

import json
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
FIGURES = HERE.parent / "report" / "figures"
RESULTS = HERE / "results"

BLUE, ORANGE, PURPLE = "#1f69c6", "#d9730d", "#7a5cc0"
INK, MUTED, GRID, NEUTRAL = "#1b2733", "#5a6875", "#dfe5eb", "#9aa7b3"

WIDTH = 6.3  # inches, the text width of the report

matplotlib.use("Agg")
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 8.5,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "axes.edgecolor": GRID,
        "axes.titlesize": 9,
        "axes.titlelocation": "left",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "lines.linewidth": 1.8,
        "legend.frameon": False,
        "svg.hashsalt": "helios",  # same input, same file
    }
)


def save_figure(figure: plt.Figure, name: str) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    figure.savefig(FIGURES / f"{name}.svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(figure)


def save_results(name: str, results: dict) -> None:
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(results, indent=2, ensure_ascii=False)
    (RESULTS / f"{name}.json").write_text(text + "\n")


def load_results(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())
