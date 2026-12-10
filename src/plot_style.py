"""Shared publication styling (Okabe-Ito colorblind-safe palette)."""
from __future__ import annotations

from pathlib import Path
import matplotlib as mpl
import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"
FIGURES_DIR = REPO_ROOT / "figures"

# Okabe-Ito colorblind-safe palette (distinct in color AND luminance/markers for B&W print)
TOPO_STYLE = {
    "linear_ballscrew": {
        "label": "Linear: ball screw + slider-crank (BS)",
        "short": "Linear Ball Screw",
        "color": "#009E73",   # Bluish green
        "marker": "s",
        "ls": "-",
    },
    "qdd_planetary": {
        "label": "QDD: outrunner + single-stage planetary (QDD)",
        "short": "QDD Planetary",
        "color": "#CC79A7",   # Reddish purple
        "marker": "^",
        "ls": "--",
    },
    "rotary_harmonic": {
        "label": "Rotary: frameless BLDC + strain-wave (RH)",
        "short": "Rotary Harmonic",
        "color": "#0072B2",   # Blue
        "marker": "o",
        "ls": "-",
    },
    "linear_roller_screw": {
        "label": "Linear: planetary roller screw (PRS)",
        "short": "Linear PRS",
        "color": "#D55E00",   # Vermilion
        "marker": "D",
        "ls": "-.",
    },
}

TOPO_ORDER = [
    "linear_ballscrew",
    "qdd_planetary",
    "rotary_harmonic",
    "linear_roller_screw",
]

# Bucket colors (colorblind-safe Okabe-Ito + neutral tones)
BUCKET_STYLE = [
    ("precision_machined_usd", "Precision Machined", "#0072B2", ""),
    ("extruded_sheet_laminations_usd", "Laminations & EM Active", "#E69F00", ""),
    ("molded_additive_usd", "Molded / Additive", "#56B4E9", ""),
    ("cots_usd", "COTS (Bearings, Encoders, FOC)", "#009E73", ""),
    ("assembly_eol_usd", "Assembly & EOL Test", "#CC79A7", ""),
    ("scrap_usd", "Explicit Yield & EOL Scrap", "#D55E00", ""),
    ("brake_addon_usd", "Holding brake (torque-sized)", "#7F7F7F", "///"),
]


def apply_rcim_style() -> None:
    """Apply clean Elsevier RCIM publication rcParams."""
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "axes.labelweight": "bold",
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.2,
            "legend.frameon": True,
            "legend.framealpha": 0.92,
            "legend.edgecolor": "#CCCCCC",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "--",
            "pdf.fonttype": 42,  # TrueType fonts embedded for Elsevier vector PDF
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.08,
        }
    )


def save_figure(fig: plt.Figure, stem: str) -> list[Path]:
    """Save figure as vector PDF, vector SVG, and 300-DPI PNG preview."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for ext, kw in [("pdf", {}), ("svg", {}), ("png", {"dpi": 300})]:
        p = FIGURES_DIR / f"{stem}.{ext}"
        fig.savefig(p, **kw)
        paths.append(p)
    plt.close(fig)
    return paths
