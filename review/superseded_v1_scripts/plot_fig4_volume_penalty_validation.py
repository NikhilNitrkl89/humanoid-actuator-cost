"""Figure 4: Quantified Volume Penalty Decomposition & Out-of-Sample Validation Parity Plot.

Reads strictly from results/volume_penalty_decomposition.csv, results/validation_results.csv,
and results/shopfloor_validation.csv.
"""
from __future__ import annotations

import csv
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker

from src.plot_style import RESULTS_DIR, TOPO_ORDER, TOPO_STYLE, apply_rcim_style, save_figure


def main() -> None:
    apply_rcim_style()
    vp_rows = {
        r["topology"]: r
        for r in csv.DictReader((RESULTS_DIR / "volume_penalty_decomposition.csv").open(encoding="utf-8"))
        if r["brake_mode"] == "excl_brake"
    }
    val_rows = list(csv.DictReader((RESULTS_DIR / "validation_results.csv").open(encoding="utf-8")))
    shop_rows = list(csv.DictReader((RESULTS_DIR / "shopfloor_validation.csv").open(encoding="utf-8")))

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.9))

    # --- Panel A: Additive Price-to-Scale Decomposition (Low-Vol Retail Price vs. High-Vol Floor) ---
    ax = axes[0]
    x = np.arange(len(TOPO_ORDER))
    w = 0.56
    layers = [
        ("c_mfg_v1m_usd", "Inherent Mass-Prod. Mfg Floor, C(1M)", "#333333"),
        ("delta_mfg_volume_usd", "Pure Mfg Volume Penalty, C(100) − C(1M)", "#0072B2"),
        ("delta_oem_markup_usd", "Audited OEM Markup (FOH+SG&A+R&D+Margin)", "#E69F00"),
        ("delta_dist_markup_usd", "Single-Unit Distributor Channel Margin", "#56B4E9"),
    ]
    bottom = np.zeros(len(TOPO_ORDER))
    for key, lbl, col in layers:
        vals = np.array([float(vp_rows[t][key]) for t in TOPO_ORDER])
        ax.bar(x, vals, width=w, bottom=bottom, color=col, edgecolor="white", linewidth=0.6, label=lbl)
        for i, v in enumerate(vals):
            tot = float(vp_rows[TOPO_ORDER[i]]["p_retail_dist_v100_usd"])
            if v / tot >= 0.14:
                pct_gap = None
                if key == "delta_mfg_volume_usd":
                    pct_gap = float(vp_rows[TOPO_ORDER[i]]["retail_gap_share_volume_pct"])
                elif key == "delta_oem_markup_usd":
                    pct_gap = float(vp_rows[TOPO_ORDER[i]]["retail_gap_share_oem_markup_pct"])
                elif key == "delta_dist_markup_usd":
                    pct_gap = float(vp_rows[TOPO_ORDER[i]]["retail_gap_share_dist_markup_pct"])
                txt_col = "white" if col in {"#333333", "#0072B2"} else "#111111"
                txt = f"${v:,.0f}\n({pct_gap:.0f}%)" if pct_gap is not None else f"${v:,.0f}"
                ax.text(x[i], bottom[i] + 0.5 * v, txt, ha="center", va="center", fontsize=7.3, fontweight="bold", color=txt_col)
        bottom += vals

    for i, t in enumerate(TOPO_ORDER):
        r = vp_rows[t]
        tot_ret = float(r["p_retail_dist_v100_usd"])
        vp_rat = float(r["vp_mfg_ratio_v100_to_v1m"])
        tot_rat = float(r["total_retail_to_v1m_mfg_ratio"])
        ax.text(
            x[i],
            tot_ret * 1.02,
            f"${tot_ret:,.0f}\n({tot_rat:.1f}× | VP {vp_rat:.1f}×)",
            ha="center",
            va="bottom",
            fontsize=7.2,
            fontweight="bold",
            color="#222222",
        )

    ax.set_xticks(x)
    ax.set_xlim(-0.58, 3.58)
    ax.set_xticklabels([TOPO_STYLE[t]["short"].replace(" ", "\n") for t in TOPO_ORDER], fontsize=8.3)
    ax.set_ylabel("Unit Cost / Selling Price (USD / actuator)")
    ax.set_ylim(0, max(float(vp_rows[t]["p_retail_dist_v100_usd"]) for t in TOPO_ORDER) * 1.24)
    ax.set_title("(a) Volume Penalty vs. Commercial Markup Decomposition", pad=9)
    ax.legend(loc="upper left", fontsize=7.2, frameon=True)
    ax.xaxis.grid(False)

    # --- Panel B: Out-of-Sample Market & Shop-Floor Validation Parity Plot (Log-Log) ---
    ax = axes[1]
    grid = np.logspace(1.0, 3.65, 100)
    ax.plot(grid, grid, color="#222222", linewidth=1.3, label="1:1 Exact Parity")
    ax.fill_between(grid, grid * 0.75, grid * 1.25, color="#CCCCCC", alpha=0.35, label="±25% Parity Band")

    # Plot 7 out-of-sample commercial validation benchmarks (uniform V=250 & volume-range error bars)
    label_map = {
        "VAL_RH_SHG25_COMPSET": ("SHG-25-2A", (8, -14)),
        "VAL_RH_ZEROERR_EROB110I": ("eRob110I", (-54, 10)),
        "VAL_LIN_MISUMI_BSS2010_250": ("BSS2010-250", (8, -12)),
        "VAL_LIN_IND_CYLINDER": ("Ind. 7kN Cyl.", (-64, 8)),
        "VAL_PRS_HUMANOID_BENCH": ("Rollvis PRS", (8, -10)),
        "VAL_QDD_UNITREE_A1": ("Unitree A1", (-54, 10)),
        "VAL_QDD_AK80_9": ("AK80-9", (-46, 18)),
    }
    first_val = True
    for r in val_rows:
        if r["split"] != "validation":
            continue
        obs = float(r["observed_price_usd"])
        pred_v250 = float(r["pred_at_uniform_v250_usd"])
        band_lo = float(r["predicted_band_low_usd"])
        band_hi = float(r["predicted_band_high_usd"])
        topo = r["topology"]
        col = TOPO_STYLE[topo]["color"]
        mkr = TOPO_STYLE[topo]["marker"]

        # Asymmetric vertical error bar spanning predicted volume+markup envelope
        y_lo = max(1.0, pred_v250 - min(band_lo, pred_v250))
        y_hi = max(1.0, max(band_hi, pred_v250) - pred_v250)
        ax.errorbar(
            obs,
            pred_v250,
            yerr=[[y_lo], [y_hi]],
            fmt=mkr,
            color=col,
            ecolor=col,
            elinewidth=1.0,
            capsize=2.5,
            markersize=6.5,
            markeredgecolor="black",
            markeredgewidth=0.6,
            zorder=5,
            label="Out-of-Sample Actuators/Screws (7/7 in env.)" if first_val else None,
        )
        first_val = False
        short_lbl, (dx, dy) = label_map[r["benchmark_id"]]
        ax.annotate(short_lbl, (obs, pred_v250), xytext=(dx, dy), textcoords="offset points", fontsize=7.2, color=col, fontweight="bold")

    # Plot direct third-party shop-floor quotes (Xometry CNC US/CN, SLS, JLCPCB)
    shop_labels = {
        "SHOP_CNC_HOUSING_US_Q100": ("Xometry CNC US (+0.2%)", (6, -12)),
        "SHOP_CNC_HOUSING_CN_Q100": ("Xometry CNC CN", (-72, 6)),
        "SHOP_SLS_ENDCAP_US_Q100": ("Xometry SLS", (6, 4)),
        "SHOP_PCBA_6L_CN_Q100": ("JLCPCB 6L PCBA", (6, -10)),
    }
    first_shop = True
    for r in shop_rows:
        obs = float(r["quoted_unit_usd"])
        pred = float(r["predicted_price_usd"])
        ax.scatter(
            obs,
            pred,
            s=65,
            color="#000000",
            marker="*",
            zorder=6,
            label="Direct Shop-Floor Quotes (Xometry/JLCPCB)" if first_shop else None,
        )
        first_shop = False
        slbl, (dx, dy) = shop_labels[r["shop_id"]]
        ax.annotate(slbl, (obs, pred), xytext=(dx, dy), textcoords="offset points", fontsize=7.0, color="#222222")

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(10, 4500)
    ax.set_ylim(10, 4500)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${int(x):,}"))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda y, _: f"${int(y):,}"))
    ax.set_xlabel("Observed Market / Shop-Floor Price (USD)")
    ax.set_ylabel("Frozen Model Predicted Price (USD)")
    ax.set_title("(b) Out-of-Sample Commercial & Shop-Floor Parity", pad=9)
    ax.legend(loc="lower right", fontsize=7.2, frameon=True)

    fig.tight_layout()
    paths = save_figure(fig, "fig4_volume_penalty_and_validation")
    print("Saved:", [p.name for p in paths])


if __name__ == "__main__":
    main()
