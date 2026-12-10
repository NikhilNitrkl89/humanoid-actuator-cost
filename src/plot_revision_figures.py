"""Figures 1, 2 and 4-8 of the revised manuscript (Figure 3 = src/plot_fig2_cost_breakdown.py).

Every number is read from results/*.csv|json written by the pipeline; nothing is typed in by hand.
"""
from __future__ import annotations

import csv
import json
import math

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure

VOLS = [100, 1_000, 10_000, 100_000, 1_000_000]
VLAB = {100: "100", 1_000: "1k", 10_000: "10k", 100_000: "100k", 1_000_000: "1M"}
SHORT2TOPO = {"RH": "rotary_harmonic", "BS": "linear_ballscrew", "QDD": "qdd_planetary", "PRS": "linear_roller_screw"}


def _csv(name: str) -> list[dict]:
    return list(csv.DictReader((RESULTS_DIR / name).open(encoding="utf-8")))


def _json(name: str) -> dict:
    return json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))


def _vol_axis(ax) -> None:
    ax.set_xscale("log")
    ax.set_xticks(VOLS)
    ax.set_xticklabels([VLAB[v] for v in VOLS])
    ax.xaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_xlabel("Annual production volume V (actuators/yr)")


def fig1_cost_vs_volume() -> None:
    bands = [r for r in _csv("mc_cost_bands.csv") if r["brake_mode"] == "incl_brake"]
    ranks = [r for r in _csv("mc_ranking_survival.csv") if r["brake_mode"] == "incl_brake"]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), gridspec_kw={"width_ratios": [1.35, 1.0]})
    ax = axes[0]
    for topo in TOPO_ORDER:
        sub = sorted((r for r in bands if r["topology"] == topo), key=lambda r: int(r["annual_volume"]))
        xs = [int(r["annual_volume"]) for r in sub]
        st = TOPO_STYLE[topo]
        ax.fill_between(xs, [float(r["p05_usd"]) for r in sub], [float(r["p95_usd"]) for r in sub], color=st["color"], alpha=0.13, lw=0)
        ax.plot(xs, [float(r["p50_median_usd"]) for r in sub], color=st["color"], marker=st["marker"], ls=st["ls"], lw=2.0, ms=5.5, label=st["label"])
        ax.plot(xs, [float(r["deterministic_usd"]) for r in sub], color=st["color"], ls=":", lw=1.0, alpha=0.8)
    _vol_axis(ax)
    ax.set_yscale("log")
    ax.set_yticks([200, 300, 500, 1000, 2000])
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${int(y):,}"))
    ax.yaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_ylabel("Unit manufacturing cost incl. brake (USD)")
    ax.set_title("(a) MC median and 5-95% band (dotted: all-modes point value)", pad=7)
    ax.legend(loc="upper right", fontsize=7.6)

    ax = axes[1]
    for short in ("BS", "RH", "QDD"):
        topo = SHORT2TOPO[short]
        st = TOPO_STYLE[topo]
        rr = sorted(ranks, key=lambda r: int(r["annual_volume"]))
        ax.plot([int(r["annual_volume"]) for r in rr], [float(r[f"p_cheapest_{short}_pct"]) for r in rr], color=st["color"], marker=st["marker"],
                ls=st["ls"], lw=2.0, ms=5.5, label=st["short"])
    _vol_axis(ax)
    ax.set_ylim(-3, 103)
    ax.set_ylabel("Probability of being cheapest (%)")
    ax.set_title("(b) Ranking under parameter uncertainty (N = 2,000)", pad=7)
    ax.axhspan(35, 65, color="#999999", alpha=0.12, lw=0)
    ax.text(1.3e5, 66.5, "indistinguishable", fontsize=7.2, color="#555555", ha="center")
    ax.legend(loc="center left", fontsize=7.6)
    fig.tight_layout()
    save_figure(fig, "fig2_cost_vs_volume")


def fig3_design_space() -> None:
    rows = _csv("design_space_evaluations.csv")
    opt = _json("optimized_designs.json")
    norm = _json("normalized_actuators.json")
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.3), gridspec_kw={"width_ratios": [1.45, 1.0]})
    ax = axes[0]
    for topo in TOPO_ORDER:
        st = TOPO_STYLE[topo]
        sub = [r for r in rows if r["topology"] == topo]
        feas = [r for r in sub if r["feasible"] == "True"]
        inf = [r for r in sub if r["feasible"] != "True"]
        ax.scatter([float(r["mass_incl_brake_kg"]) for r in feas], [float(r["cost_V10000"]) for r in feas], s=26, color=st["color"], marker=st["marker"],
                   alpha=0.75, edgecolor="none", label=f"{st['short']} (feasible {len(feas)}/{len(sub)})")
        ax.scatter([float(r["mass_incl_brake_kg"]) for r in inf], [float(r["cost_V10000"]) for r in inf], s=26, facecolor="none", edgecolor=st["color"],
                   marker=st["marker"], alpha=0.6, lw=0.8)
        a = norm["actuators"][topo]
        c10k = float(opt["selected"][topo]["cost_incl_brake_usd"]["10000"])
        ax.scatter([a["normalized_mass_with_brake_kg"]], [c10k], s=190, marker="*", color=st["color"], edgecolor="black", lw=0.8, zorder=5)
    ax.set_xlabel("Actuator mass incl. brake (kg)")
    ax.set_ylabel("Unit cost at V = 10,000/yr (USD)")
    ax.set_title("(a) Enumerated designs\nfilled = all constraints met, hollow = violated, star = selected", pad=7, fontsize=9.2)
    ax.legend(loc="upper left", fontsize=7.3)

    ax = axes[1]
    labels = ["Peak phase\ncurrent (A rms)", "Brake rating\n(N·m ×10)", "Reflected\ninertia (kg·m² ×100)", "Mass incl.\nbrake (kg ×10)"]
    x = np.arange(len(labels))
    w = 0.2
    for i, topo in enumerate(TOPO_ORDER):
        a = norm["actuators"][topo]
        vals = [a["electrical"]["peak_current_a_rms"], 10 * a["brake_torque_nm"], 100 * a["reflected_inertia_kg_m2"], 10 * a["normalized_mass_with_brake_kg"]]
        st = TOPO_STYLE[topo]
        ax.bar(x + (i - 1.5) * w, vals, width=w, color=st["color"], edgecolor="black", lw=0.5, label=st["short"])
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=7.6)
    ax.set_title("(b) Selected designs\nquantities that set electronics, brake and dynamics", pad=7, fontsize=9.2)
    ax.legend(fontsize=7.2, loc="upper right")
    fig.tight_layout()
    save_figure(fig, "fig1_design_space")


def fig4_validation() -> None:
    val = _json("validation_summary.json")
    b = val["benchmarks"]
    fit = val["fitted_catalog_volume"]["independent"]
    loo = {r["benchmark_id"]: r for r in fit["loo_items"]}
    fig, axes = plt.subplots(1, 3, figsize=(13.4, 4.4), gridspec_kw={"width_ratios": [1.2, 1.0, 1.15]})
    ax = axes[0]
    lo, hi = 150, 3200
    ax.plot([lo, hi], [lo, hi], color="black", lw=1.0)
    f = val["fitted_catalog_volume"]["independent"]["leave_one_out"]["rms_log_error_as_factor"]
    ax.fill_between([lo, hi], [lo / f, hi / f], [lo * f, hi * f], color="#999999", alpha=0.15, lw=0, label=f"±{(f - 1) * 100:.0f}% (LOO RMS log error)")
    for r in b:
        st = TOPO_STYLE[r["topology"]]
        obs, pred = r["observed_price_usd"], r["predicted_price_usd"]
        filled = r["evidence_tier"] == "primary"
        ax.scatter(obs, pred, s=55, marker=st["marker"], color=st["color"] if filled else "white", edgecolor=st["color"], lw=1.3, zorder=4)
        if r["benchmark_id"] in loo:
            ax.annotate("", xy=(obs, loo[r["benchmark_id"]]["loo_pred_usd"]), xytext=(obs, pred), arrowprops=dict(arrowstyle="->", color="#666666", lw=0.8))
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    for a_ in (ax.xaxis, ax.yaxis):
        a_.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${int(y):,}"))
        a_.set_minor_formatter(mticker.NullFormatter())
    ax.set_xticks([200, 500, 1000, 2000])
    ax.set_yticks([200, 500, 1000, 2000])
    ax.set_xlabel("Observed price (USD)")
    ax.set_ylabel("Predicted price (USD)")
    handles = [Patch(facecolor="#777777", label="primary tier (exact list price)"), Patch(facecolor="white", edgecolor="#777777", label="indicative tier (price range)")]
    ax.legend(handles=handles + ax.get_legend_handles_labels()[0], fontsize=7.0, loc="upper left")
    ax.set_title(f"(a) A-priori (markers) → leave-one-out V̂ (arrows); V̂ = {fit['v_hat_yr']:.0f}/yr", pad=7, fontsize=9.0)

    ax = axes[1]
    vp = [r for r in val["volume_penalty_decomposition"] if r["brake_mode"] == "incl_brake"]
    methods = [("retail_volume_share_volume_first_pct", "volume first"), ("retail_volume_share_shapley_pct", "Shapley"),
               ("retail_volume_share_log_pct", "log-ratio"), ("retail_volume_share_markup_first_pct", "markup first")]
    x = np.arange(len(methods))
    w = 0.2
    for i, topo in enumerate(TOPO_ORDER):
        r = next(rr for rr in vp if rr["topology"] == topo)
        st = TOPO_STYLE[topo]
        ax.bar(x + (i - 1.5) * w, [r[k] for k, _ in methods], width=w, color=st["color"], edgecolor="black", lw=0.5, label=st["short"])
    ax.axhline(50, color="black", lw=0.8, ls="--")
    ax.set_xticks(x)
    ax.set_xticklabels([m for _, m in methods])
    ax.set_ylim(0, 100)
    ax.set_ylabel("Volume share of retail price gap (%)")
    ax.set_title("(b) Model gap P_retail(100) − C(1M): attribution", pad=7, fontsize=9.0)
    ax.legend(fontsize=7.0, loc="upper left")

    ax = axes[2]
    og = val["observed_gap_decomposition"]
    names = [r["benchmark_id"].replace("VAL_", "").replace("CAL_", "") for r in og]
    v_ = [r["log_share_volume_pct"] for r in og]
    m_ = [r["log_share_markup_pct"] for r in og]
    u_ = [r["log_share_unexplained_pct"] for r in og]
    y = np.arange(len(og))
    ax.barh(y, v_, color="#0072B2", label="volume (C(V_stated)/C(1M))")
    ax.barh(y, m_, left=v_, color="#E69F00", label="markup (filings)")
    ax.barh(y, u_, left=[a + c for a, c in zip(v_, m_)], color="#BBBBBB", label="unexplained (model error)")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=7.0)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of ln(P_observed / C(1M)) (%)")
    ax.set_title("(c) Observed prices: log decomposition", pad=7, fontsize=9.0)
    ax.legend(fontsize=6.8, loc="upper center", bbox_to_anchor=(0.42, -0.16), ncol=2, frameon=False)
    ax.invert_yaxis()
    fig.tight_layout()
    save_figure(fig, "fig4_validation")


def fig5_sobol() -> None:
    rows = _csv("sobol_indices.csv")
    groups = []
    for r in rows:
        if r["group_label"] not in groups:
            groups.append(r["group_label"])
    outs = [f"cost_{s}_V{v}" for s in ("RH", "BS", "QDD") for v in (1000, 10000, 1000000)] + \
           [f"diff_{p}_V{v}" for p in ("QDD_minus_RH", "BS_minus_RH") for v in (1000, 10000, 1000000)]
    lab = {1000: "1k", 10000: "10k", 1000000: "1M"}
    collab = []
    for o in outs:
        v = int(o.split("_V")[1])
        name = o.split("_V")[0].replace("cost_", "").replace("diff_", "").replace("_minus_", "−")
        collab.append(f"{name}\n{lab[v]}")
    M = np.zeros((len(groups), len(outs)))
    for r in rows:
        if r["output"] in outs:
            M[groups.index(r["group_label"]), outs.index(r["output"])] = max(0.0, float(r["total_order_ST"]))
    order = np.argsort(-M.max(axis=1))
    M = M[order]
    groups = [groups[i] for i in order]
    fig, ax = plt.subplots(figsize=(11.2, 4.9))
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if M[i, j] >= 0.05:
                ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=6.8, color="white" if M[i, j] > 0.5 else "black")
    ax.set_xticks(range(len(outs)))
    ax.set_xticklabels(collab, fontsize=7.2)
    ax.set_yticks(range(len(groups)))
    ax.set_yticklabels(groups, fontsize=7.6)
    ax.axvline(8.5, color="black", lw=1.2)
    ax.grid(False)
    ax.set_title("Total-order Sobol indices S_T (unit cost incl. brake | cost differences that decide the ranking)", pad=8, fontsize=9.5)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("S_T")
    fig.tight_layout()
    save_figure(fig, "fig5_sobol")


def fig6_structural() -> None:
    s = _json("structural_scenarios_summary.json")
    tree = s["tree_summary"]
    fig, axes = plt.subplots(1, 3, figsize=(13.4, 4.3), gridspec_kw={"width_ratios": [1.0, 1.25, 1.1]})
    ax = axes[0]
    bottom = np.zeros(len(VOLS))
    for short in ("BS", "RH", "QDD"):
        vals = np.array([tree["winner_share_pct"][str(v)][short] for v in VOLS])
        st = TOPO_STYLE[SHORT2TOPO[short]]
        ax.bar(range(len(VOLS)), vals, bottom=bottom, color=st["color"], edgecolor="black", lw=0.5, label=st["short"])
        bottom += vals
    ax.set_xticks(range(len(VOLS)))
    ax.set_xticklabels([VLAB[v] for v in VOLS])
    ax.set_xlabel("Annual production volume V (actuators/yr)")
    ax.set_ylabel("Share of structural combinations won (%)")
    ax.set_title(f"(a) Winner share, {tree['n_combinations']} combinations", pad=7, fontsize=9.0)
    ax.legend(fontsize=7.2, loc="lower left")

    ax = axes[1]
    flips = tree["single_factor_flips"]
    levels = []
    for f in flips:
        key = (f["factor"], f["level"])
        if key not in levels:
            levels.append(key)
    vols3 = [1_000, 10_000, 100_000, 1_000_000]
    cmap = {"BS": TOPO_STYLE["linear_ballscrew"]["color"], "RH": TOPO_STYLE["rotary_harmonic"]["color"], "QDD": TOPO_STYLE["qdd_planetary"]["color"]}
    base = {f["annual_volume"]: f["baseline_ranking"].split(" < ")[0] for f in flips}
    rows_lab = ["baseline"] + [f"{a}: {b}" for a, b in levels]
    for j, v in enumerate(vols3):
        w0 = base[v]
        ax.add_patch(plt.Rectangle((j - 0.45, -0.45), 0.9, 0.9, color=cmap[w0], alpha=0.85))
        ax.text(j, 0, w0, ha="center", va="center", fontsize=7.5, color="white", fontweight="bold")
        for i, key in enumerate(levels, start=1):
            f = next(ff for ff in flips if (ff["factor"], ff["level"]) == key and ff["annual_volume"] == v)
            w = f["ranking"].split(" < ")[0]
            ax.add_patch(plt.Rectangle((j - 0.45, i - 0.45), 0.9, 0.9, color=cmap[w], alpha=0.85 if f["winner_changes"] else 0.25))
            ax.text(j, i, w + (" *" if f["winner_changes"] else ""), ha="center", va="center", fontsize=7.2,
                    color="white" if f["winner_changes"] else "black", fontweight="bold" if f["winner_changes"] else "normal")
    ax.set_xlim(-0.5, len(vols3) - 0.5)
    ax.set_ylim(len(rows_lab) - 0.5, -0.5)
    ax.set_xticks(range(len(vols3)))
    ax.set_xticklabels([VLAB[v] for v in vols3])
    ax.set_yticks(range(len(rows_lab)))
    ax.set_yticklabels(rows_lab, fontsize=7.0)
    ax.grid(False)
    ax.set_xlabel("Annual production volume V (actuators/yr)")
    ax.set_title("(b) One choice changed (* = winner flips)", pad=7, fontsize=9.0)

    ax = axes[2]
    be = s["price_breakevens"]
    for cond, color, lab in (("BS cheapest if knee-pivot bearing costs less than", TOPO_STYLE["linear_ballscrew"]["color"], "BS: knee-pivot bearing"),
                             ("QDD cheaper than RH if QDD output bearing costs less than", TOPO_STYLE["qdd_planetary"]["color"], "QDD vs RH: QDD output bearing")):
        sub = sorted((r for r in be if r["condition"] == cond), key=lambda r: r["annual_volume"])
        xs = [r["annual_volume"] for r in sub]
        ax.plot(xs, [max(0.5, r["breakeven_price_usd"]) for r in sub], color=color, lw=2.0, marker="o", ms=4.5, label=f"{lab}: break-even price")
        ax.plot(xs, [r["baseline_item_price_usd"] for r in sub], color=color, lw=1.2, ls="--", label=f"{lab}: baseline price")
    _vol_axis(ax)
    ax.set_yscale("log")
    ax.set_yticks([10, 20, 50, 100, 200])
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${y:,.0f}"))
    ax.yaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_ylabel("Bearing unit price (USD)")
    ax.set_title("(c) Break-even bearing prices", pad=7, fontsize=9.0)
    ax.legend(fontsize=6.6, loc="upper right")
    fig.tight_layout()
    save_figure(fig, "fig6_structural_scenarios")


def fig7_requirement_map() -> None:
    rows = _csv("requirement_map.csv")
    peaks = sorted({float(r["peak_torque_nm"]) for r in rows})
    speeds = sorted({float(r["max_speed_rad_s"]) for r in rows})
    code = {"linear_ballscrew": 0, "rotary_harmonic": 1, "qdd_planetary": 2, "none": 3}
    cm = ListedColormap([TOPO_STYLE["linear_ballscrew"]["color"], TOPO_STYLE["rotary_harmonic"]["color"], TOPO_STYLE["qdd_planetary"]["color"], "#DDDDDD"])
    vols3 = [1_000, 10_000, 1_000_000]
    fig, axes = plt.subplots(1, 3, figsize=(13.0, 4.3), sharey=True)
    for ax, v in zip(axes, vols3):
        M = np.zeros((len(peaks), len(speeds)))
        for r in rows:
            if int(r["annual_volume"]) != v:
                continue
            i, j = peaks.index(float(r["peak_torque_nm"])), speeds.index(float(r["max_speed_rad_s"]))
            M[i, j] = code[r["cheapest"]]
            gap = r["gap_to_runner_up_pct"]
            txt = "" if gap == "" else f"{float(gap):.0f}%"
            ax.text(j, i, txt, ha="center", va="center", fontsize=6.6, color="white")
            if gap != "" and float(gap) < 3.0:
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, hatch="///", edgecolor="white", lw=0))
        ax.imshow(M, cmap=cm, vmin=-0.5, vmax=3.5, origin="lower", aspect="auto")
        ax.set_xticks(range(len(speeds)))
        ax.set_xticklabels([f"{s:g}" for s in speeds])
        ax.set_yticks(range(len(peaks)))
        ax.set_yticklabels([f"{p:.0f}" for p in peaks])
        ax.set_xlabel("Max joint speed (rad/s)")
        ax.grid(False)
        ax.set_title(f"V = {VLAB[v]}/yr", pad=6)
        j0, i0 = speeds.index(12.0), peaks.index(250.0)
        ax.add_patch(plt.Rectangle((j0 - 0.5, i0 - 0.5), 1, 1, fill=False, edgecolor="black", lw=1.6))
    axes[0].set_ylabel("Peak joint torque (N·m)\n(impact and continuous scaled alike)")
    handles = [Patch(color=TOPO_STYLE[t]["color"], label=TOPO_STYLE[t]["short"]) for t in ("linear_ballscrew", "rotary_harmonic", "qdd_planetary")]
    handles.append(Patch(facecolor="#777777", hatch="///", edgecolor="white", label="margin to runner-up < 3%"))
    fig.legend(handles=handles, loc="upper center", ncol=4, fontsize=8, bbox_to_anchor=(0.5, 1.04))
    fig.suptitle("Cheapest feasible re-optimized design (cell text: cost margin to runner-up; box: baseline knee)", y=0.94, fontsize=9.5)
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    save_figure(fig, "fig7_requirement_map")


def fig8_levers() -> None:
    lv = _json("cost_levers_summary.json")
    rows = lv["levers"]
    names = {
        "integrated_output_encoder": "Chip-on-board output encoder",
        "motor_encoder_multiturn_only": "Motor encoder + multi-turn only",
        "pawl_lock_instead_of_brake": "Pawl lock instead of brake",
        "in_house_joint_bearing": "Make joint bearing in-house",
        "china_tier1_region": "China Tier-1 manufacturing",
        "integrated_output_encoder+pawl_lock_instead_of_brake+in_house_joint_bearing": "Encoder + pawl lock + bearing",
    }
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4), gridspec_kw={"width_ratios": [1.35, 1.0]})
    ax = axes[0]
    keys = list(names)
    y = np.arange(len(keys))
    h = 0.13
    k = 0
    for v, alpha in ((10_000, 1.0), (1_000_000, 0.5)):
        for short in ("RH", "BS", "QDD"):
            topo = SHORT2TOPO[short]
            vals = [next(r[f"saving_{short}_pct"] for r in rows if r["lever"] == key and r["annual_volume"] == v) for key in keys]
            ax.barh(y + (k - 2.5) * h, vals, height=h, color=TOPO_STYLE[topo]["color"], alpha=alpha, edgecolor="black", lw=0.4,
                    label=f"{short}, V = {VLAB[v]}")
            k += 1
    ax.set_yticks(y)
    ax.set_yticklabels([names[k_] for k_ in keys], fontsize=7.8)
    ax.invert_yaxis()
    ax.set_xlabel("Unit-cost saving vs. baseline (%)")
    ax.set_title("(a) Cost levers (solid: 10k/yr, light: 1M/yr)", pad=7, fontsize=9.2)
    ax.legend(fontsize=6.8, ncol=2, loc="lower right")

    ax = axes[1]
    mvb = [r for r in lv["make_vs_buy"] if r["bearing_class"] == "crb_rb8016_class"]
    xs = [r["annual_volume"] for r in mvb]
    ax.plot(xs, [r["buy_price_usd"] for r in mvb], color="#0072B2", lw=2.0, marker="o", ms=4.5, label="buy (price model incl. assumed floor)")
    ax.plot(xs, [r["make_total_usd"] for r in mvb], color="#D55E00", lw=2.0, marker="s", ms=4.5, label="make in-house (PBCM rings + elements + assembly)")
    ax.plot(xs, [r["supplier_should_price_usd"] for r in mvb], color="#555555", lw=1.4, ls="--", label="supplier should-price (pooled volume × markup)")
    _vol_axis(ax)
    ax.set_yscale("log")
    ax.set_yticks([10, 20, 50, 100, 200])
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${y:,.0f}"))
    ax.yaxis.set_minor_formatter(mticker.NullFormatter())
    ax.set_ylabel("Crossed-roller joint bearing, RB8016 class (USD)")
    ax.set_title("(b) Make vs. buy of the joint bearing", pad=7, fontsize=9.2)
    ax.legend(fontsize=7.0, loc="upper right")
    fig.tight_layout()
    save_figure(fig, "fig8_levers_make_vs_buy")


def main() -> None:
    apply_rcim_style()
    for f in (fig1_cost_vs_volume, fig3_design_space, fig4_validation, fig5_sobol, fig6_structural, fig7_requirement_map, fig8_levers):
        f()
        print("saved", f.__name__)


if __name__ == "__main__":
    main()
