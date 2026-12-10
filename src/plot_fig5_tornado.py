"""Figure 5: One-at-a-Time Tornado Sensitivity Charts (Top 8 Cost Drivers per Topology).

Generates both:
- fig5_tornado_v1m: Mass production (V = 1,000,000 actuators/yr) — primary manuscript figure
- fig5b_tornado_v100: Low-volume production (V = 100 actuators/yr) — companion/supplementary figure

Reads strictly from results/tornado_drivers.csv.
"""
from __future__ import annotations

import csv
import numpy as np
import matplotlib.pyplot as plt

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure

SHORT_DRIVER_NAMES = {
    "Precision Machining & Grinding Cycle Times": "Precision Cycle Times",
    "Precision Machining / Grinding Yields": "Precision Yields",
    "Precision Dies, Molds & Tooling CapEx": "Dies & Tooling CapEx",
    "Machine Tool & Equipment CapEx": "Equipment CapEx",
    "Direct Labor Wages & Technician Rates": "Direct Labor Wages",
    "Equipment Uptime & Job-Shop Utilization": "Equipment Utilization",
    "COTS Wright's Law Learning Rate (b = 0.80-0.90)": "COTS Learning Rate (b)",
    "Output / Thrust Bearings Pricing & OEM Floor": "Bearings OEM Floor",
    "19-Bit Off-Axis Output Encoder OEM Floor": "19-Bit Encoder Floor",
    "Sintered NdFeB Magnet Price ($85-$230/kg)": "NdFeB Magnet Price",
    "Structural Al, Alloy Steel & Copper Prices": "Al / Steel / Cu Prices",
    "Assembly & EOL Dynamometer Test Cycle/Tooling": "Assembly & EOL Test",
    "Program Amortization Horizon (3-7 Years)": "Program Horizon (3-7 yr)",
    "Stator Lamination Stamping & Winding Process": "Stator Stamp & Wind",
    "48 V FOC Electronics PCBA & OEM Floor": "48 V FOC PCBA Floor",
    "Holding Brake Price Ladder & OEM Floor": "Brake Price & Floor",
}


def plot_tornado_for_volume(all_rows: list[dict], vol: int, stem: str, title_suffix: str) -> None:
    apply_rcim_style()
    fig, axes = plt.subplots(2, 2, figsize=(11.8, 7.2))
    axes_flat = axes.flatten()

    for ax, topo in zip(axes_flat, TOPO_ORDER):
        sub = [
            r for r in all_rows
            if r["topology"] == topo and int(r["annual_volume"]) == vol and int(r["rank"]) <= 8
        ]
        sub.sort(key=lambda r: int(r["rank"]), reverse=True)  # rank #1 at top of horizontal bar chart

        nom = float(sub[0]["nominal_usd"])
        y = np.arange(len(sub))
        labels = [SHORT_DRIVER_NAMES.get(r["driver_label"], r["driver_label"]) for r in sub]

        low_deltas = [float(r["min_usd"]) - nom for r in sub]
        high_deltas = [float(r["max_usd"]) - nom for r in sub]

        # Colorblind-safe blue (downside savings) and vermilion (upside cost risk)
        ax.barh(y, low_deltas, height=0.62, color="#0072B2", alpha=0.88, label="Favorable Bound (Lower Cost)")
        ax.barh(y, high_deltas, height=0.62, color="#D55E00", alpha=0.88, label="Unfavorable Bound (Higher Cost)")
        ax.axvline(0.0, color="#222222", linewidth=1.1)

        max_abs = max(max(abs(d) for d in low_deltas), max(abs(d) for d in high_deltas))
        for yi, r, hi_d in zip(y, sub, high_deltas):
            sw = float(r["swing_usd"])
            ax.text(
                hi_d + max_abs * 0.03,
                yi,
                f"Δ${sw:.1f}",
                va="center",
                ha="left",
                fontsize=7.3,
                fontweight="bold",
                color="#222222",
            )

        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=8.0)
        ax.set_xlim(-max_abs * 1.18, max_abs * 1.38)
        ax.set_xlabel("Cost Deviation from Nominal Should-Cost (USD)")
        ax.set_title(f"{TOPO_STYLE[topo]['short']}  (Nominal = ${nom:,.0f}, incl. brake)", pad=7, color=TOPO_STYLE[topo]["color"])
        ax.yaxis.grid(False)

    handles, labels = axes_flat[0].get_legend_handles_labels()
    fig.suptitle(f"Top 8 Manufacturing Cost Drivers per Topology — {title_suffix}", fontsize=11.5, fontweight="bold", y=0.99)
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.955), ncol=2, fontsize=8.5, frameon=True)
    fig.tight_layout(rect=[0, 0, 1, 0.91])
    paths = save_figure(fig, stem)
    print("Saved:", [p.name for p in paths])


def main() -> None:
    rows = list(csv.DictReader((RESULTS_DIR / "tornado_drivers.csv").open(encoding="utf-8")))
    plot_tornado_for_volume(rows, 1_000_000, "figS1_tornado_v1m", "Mass Production (V = 1,000,000 actuators/yr)")
    plot_tornado_for_volume(rows, 100, "figS1b_tornado_v100", "Low Volume (V = 100 actuators/yr)")


if __name__ == "__main__":
    main()
