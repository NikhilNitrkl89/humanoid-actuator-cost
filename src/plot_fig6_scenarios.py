"""Figure 6: Scenario Sensitivity Suite at Mass Production (V = 1,000,000 actuators/yr).

4-panel scenario comparison:
(a) COTS Wright Learning Rate (b = 0.80 / 0.85 / 0.90)
(b) Sintered NdFeB Magnet Price Swing ($85 / $145 / $230/kg) — highlights QDD-Harmonic crossover
(c) Manufacturing Region (US Primary vs. China Tier-1 Coastal) — highlights China QDD-Harmonic flip
(d) Linear Screw Durability Architecture (Ø21 mm Ball Screw vs. Ø25 mm Equal-L10 vs. RV 18x10 PRS)

Reads strictly from results/scenario_cases.csv.
"""
from __future__ import annotations

import csv
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure


def main() -> None:
    apply_rcim_style()
    rows = list(csv.DictReader((RESULTS_DIR / "scenario_cases.csv").open(encoding="utf-8")))
    idx = {
        (r["scenario_name"], r["topology"], int(r["annual_volume"])): (
            float(r["total_excl_brake_usd"]),
            float(r["total_incl_brake_usd"]),
        )
        for r in rows
    }

    fig, axes = plt.subplots(2, 2, figsize=(11.8, 7.2))
    v = 1_000_000
    x = np.arange(len(TOPO_ORDER))
    short_names = [TOPO_STYLE[t]["short"].replace(" ", "\n") for t in TOPO_ORDER]

    # --- Panel A: COTS Learning Rate b = 0.80 / 0.85 / 0.90 ---
    ax = axes[0, 0]
    w = 0.25
    b_cases = [
        ("Wright_b_0.80_Aggressive", "b = 0.80 (Aggressive)", "#56B4E9"),
        ("Wright_b_0.85_Baseline", "b = 0.85 (Baseline)", "#0072B2"),
        ("Wright_b_0.90_Conservative", "b = 0.90 (Conservative)", "#D55E00"),
    ]
    for k, (sname, lbl, col) in enumerate(b_cases):
        vals = [idx[(sname, t, v)][0] for t in TOPO_ORDER]
        bars = ax.bar(x + (k - 1) * w, vals, width=w, color=col, edgecolor="white", linewidth=0.5, label=lbl)
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + 3.5, f"${val:.0f}", ha="center", va="bottom", fontsize=6.9, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(short_names, fontsize=8.2)
    ax.set_ylabel("Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylim(0, 315)
    ax.set_title("(a) COTS Learning Rate Scenario (b = 0.80 / 0.85 / 0.90)", pad=8)
    ax.legend(loc="upper left", fontsize=7.6)
    ax.xaxis.grid(False)

    # --- Panel B: NdFeB Magnet Price Swing ($85 / $145 / $230 per kg) ---
    ax = axes[0, 1]
    m_cases = [
        ("NdFeB_85_USD_kg_Low", "Low ($85/kg)", "#009E73"),
        ("NdFeB_145_USD_kg_Baseline", "Baseline ($145/kg)", "#0072B2"),
        ("NdFeB_230_USD_kg_Shock", "Supply Shock ($230/kg)", "#D55E00"),
    ]
    for k, (sname, lbl, col) in enumerate(m_cases):
        vals = [idx[(sname, t, v)][0] for t in TOPO_ORDER]
        bars = ax.bar(x + (k - 1) * w, vals, width=w, color=col, edgecolor="white", linewidth=0.5, label=lbl)
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + 3.0, f"${val:.0f}", ha="center", va="bottom", fontsize=6.9, fontweight="bold")
    ax.annotate(
        "Shock flips Harmonic ($186)\nbelow QDD ($189)!",
        xy=(1 + w, idx[("NdFeB_230_USD_kg_Shock", "qdd_planetary", v)][0] + 15),
        xytext=(1.35, 255),
        fontsize=7.5,
        fontweight="bold",
        color="#B22222",
        arrowprops=dict(arrowstyle="->", color="#B22222", lw=1.1),
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#FFF5F5", edgecolor="#B22222", alpha=0.94),
    )
    ax.set_xticks(x)
    ax.set_xticklabels(short_names, fontsize=8.2)
    ax.set_ylabel("Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylim(0, 315)
    ax.set_title(r"(b) NdFeB Magnet Price Swing (\$85–\$230/kg)", pad=8)
    ax.legend(loc="upper left", fontsize=7.5)
    ax.xaxis.grid(False)

    # --- Panel C: Manufacturing Region (US Primary vs. China Tier-1 Coastal) ---
    ax = axes[1, 0]
    w2 = 0.34
    reg_cases = [
        ("US_Primary", "United States (Primary)", "#0072B2"),
        ("China_Coastal_Tier1", "China (Tier-1 Coastal Hub)", "#E69F00"),
    ]
    for k, (sname, lbl, col) in enumerate(reg_cases):
        vals = [idx[(sname, t, v)][0] for t in TOPO_ORDER]
        bars = ax.bar(x + (k - 0.5) * w2, vals, width=w2, color=col, edgecolor="white", linewidth=0.5, label=lbl)
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + 3.0, f"${val:.0f}", ha="center", va="bottom", fontsize=7.4, fontweight="bold")
    ax.annotate(
        "In China, Harmonic ($130)\nflips below QDD ($136)!",
        xy=(2 + 0.5 * w2, idx[("China_Coastal_Tier1", "rotary_harmonic", v)][0] + 14),
        xytext=(1.32, 238),
        fontsize=7.5,
        fontweight="bold",
        color="#994F00",
        arrowprops=dict(arrowstyle="->", color="#994F00", lw=1.1),
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#FFF9EE", edgecolor="#E69F00", alpha=0.95),
    )
    ax.set_xticks(x)
    ax.set_xticklabels(short_names, fontsize=8.2)
    ax.set_ylabel("Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylim(0, 295)
    ax.set_title("(c) Manufacturing Region: US vs. China Coastal Hub", pad=8)
    ax.legend(loc="upper left", fontsize=7.5)
    ax.xaxis.grid(False)

    # --- Panel D: Torque-sized holding brake cost across volume (from results/cost_vs_volume.csv) ---
    ax = axes[1, 1]
    vols = [100, 1_000, 10_000, 100_000, 1_000_000]
    cvv = list(csv.DictReader((RESULTS_DIR / "cost_vs_volume.csv").open(encoding="utf-8")))
    for topo in TOPO_ORDER:
        st = TOPO_STYLE[topo]
        ys = [float(next(r["brake_addon_usd"] for r in cvv if r["topology"] == topo and int(r["annual_volume"]) == vv)) for vv in vols]
        ax.plot(vols, ys, color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.0, markersize=5.5, label=st["short"])
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks(vols)
    ax.set_xticklabels(["100", "1k", "10k", "100k", "1M"])
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${y:,.0f}"))
    ax.yaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_xlabel("Annual Actuator Production Volume, V (actuators/yr)")
    ax.set_ylabel("Holding brake cost (USD)")
    ax.set_title("(d) Torque-Sized Holding Brake (same sizing rule for all)", pad=8)
    ax.legend(loc="upper right", fontsize=7.2, frameon=True)

    fig.tight_layout()
    paths = save_figure(fig, "figS2_scenarios")
    print("Saved:", [p.name for p in paths])


if __name__ == "__main__":
    main()
