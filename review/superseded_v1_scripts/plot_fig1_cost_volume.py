"""Figure 1: Manufacturing Should-Cost vs. Annual Production Volume with Monte Carlo 5-95% Bands.

Reads strictly from results/mc_cost_bands.csv and results/mc_ranking_survival.csv.
"""
from __future__ import annotations

import csv
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure


def main() -> None:
    apply_rcim_style()
    bands = list(csv.DictReader((RESULTS_DIR / "mc_cost_bands.csv").open(encoding="utf-8")))
    ranks = list(csv.DictReader((RESULTS_DIR / "mc_ranking_survival.csv").open(encoding="utf-8")))

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.7), sharey=True)
    panels = [
        ("excl_brake", "(a) Integrated Module Should-Cost (Excl. Safety Brake)"),
        ("incl_brake", "(b) Integrated Module Should-Cost (Incl. Safety Brake)"),
    ]

    # Endogenous process switch-over zones (from results/process_switchovers.csv)
    milestones = [
        (220, 2680, "Forging &\nMolding"),
        (600, 1850, "HPDC &\nAuto Wind"),
        (2800, 2680, "Stamping &\nAuto EOL"),
        (30000, 2680, "Pressed\nMagnets"),
    ]

    for ax, (mode, title) in zip(axes, panels):
        for topo in TOPO_ORDER:
            sub = sorted(
                [r for r in bands if r["brake_mode"] == mode and r["topology"] == topo],
                key=lambda x: int(x["annual_volume"]),
            )
            xs = [int(r["annual_volume"]) for r in sub]
            p50 = [float(r["p50_median_usd"]) for r in sub]
            p05 = [float(r["p05_usd"]) for r in sub]
            p95 = [float(r["p95_usd"]) for r in sub]
            st = TOPO_STYLE[topo]

            ax.fill_between(xs, p05, p95, color=st["color"], alpha=0.14, linewidth=0)
            ax.plot(
                xs,
                p50,
                color=st["color"],
                marker=st["marker"],
                linestyle=st["ls"],
                linewidth=2.0,
                markersize=5.5,
                label=st["label"],
            )

            # End-point median labels at V = 1,000,000
            y_end = p50[-1]
            offsets = {
                "linear_roller_screw": 1.04,
                "rotary_harmonic": 1.08 if mode == "excl_brake" else 0.93,
                "qdd_planetary": 0.94 if mode == "excl_brake" else 1.09,
                "linear_ballscrew": 0.91,
            }
            ax.annotate(
                f"${y_end:.0f}",
                xy=(xs[-1], y_end),
                xytext=(xs[-1] * 1.28, y_end * offsets[topo]),
                fontsize=8.0,
                fontweight="bold",
                color=st["color"],
                va="center",
            )

        # Subtle vertical process switch-over guide lines
        for vx, vy, lbl in milestones:
            ax.axvline(vx, color="#888888", linestyle=":", linewidth=0.85, alpha=0.65, zorder=1)
            ax.text(
                vx * 1.07,
                vy,
                lbl,
                fontsize=6.9,
                color="#444444",
                va="top",
                ha="left",
                linespacing=1.08,
            )

        # Ranking survival callout box at V=1M
        r1m = next(r for r in ranks if r["brake_mode"] == mode and int(r["annual_volume"]) == 1_000_000)
        box_txt = (
            f"MC Survival at 1M/yr (N=2,000):\n"
            f"• P(Ball Screw #1) = {float(r1m['p_cheapest_ballscrew_pct']):.1f}%\n"
            f"• P(QDD < Harmonic) = {float(r1m['p_qdd_lt_harmonic_pct']):.1f}%\n"
            f"• P(Harmonic < PRS) = {float(r1m['p_harmonic_lt_prs_pct']):.1f}%"
        )
        ax.text(
            0.03,
            0.05,
            box_txt,
            transform=ax.transAxes,
            fontsize=7.6,
            va="bottom",
            ha="left",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="#BBBBBB", alpha=0.94),
        )

        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(75, 2_700_000)
        ax.set_ylim(120, 2950)
        ax.set_xticks([100, 1_000, 10_000, 100_000, 1_000_000])
        ax.set_xticklabels(["100", "1k", "10k", "100k", "1M"])
        ax.set_yticks([150, 200, 300, 500, 1000, 2000])
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${int(y):,}"))
        ax.yaxis.set_minor_formatter(mticker.NullFormatter())
        ax.set_xlabel("Annual Actuator Production Volume, V (actuators/yr)")
        ax.set_title(title, pad=8)

    axes[0].set_ylabel("Manufacturing Should-Cost (USD / actuator)")

    # Shared top legend
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.03),
        ncol=2,
        frameon=True,
        fontsize=8.5,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.90])
    paths = save_figure(fig, "fig1_cost_vs_volume")
    print("Saved:", [p.name for p in paths])


if __name__ == "__main__":
    main()
