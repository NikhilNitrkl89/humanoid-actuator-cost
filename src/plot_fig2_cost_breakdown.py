"""Figure 2: Stacked Manufacturing Cost Breakdown by Bucket at Low (V=100) vs. High (V=1M) Volume.

Reads strictly from results/cost_breakdown.csv (US primary baseline).
"""
from __future__ import annotations

import csv
import numpy as np
import matplotlib.pyplot as plt

from src.plot_style import BUCKET_STYLE, RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure


def main() -> None:
    apply_rcim_style()
    rows = list(csv.DictReader((RESULTS_DIR / "cost_breakdown.csv").open(encoding="utf-8")))

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.8))
    vol_panels = [
        (100, "(a) Low-Volume Production (V = 100 actuators/yr)"),
        (1_000_000, "(b) Mass Production (V = 1,000,000 actuators/yr)"),
    ]

    x = np.arange(len(TOPO_ORDER))
    bar_w = 0.56

    for ax, (vol, title) in zip(axes, vol_panels):
        bottom = np.zeros(len(TOPO_ORDER))
        data_by_topo = {
            r["topology"]: r for r in rows if int(r["annual_volume"]) == vol and r["region"] == "US"
        }

        for col_key, lbl, color, hatch in BUCKET_STYLE:
            vals = np.array([float(data_by_topo[t][col_key]) for t in TOPO_ORDER])
            ax.bar(
                x,
                vals,
                width=bar_w,
                bottom=bottom,
                color=color,
                hatch=hatch,
                edgecolor="white" if not hatch else "#333333",
                linewidth=0.6,
                label=lbl,
            )
            # Annotate large internal segments (>=11% of bar height)
            for i, v in enumerate(vals):
                tot = float(data_by_topo[TOPO_ORDER[i]]["total_incl_brake_usd"])
                if v / tot >= 0.115:
                    pct = 100.0 * v / float(data_by_topo[TOPO_ORDER[i]]["total_excl_brake_usd"])
                    txt_color = "white" if color in {"#0072B2", "#009E73", "#D55E00", "#7F7F7F"} else "#111111"
                    if col_key != "brake_addon_usd":
                        ax.text(
                            x[i],
                            bottom[i] + 0.5 * v,
                            f"{pct:.0f}%",
                            ha="center",
                            va="center",
                            fontsize=7.6,
                            fontweight="bold",
                            color=txt_color,
                        )
            bottom += vals

        # Total callout above each bar (excl. / incl. brake)
        for i, t in enumerate(TOPO_ORDER):
            nb = float(data_by_topo[t]["total_excl_brake_usd"])
            wb = float(data_by_topo[t]["total_incl_brake_usd"])
            ax.text(
                x[i],
                wb * 1.022,
                f"${nb:,.0f}\n(${wb:,.0f} w/ brk)",
                ha="center",
                va="bottom",
                fontsize=7.5,
                fontweight="bold",
                color="#222222",
                linespacing=1.08,
            )

        ax.set_xticks(x)
        ax.set_xticklabels([TOPO_STYLE[t]["short"].replace(" ", "\n") for t in TOPO_ORDER], fontsize=8.4)
        ax.set_title(title, pad=10)
        ax.set_ylabel("Manufacturing Should-Cost (USD / actuator)")
        ymax = max(float(data_by_topo[t]["total_incl_brake_usd"]) for t in TOPO_ORDER)
        ax.set_ylim(0, ymax * 1.19)
        ax.yaxis.grid(True, alpha=0.25)
        ax.xaxis.grid(False)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.04),
        ncol=4,
        fontsize=7.9,
        frameon=True,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.89])
    paths = save_figure(fig, "fig3_cost_breakdown")
    print("Saved:", [p.name for p in paths])


if __name__ == "__main__":
    main()
