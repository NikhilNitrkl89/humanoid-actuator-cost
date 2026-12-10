"""Figure 3: Performance-vs-Cost Pareto Fronts at Mass Production (V = 1,000,000/yr).

Reads strictly from results/pareto_metrics.csv, results/durability_l10_check.csv,
and results/scenario_cases.csv.
"""
from __future__ import annotations

import csv
import matplotlib.pyplot as plt

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure


def main() -> None:
    apply_rcim_style()
    pareto = {r["topology"]: r for r in csv.DictReader((RESULTS_DIR / "pareto_metrics.csv").open(encoding="utf-8"))}
    dur = {r["topology_or_variant"]: r for r in csv.DictReader((RESULTS_DIR / "durability_l10_check.csv").open(encoding="utf-8"))}
    scens = list(csv.DictReader((RESULTS_DIR / "scenario_cases.csv").open(encoding="utf-8")))
    bs25_cost = float(
        next(
            r["total_excl_brake_usd"]
            for r in scens
            if r["scenario_name"] == "BallScrew_d25_SBN2510_EqualL10_15.8kh" and int(r["annual_volume"]) == 1_000_000
        )
    )

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.3))

    # --- Panel A: Peak Torque Density (higher better) vs. Cost (lower better) ---
    ax = axes[0]
    pts_a = []
    for topo in TOPO_ORDER:
        c = float(pareto[topo]["cost_v1m_excl_brake_usd"])
        td = float(pareto[topo]["peak_torque_density_nm_per_kg"])
        st = TOPO_STYLE[topo]
        ax.scatter(c, td, s=95, color=st["color"], marker=st["marker"], edgecolor="black", linewidth=0.7, zorder=4, label=st["short"])
        pts_a.append((c, td, topo))

    # Connect Pareto-optimal frontier: Ball Screw -> QDD -> Rotary Harmonic (maximize TD, minimize Cost)
    pf_a = sorted([(c, td) for c, td, t in pts_a if t in {"linear_ballscrew", "qdd_planetary", "rotary_harmonic"}])
    ax.plot([p[0] for p in pf_a], [p[1] for p in pf_a], color="#444444", linestyle="--", linewidth=1.2, alpha=0.8, zorder=2, label="Pareto Frontier")

    ann_a = {
        "linear_ballscrew": (7, -14, "Ball Screw\n(61.7 N·m/kg)"),
        "qdd_planetary": (8, -14, "QDD 9:1\n(65.2 N·m/kg)"),
        "rotary_harmonic": (8, -12, "Rotary Harmonic\n(74.4 N·m/kg)"),
        "linear_roller_screw": (-58, 12, "Linear PRS\n(66.3 N·m/kg)"),
    }
    for c, td, t in pts_a:
        dx, dy, txt = ann_a[t]
        ax.annotate(txt, (c, td), xytext=(dx, dy), textcoords="offset points", fontsize=7.6, color=TOPO_STYLE[t]["color"], fontweight="bold")
    ax.annotate("Better\n(Lighter & Cheaper)", xy=(150, 77.2), xytext=(178, 77.2), fontsize=7.4, color="#333333",
                arrowprops=dict(arrowstyle="->", color="#333333", lw=1.0), va="center")
    ax.set_xlim(145, 242)
    ax.set_ylim(58, 80)
    ax.set_xlabel("Unit Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylabel("Peak Torque Density (N·m / kg)")
    ax.set_title("(a) Torque Density vs. Cost", pad=8)

    # --- Panel B: Reflected Inertia (lower better) vs. Cost (lower better) ---
    ax = axes[1]
    pts_b = []
    for topo in TOPO_ORDER:
        c = float(pareto[topo]["cost_v1m_excl_brake_usd"])
        iref = float(pareto[topo]["reflected_inertia_kg_m2"])
        bd = float(pareto[topo]["backdrive_torque_nm"])
        st = TOPO_STYLE[topo]
        ax.scatter(c, iref, s=95, color=st["color"], marker=st["marker"], edgecolor="black", linewidth=0.7, zorder=4)
        pts_b.append((c, iref, bd, topo))

    # Pareto frontier minimizing both Cost and Reflected Inertia: Ball Screw -> QDD
    pf_b = sorted([(c, ir) for c, ir, _, t in pts_b if t in {"linear_ballscrew", "qdd_planetary"}])
    ax.plot([p[0] for p in pf_b], [p[1] for p in pf_b], color="#444444", linestyle="--", linewidth=1.2, alpha=0.8, zorder=2)

    ann_b = {
        "linear_ballscrew": (6, -18, "Ball Screw\n(0.57 kg·m², 9.9 N·m bd)"),
        "qdd_planetary": (8, 6, "QDD 9:1\n(0.15 kg·m², 2.1 N·m bd)"),
        "rotary_harmonic": (-6, 10, "Harmonic 50:1\n(0.69 kg·m², 61.5 N·m bd)"),
        "linear_roller_screw": (-68, -22, "Linear PRS\n(0.55 kg·m², 9.8 N·m bd)"),
    }
    for c, ir, bd, t in pts_b:
        dx, dy, txt = ann_b[t]
        ax.annotate(txt, (c, ir), xytext=(dx, dy), textcoords="offset points", fontsize=7.4, color=TOPO_STYLE[t]["color"], fontweight="bold")
    ax.annotate("Better\n(Transparent & Cheaper)", xy=(150, 0.08), xytext=(175, 0.08), fontsize=7.4, color="#333333",
                arrowprops=dict(arrowstyle="->", color="#333333", lw=1.0), va="center")
    ax.set_xlim(145, 240)
    ax.set_ylim(0.02, 0.82)
    ax.set_xlabel("Unit Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylabel("Reflected Joint Inertia (kg·m²)")
    ax.set_title("(b) Dynamic Transparency vs. Cost", pad=8)

    # --- Panel C: ISO 3408 L10 Walking Fatigue Life (higher better) vs. Cost ---
    ax = axes[2]
    dur_pts = [
        ("linear_ballscrew", float(pareto["linear_ballscrew"]["cost_v1m_excl_brake_usd"]), float(dur["linear_ballscrew_d21_baseline"]["l10_hours_walking_500rpm"]), float(dur["linear_ballscrew_d21_baseline"]["impact_350nm_fos_worst_rom"]), "Ball Screw Ø21\n(FoS 2.5×)", (7, -15)),
        ("linear_ballscrew_d25", bs25_cost, float(dur["linear_ballscrew_d25_equal_l10"]["l10_hours_walking_500rpm"]), float(dur["linear_ballscrew_d25_equal_l10"]["impact_350nm_fos_worst_rom"]), "Ball Screw Ø25\n(FoS 3.2×, +0.6 kg)", (8, 4)),
        ("rotary_harmonic", float(pareto["rotary_harmonic"]["cost_v1m_excl_brake_usd"]), float(dur["rotary_harmonic_shg32_50"]["l10_hours_walking_500rpm"]), float(dur["rotary_harmonic_shg32_50"]["impact_350nm_fos_worst_rom"]), "Harmonic 50:1\n(FoS 1.5× shock)", (8, -6)),
        ("linear_roller_screw", float(pareto["linear_roller_screw"]["cost_v1m_excl_brake_usd"]), float(dur["linear_roller_screw_rv18x10"]["l10_hours_walking_500rpm"]), float(dur["linear_roller_screw_rv18x10"]["impact_350nm_fos_worst_rom"]), "Linear PRS RV18\n(FoS 7.2× shock)", (-72, -24)),
    ]
    for key, c, l10, fos, lbl, (dx, dy) in dur_pts:
        if key == "linear_ballscrew_d25":
            col, mkr = "#009E73", "P"
        else:
            col, mkr = TOPO_STYLE[key]["color"], TOPO_STYLE[key]["marker"]
        ax.scatter(c, l10, s=95, color=col, marker=mkr, edgecolor="black", linewidth=0.7, zorder=4)
        ax.annotate(lbl, (c, l10), xytext=(dx, dy), textcoords="offset points", fontsize=7.4, color=col, fontweight="bold")

    # Pareto frontier (Cost vs L10): BS21 -> BS25 -> Harmonic -> PRS
    ax.plot([p[1] for p in dur_pts], [p[2] for p in dur_pts], color="#444444", linestyle="--", linewidth=1.2, alpha=0.8, zorder=2)
    ax.axhline(10_000, color="#B22222", linestyle=":", linewidth=1.2, alpha=0.85)
    ax.text(238, 8_200, "10,000-hr industrial target", fontsize=7.2, color="#B22222", fontweight="bold", ha="right", va="top")
    ax.set_yscale("log")
    ax.set_xlim(145, 240)
    ax.set_ylim(2000, 320000)
    ax.set_xlabel("Unit Should-Cost at 1M/yr, Excl. Brake (USD)")
    ax.set_ylabel("ISO 3408 / 281 L10 Fatigue Life (hours)")
    ax.set_title("(c) L10 Endurance & Impact FoS vs. Cost", pad=8)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.04), ncol=5, fontsize=8.1, frameon=True)
    fig.tight_layout(rect=[0, 0, 1, 0.91])
    paths = save_figure(fig, "fig3_pareto_fronts")
    print("Saved:", [p.name for p in paths])


if __name__ == "__main__":
    main()
