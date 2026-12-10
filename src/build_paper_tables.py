"""Generate the LaTeX number macros, manuscript tables and Supplementary Material from results/.

Every quantitative statement in paper/manuscript.tex and paper/supplementary_material.tex is a macro or a
table cell written here from results/*.csv|json, specs/sources.csv and docs/assumptions_log.md.
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Any
from src.build_assumptions_log import plain_language

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"
SPECS_DIR = REPO_ROOT / "specs"
DOCS_DIR = REPO_ROOT / "docs"
PAPER_DIR = REPO_ROOT / "paper"
TABLES_DIR = PAPER_DIR / "tables"

TOPO_ORDER = ("rotary_harmonic", "linear_ballscrew", "qdd_planetary", "linear_roller_screw")
SHORT = {"rotary_harmonic": "RH", "linear_ballscrew": "BS", "qdd_planetary": "QDD", "linear_roller_screw": "PRS"}
TOPO_TEX = {
    "rotary_harmonic": "Rotary strain-wave (RH)",
    "linear_ballscrew": "Linear ball screw (BS)",
    "qdd_planetary": "Quasi-direct drive (QDD)",
    "linear_roller_screw": "Linear roller screw (PRS)",
}
VOLS = (100, 1_000, 10_000, 100_000, 1_000_000)
VNAME = {100: "Hundred", 1_000: "OneK", 10_000: "TenK", 100_000: "HundredK", 1_000_000: "OneM"}
VTEX = {100: "100", 1_000: "1{,}000", 10_000: "10{,}000", 100_000: "100{,}000", 1_000_000: "10$^6$"}


def tex_esc(s: Any) -> str:
    text = str(s)
    repl = [
        ("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"),
        ("{", r"\{"), ("}", r"\}"), ("~", r"$\approx$"), ("^", r"\textasciicircum{}"), ("×", r"$\times$"),
        ("±", r"$\pm$"), ("°", r"$^\circ$"), ("Ø", r"$\varnothing$"), ("·", r"$\cdot$"), ("—", "---"), ("–", "--"),
        ("−", "$-$"), ("≥", r"$\ge$"), ("≤", r"$\le$"), ("≈", r"$\approx$"), ("²", r"$^2$"), ("³", r"$^3$"),
        ("→", r"$\rightarrow$"), ("¥", r"JPY~"), ("€", r"EUR~"), ("µ", r"$\mu$"),
    ]
    for old, new in repl:
        text = text.replace(old, new)
    return text


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def rjson(name: str) -> Any:
    return json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))


def sig(x: float, n: int = 2) -> str:
    """Round to n significant figures for prose (integers keep thousands separators)."""
    if x == 0 or not math.isfinite(x):
        return "0"
    d = n - int(math.floor(math.log10(abs(x)))) - 1
    v = round(x, d)
    if d <= 0:
        return f"{int(round(v)):,}"
    return f"{v:.{d}f}"


def usd(x: float) -> str:
    return f"{x:,.0f}"


def pct(x: float) -> str:
    """Percentages in prose: integer, or one decimal below 10."""
    return f"{x:.1f}" if abs(x) < 10 else f"{x:.0f}"


def rng(vals: list[float], f=pct) -> tuple[str, str]:
    return f(min(vals)), f(max(vals))


# ----------------------------------------------------------------------------------------------- data
def load_all() -> dict[str, Any]:
    d: dict[str, Any] = {}
    d["norm"] = rjson("normalized_actuators.json")
    d["opt"] = rjson("optimized_designs.json")
    d["cost"] = rjson("cost_model_summary.json")["results_by_topology_volume"]
    d["val"] = rjson("validation_summary.json")
    d["unc"] = rjson("uncertainty_summary.json")
    d["struct"] = rjson("structural_scenarios_summary.json")
    d["lev"] = rjson("cost_levers_summary.json")
    d["scal"] = rjson("scaling_validation_summary.json")
    d["bands"] = {(r["brake_mode"], r["topology"], int(r["annual_volume"])): r for r in read_csv(RESULTS_DIR / "mc_cost_bands.csv")}
    d["ranks"] = {(r["brake_mode"], int(r["annual_volume"])): r for r in read_csv(RESULTS_DIR / "mc_ranking_survival.csv")}
    d["sobol"] = read_csv(RESULTS_DIR / "sobol_indices.csv")
    d["scen"] = {(r["scenario_name"], r["topology"], int(r["annual_volume"])): r for r in read_csv(RESULTS_DIR / "scenario_cases.csv")}
    d["shop"] = {r["shop_id"]: r for r in read_csv(RESULTS_DIR / "shopfloor_validation.csv")}
    d["tornado"] = read_csv(RESULTS_DIR / "tornado_drivers.csv")
    d["reqmap"] = read_csv(RESULTS_DIR / "requirement_map.csv")
    d["sources"] = read_csv(SPECS_DIR / "sources.csv")
    d["assump"] = parse_assumptions()
    return d


def parse_assumptions() -> list[list[str]]:
    rows = []
    for line in (DOCS_DIR / "assumptions_log.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| A"):
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) >= 9:
                rows.append(parts[:9])
    return rows


# --------------------------------------------------------------------------------------------- macros
def build_macros(d: dict[str, Any]) -> str:
    norm, act, ref = d["norm"], d["norm"]["actuators"], d["norm"]["reference_actuators"]
    link = norm["linear_linkage_summary"]
    opt, cost, val, unc, st, lev = d["opt"], d["cost"], d["val"], d["unc"], d["struct"], d["lev"]
    bands, ranks = d["bands"], d["ranks"]
    m: list[tuple[str, str]] = []
    add = lambda k, v: m.append((k, str(v)))  # noqa: E731

    # ---- scope and counts
    assump = d["assump"]
    n_assump = len(assump)
    n_cost = sum(1 for r in assump if r[2] == "yes")
    n_design_side = sum(1 for r in assump if r[1] in ("Component specification", "Joint requirement", "Design space"))
    add("NumSources", len(d["sources"]))
    add("NumAssumptions", n_assump)
    add("NumAssumptionsMC", n_cost)
    add("NumAssumptionsDesign", n_design_side)
    add("NumAssumptionsOther", n_assump - n_cost - n_design_side)
    add("NumMCDraws", f"{unc['monte_carlo_meta']['n_draws']:,}")
    add("NumMCPerturbed", unc["monte_carlo_meta"]["n_perturbed_parameters"])
    add("NumMCSourced", unc["monte_carlo_meta"]["n_perturbed_parameters"] - n_cost)
    add("PriorAsymPct", f"{unc['monte_carlo_meta']['prior_asymmetry']['share_mode_below_midpoint_pct']:.0f}")
    sm = unc["sobol_meta"]
    add("SobolNBase", f"{sm['n_base']:,}")
    add("SobolRuns", f"{sm['n_model_runs']:,}")
    add("SobolGroups", sm["n_groups"])
    add("NumDesignsEval", sum(opt["n_designs_evaluated"].values()))
    add("NumDesignsFeasible", sum(opt["n_feasible"].values()))
    add("MaxFixedDesignPenaltyPct", f"{max(opt['max_fixed_design_penalty_pct'].values()):.1f}")
    add("NumStructCombos", st["tree_summary"]["n_combinations"])
    add("RefVolume", f"{opt['reference_volume']:,}")

    # ---- linkage
    add("LinkStrokeMM", f"{link['required_stroke_mm']:.0f}")
    add("LinkDeffMinMM", f"{link['d_eff_min_active_rom_mm']:.0f}")
    add("LinkDeffMaxMM", f"{link['d_eff_max_mm']:.0f}")
    add("LinkPeakForceN", f"{link['peak_force_active_rom_n']:,.0f}")
    add("LinkContForceN", f"{link['cont_force_active_rom_n']:,.0f}")
    add("ImpactForceN", f"{act['linear_ballscrew']['durability']['impact_force_worst_lever_n']:,.0f}")
    add("ScrewEqLoadN", f"{act['linear_ballscrew']['durability']['equivalent_load_n']:,.0f}")
    add("ScrewMeanRPM", f"{act['linear_ballscrew']['durability']['mean_screw_rpm']:.0f}")
    add("ScalingNChecks", d["scal"]["n_checks"])
    add("ScalingMeanAbsPct", f"{d['scal']['mean_abs_error_pct']:.1f}")
    add("ScalingMedianAbsPct", f"{d['scal']['median_abs_error_pct']:.1f}")
    add("ScalingMaxAbsPct", f"{d['scal']['max_abs_error_pct']:.0f}")
    add("ScalingWithinTenPct", f"{d['scal']['share_within_10pct']:.0f}")

    # ---- optimized designs
    for t in TOPO_ORDER:
        a, s = act[t], SHORT[t]
        add(f"Mass{s}", f"{a['normalized_mass_with_brake_kg']:.1f}")
        add(f"Mass{s}NoBrk", f"{a['normalized_mass_no_brake_kg']:.1f}")
        add(f"TD{s}", f"{a['peak_torque_density_nm_per_kg']:.0f}")
        add(f"Iref{s}", f"{a['reflected_inertia_kg_m2']:.2f}")
        add(f"BD{s}", sig(a["estimated_backdrive_torque_nm"]))
        add(f"Cur{s}", f"{a['electrical']['peak_current_a_rms']:.0f}")
        add(f"Brk{s}", sig(a["brake_torque_nm"]))
        add(f"Fos{s}", f"{a['durability']['impact_fos']:.2f}")
        l10 = a["durability"].get("l10_h")
        add(f"Lten{s}", sig(l10) if l10 else "--")
    rh, bs, qdd, prs = (act[t] for t in TOPO_ORDER)
    add("RHRatio", rh["design_variables"]["ratio"])
    add("RHInputRPM", f"{rh['speed']['max_input_rpm']:,.0f}")
    add("RHOilLimitRPM", f"{rh['speed']['limit_rpm']:,.0f}")
    add("RHGreaseLimitRPM", f"{ref['rotary_harmonic']['speed']['limit_rpm']:,.0f}")
    add("RHSizeNumber", f"{rh['reducer_size_number']:.0f}")
    add("BSLead", f"{bs['screw_lead_mm']:.0f}")
    add("BSDia", f"{bs['screw_diameter_mm']:.0f}")
    add("BSCrankMM", f"{1000 * bs['design_variables']['crank_radius_m']:.0f}")
    add("BSScrewRPM", f"{bs['speed']['max_screw_rpm']:,.0f}")
    add("PRSDia", f"{prs['screw_diameter_mm']:.0f}")
    add("QDDRatio", f"{qdd['gear_ratio_or_eq_ratio']:.0f}")
    add("QDDOD", f"{qdd['normalized_od_mm']:.0f}")
    add("QDDRefFos", f"{ref['qdd_planetary']['durability']['impact_fos']:.2f}")
    add("QDDRefGearNm", f"{ref['qdd_planetary']['constraints']['gear_peak_capacity']['value']:.0f}")
    add("IrefRatioRHQDD", f"{rh['reflected_inertia_kg_m2'] / qdd['reflected_inertia_kg_m2']:.1f}")
    add("BrkRatioQDDRH", f"{qdd['brake_torque_nm'] / rh['brake_torque_nm']:.0f}")
    add("CurRatioBSQDD", f"{bs['electrical']['peak_current_a_rms'] / qdd['electrical']['peak_current_a_rms']:.1f}")

    # ---- costs: MC medians (central estimate) and deterministic all-modes values, incl. brake
    meds = {}
    for t in TOPO_ORDER:
        for v in VOLS:
            b = bands[("incl_brake", t, v)]
            meds[(t, v)] = float(b["p50_median_usd"])
            add(f"Med{SHORT[t]}{VNAME[v]}", usd(float(b["p50_median_usd"])))
            add(f"Lo{SHORT[t]}{VNAME[v]}", usd(float(b["p05_usd"])))
            add(f"Hi{SHORT[t]}{VNAME[v]}", usd(float(b["p95_usd"])))
            add(f"Det{SHORT[t]}{VNAME[v]}", usd(cost[t][str(v)]["total_incl_brake_usd"]))
    allb = [bands[("incl_brake", t, v)] for t in TOPO_ORDER for v in VOLS]
    a_, b_ = rng([float(r["median_over_deterministic"]) for r in allb], lambda x: f"{x:.2f}")
    add("MedOverDetMin", a_); add("MedOverDetMax", b_)
    add("DetPctileOneMMax", f"{max(float(bands[('incl_brake', t, 1_000_000)]['deterministic_percentile']) for t in TOPO_ORDER):.0f}")
    vp = unc["monte_carlo_meta"]["volume_penalty_bands"]["incl_brake"]
    a_, b_ = rng([vp[t]["p50"] for t in TOPO_ORDER], lambda x: f"{x:.1f}")
    add("VPMedMin", a_); add("VPMedMax", b_)
    cap = [(cost[t]["100"]["total_incl_brake_usd"] - cost[t]["10000"]["total_incl_brake_usd"])
           / (cost[t]["100"]["total_incl_brake_usd"] - cost[t]["1000000"]["total_incl_brake_usd"]) * 100 for t in TOPO_ORDER]
    a_, b_ = rng(cap, lambda x: f"{x:.0f}")
    add("CaptureTenKMin", a_); add("CaptureTenKMax", b_)
    for t in TOPO_ORDER:
        add(f"Brk{SHORT[t]}AddOneM", usd(cost[t]["1000000"]["total_incl_brake_usd"] - cost[t]["1000000"]["total_excl_brake_usd"]))

    # ---- cost structure (shares of cost excl. brake, cost_breakdown.csv)
    cb = {(r["topology"], int(r["annual_volume"])): r for r in read_csv(RESULTS_DIR / "cost_breakdown.csv")}
    a_, b_ = rng([float(cb[(t, 100)]["pct_precision_machined"]) for t in TOPO_ORDER], lambda x: f"{x:.0f}")
    add("ShareMachHundredMin", a_); add("ShareMachHundredMax", b_)
    a_, b_ = rng([float(cb[(t, 100)]["pct_cots"]) for t in TOPO_ORDER], lambda x: f"{x:.0f}")
    add("ShareCotsHundredMin", a_); add("ShareCotsHundredMax", b_)
    a_, b_ = rng([float(cb[(t, 1_000_000)]["pct_cots"]) for t in TOPO_ORDER[:3]], lambda x: f"{x:.0f}")
    add("ShareCotsOneMMin", a_); add("ShareCotsOneMMax", b_)
    a_, b_ = rng([float(cb[(t, 1_000_000)]["pct_precision_machined"]) for t in TOPO_ORDER[:3]], lambda x: f"{x:.0f}")
    add("ShareMachOneMMin", a_); add("ShareMachOneMMax", b_)
    add("ShareCotsPRSOneM", f"{float(cb[('linear_roller_screw', 1_000_000)]['pct_cots']):.0f}")
    add("ShareMachPRSOneM", f"{float(cb[('linear_roller_screw', 1_000_000)]['pct_precision_machined']):.0f}")
    add("ShareScrapPRSOneM", f"{float(cb[('linear_roller_screw', 1_000_000)]['pct_scrap']):.1f}")

    # ---- ranking probabilities
    for mode, suf in (("incl_brake", ""), ("excl_brake", "NoBrk")):
        for v in VOLS:
            r = ranks[(mode, v)]
            for s in ("RH", "BS", "QDD", "PRS"):
                add(f"PCheap{s}{VNAME[v]}{suf}", pct(float(r[f"p_cheapest_{s}_pct"])))
            add(f"PQDDltRH{VNAME[v]}{suf}", pct(float(r["p_QDD_lt_RH_pct"])))
            add(f"PBSltRH{VNAME[v]}{suf}", pct(float(r["p_BS_lt_RH_pct"])))
            add(f"DQDDRH{VNAME[v]}{suf}", f"{float(r['diff_QDD_vs_RH_median_pct']):+.1f}")
            add(f"DQDDRHLo{VNAME[v]}{suf}", f"{float(r['diff_QDD_vs_RH_p05_pct']):+.0f}")
            add(f"DQDDRHHi{VNAME[v]}{suf}", f"{float(r['diff_QDD_vs_RH_p95_pct']):+.0f}")
    cross = [c for c in st["volume_crossovers"] if "BS" in c["pair"] and c["cheaper_below"] == "BS"]
    add("BSCrossMin", f"{min(c['crossover_volume_yr'] for c in cross):,.0f}")
    add("BSCrossMax", f"{max(c['crossover_volume_yr'] for c in cross):,.0f}")
    add("NumRHQDDCross", sum(1 for c in st["volume_crossovers"] if c["pair"] == "RH vs QDD"))

    # ---- parametric scenarios (incl. brake, 1M/yr)
    sc = d["scen"]
    for name, key in (("Shock", "NdFeB_230_USD_kg_Shock"), ("CN", "China_Coastal_Tier1"), ("BNinety", "Wright_b_0.90_Conservative"),
                      ("BEighty", "Wright_b_0.80_Aggressive")):
        for t in TOPO_ORDER:
            add(f"Scen{name}{SHORT[t]}", usd(float(sc[(key, t, 1_000_000)]["total_incl_brake_usd"])))
    up = [float(sc[("Wright_b_0.90_Conservative", t, 1_000_000)]["total_incl_brake_usd"]) - cost[t]["1000000"]["total_incl_brake_usd"] for t in TOPO_ORDER]
    a_, b_ = rng(up, usd); add("BNinetyUpMin", a_); add("BNinetyUpMax", b_)
    dn = [cost[t]["1000000"]["total_incl_brake_usd"] - float(sc[("Wright_b_0.80_Aggressive", t, 1_000_000)]["total_incl_brake_usd"]) for t in TOPO_ORDER]
    add("BEightyDownMax", f"{max(dn):.2f}")
    lab = [float(r["swing_pct_of_nominal"]) / 2 for r in d["tornado"] if r["driver_id"] == "direct_labor_rates"]
    add("LaborHalfSwingMaxPct", f"{max(lab):.1f}")

    # ---- validation
    ap = val["a_priori_errors_at_stated_volumes"]
    add("ValAPrioriMAPEAll", pct(ap["all_benchmarks"]["mape_pct"]))
    add("ValAPrioriNAll", ap["all_benchmarks"]["n"])
    add("ValAPrioriNegAll", ap["all_benchmarks"]["n_negative_errors"])
    add("ValAPrioriMAPEIndep", pct(ap["independent"]["mape_pct"]))
    add("ValAPrioriNIndep", ap["independent"]["n"])
    add("ValAPrioriMAPEIndepPrimary", pct(ap["independent_primary"]["mape_pct"]))
    add("ValAPrioriNIndepPrimary", ap["independent_primary"]["n"])
    add("ValAPrioriGeoIndep", f"{ap['independent']['geo_mean_pred_to_obs']:.2f}")
    add("ValAPrioriMAPEAnchor", pct(ap["bom_anchor"]["mape_pct"]))
    env = val["envelope_coverage"]
    add("ValEnvIndep", env["independent"]); add("ValEnvAll", env["all_benchmarks"]); add("ValEnvPrimary", env["primary_tier"])
    fit = val["fitted_catalog_volume"]
    add("VhatIndep", f"{fit['independent']['v_hat_yr']:.0f}")
    add("VhatAll", f"{fit['all_benchmarks']['v_hat_yr']:.0f}")
    add("VhatPrimary", f"{fit['primary_tier']['v_hat_yr']:.0f}")
    add("ValInSampleMAPEIndep", pct(fit["independent"]["in_sample"]["mape_pct"]))
    add("ValLOOMAPEIndep", pct(fit["independent"]["leave_one_out"]["mape_pct"]))
    add("ValLOOBiasIndep", f"{fit['independent']['leave_one_out']['mean_signed_error_pct']:+.0f}")
    add("ValLOOFactorIndep", f"{fit['independent']['leave_one_out']['rms_log_error_as_factor']:.2f}")
    add("ValLOOMAPEAll", pct(fit["all_benchmarks"]["leave_one_out"]["mape_pct"]))
    add("ValLOOFactorAll", f"{fit['all_benchmarks']['leave_one_out']['rms_log_error_as_factor']:.2f}")
    loo_abs = [abs(r["loo_signed_error_pct"]) for r in fit["independent"]["loo_items"]]
    add("ValLOOMaxAbsIndep", f"{max(loo_abs):.0f}")
    bm = {b["benchmark_id"]: b for b in val["benchmarks"]}
    add("AnchorErrQDD", f"{bm['CAL_QDD_AK10_9']['signed_error_pct']:+.0f}")
    add("AnchorErrBS", f"{bm['CAL_LIN_THK_BNK2010']['signed_error_pct']:+.0f}")
    shop = d["shop"]
    add("XometryUSErr", f"{float(shop['SHOP_CNC_HOUSING_US_Q100']['signed_error_pct']):+.1f}")
    add("XometryCNErr", f"{float(shop['SHOP_CNC_HOUSING_CN_Q100']['signed_error_pct']):+.0f}")
    add("XometrySLSErr", f"{float(shop['SHOP_SLS_ENDCAP_US_Q100']['signed_error_pct']):+.0f}")
    add("PCBAErr", f"{float(shop['SHOP_PCBA_6L_CN_Q100']['signed_error_pct']):+.0f}")
    add("XometryUSQuote", f"{float(shop['SHOP_CNC_HOUSING_US_Q100']['quoted_unit_usd']):.0f}")

    # ---- markups and decompositions
    mm = val["markup_multipliers"]
    add("MGaapMean", f"{mm['oem_gaap_cogs_to_price_fy25_mean']:.2f}")
    add("MFoh", f"{mm['factory_overhead_to_gaap_cogs']:.2f}")
    add("MDirect", f"{mm['oem_direct_markup_on_pbcm']:.2f}")
    add("MDist", f"{mm['distributor_channel_markup']:.2f}")
    add("MRetail", f"{mm['retail_distributor_markup_on_pbcm']:.2f}")
    vpd = [r for r in val["volume_penalty_decomposition"] if r["brake_mode"] == "incl_brake"]
    for key, name in (("retail_volume_share_shapley_pct", "RetShap"), ("retail_volume_share_log_pct", "RetLog"),
                      ("retail_volume_share_volume_first_pct", "RetVolFirst"), ("retail_volume_share_markup_first_pct", "RetMkpFirst"),
                      ("oem_volume_share_shapley_pct", "OEMShap"), ("oem_volume_share_log_pct", "OEMLog"),
                      ("retail_oem_markup_share_shapley_pct", "RetShapOEM"), ("retail_dist_markup_share_shapley_pct", "RetShapDist")):
        a_, b_ = rng([r[key] for r in vpd], lambda x: f"{x:.0f}")
        add(f"{name}Min", a_); add(f"{name}Max", b_)
    a_, b_ = rng([r["total_retail_to_v1m_mfg_ratio"] for r in vpd], lambda x: f"{x:.0f}")
    add("RetToFloorMin", a_); add("RetToFloorMax", b_)
    og = val["observed_gap_decomposition"]
    for key, name in (("log_share_volume_pct", "ObsVol"), ("log_share_markup_pct", "ObsMkp"), ("log_share_unexplained_pct", "ObsUnex")):
        a_, b_ = rng([r[key] for r in og], lambda x: f"{x:.0f}")
        add(f"{name}Min", a_); add(f"{name}Max", b_)
    add("ObsVolMedian", f"{sorted(r['log_share_volume_pct'] for r in og)[len(og) // 2]:.0f}")

    # ---- Sobol (total order)
    so = {(r["output"], r["group"]): float(r["total_order_ST"]) for r in d["sobol"]}
    a_, b_ = rng([so[(f"cost_{s}_V10000", "cots_learning")] for s in ("RH", "BS", "QDD")], lambda x: f"{x:.2f}")
    add("STLearnTenKMin", a_); add("STLearnTenKMax", b_)
    add("STLearnPRSTenK", f"{so[('cost_PRS_V10000', 'cots_learning')]:.2f}")
    a_, b_ = rng([so[(f"cost_{s}_V1000000", "cots_floors")] for s in ("RH", "BS", "QDD")], lambda x: f"{x:.2f}")
    add("STFloorsOneMMin", a_); add("STFloorsOneMMax", b_)
    add("STFloorsQDDRHOneM", f"{so[('diff_QDD_minus_RH_V1000000', 'cots_floors')]:.2f}")
    add("STFloorsBSQDDOneM", f"{so[('diff_BS_minus_QDD_V1000000', 'cots_floors')]:.2f}")
    add("STListQDDRHTenK", f"{so[('diff_QDD_minus_RH_V10000', 'cots_list_prices')]:.2f}")
    add("STCyclesQDDRHTenK", f"{so[('diff_QDD_minus_RH_V10000', 'cycle_times')]:.2f}")
    add("STCyclesBSRHTenK", f"{so[('diff_BS_minus_RH_V10000', 'cycle_times')]:.2f}")
    add("STLearnBSRHTenK", f"{so[('diff_BS_minus_RH_V10000', 'cots_learning')]:.2f}")
    add("STEquipOneKMax", f"{max(so[(f'cost_{s}_V1000', 'equipment')] for s in ('RH', 'BS', 'QDD', 'PRS')):.2f}")
    add("STAssemblyBSRHOneK", f"{so[('diff_BS_minus_RH_V1000', 'assembly')]:.2f}")

    # ---- structural scenarios and break-evens
    ws = st["tree_summary"]["winner_share_pct"]
    for v in VOLS:
        for s in ("RH", "BS", "QDD"):
            add(f"Win{s}{VNAME[v]}", f"{ws[str(v)][s]:.0f}")
    be = {(r["condition"].split(" ")[0] + ("brake" if "brake" in r["condition"] else "pivot" if "pivot" in r["condition"] else "out"), r["annual_volume"]): r
          for r in st["price_breakevens"]}
    for v in (1_000, 10_000, 1_000_000):
        add(f"BEPivot{VNAME[v]}", usd(be[("BSpivot", v)]["breakeven_price_usd"]))
        add(f"BasePivot{VNAME[v]}", usd(be[("BSpivot", v)]["baseline_item_price_usd"]))
        add(f"BEQDDOut{VNAME[v]}", usd(be[("QDDout", v)]["breakeven_price_usd"]))
        add(f"BaseQDDOut{VNAME[v]}", usd(be[("QDDout", v)]["baseline_item_price_usd"]))
        add(f"BEBrakeMult{VNAME[v]}", f"{be[('QDDbrake', v)]['breakeven_multiplier']:.2f}")
    rv = st["requirement_variant_designs"]
    add("SpeedFifteenBSLead", f"{rv['speed_15']['BS']['lead_mm']:.0f}")
    add("SpeedEightRHRatio", rv["speed_8"]["RH"]["ratio"])
    rm = d["reqmap"]
    for v in (1_000, 10_000, 1_000_000):
        cells = [r for r in rm if int(r["annual_volume"]) == v]
        add(f"MapCells{VNAME[v]}", len(cells))
        for t in ("linear_ballscrew", "rotary_harmonic", "qdd_planetary"):
            add(f"Map{SHORT[t]}{VNAME[v]}", sum(1 for r in cells if r["cheapest"] == t))
        add(f"MapClose{VNAME[v]}", sum(1 for r in cells if r["gap_to_runner_up_pct"] and float(r["gap_to_runner_up_pct"]) < 3.0))
    add("MapNumPeaks", len({r["peak_torque_nm"] for r in rm}))
    add("MapNumSpeeds", len({r["max_speed_rad_s"] for r in rm}))

    # ---- cost levers and make-vs-buy
    lv = {(r["lever"], r["annual_volume"]): r for r in lev["levers"]}
    combo = "integrated_output_encoder+pawl_lock_instead_of_brake+in_house_joint_bearing"
    for key, name in (("integrated_output_encoder", "Enc"), ("motor_encoder_multiturn_only", "MT"), ("pawl_lock_instead_of_brake", "Pawl"),
                      ("in_house_joint_bearing", "Brg"), ("china_tier1_region", "CN"), (combo, "Combo")):
        for v in (10_000, 1_000_000):
            r = lv[(key, v)]
            for s in ("RH", "BS", "QDD"):
                add(f"Lev{name}{s}{VNAME[v]}", f"{r[f'saving_{s}_pct']:.0f}")
            a_, b_ = rng([r[f"saving_{s}_pct"] for s in ("RH", "BS", "QDD")], lambda x: f"{x:.0f}")
            add(f"Lev{name}{VNAME[v]}Min", a_); add(f"Lev{name}{VNAME[v]}Max", b_)
    mv = {(r["bearing_class"], r["annual_volume"]): r for r in lev["make_vs_buy"]}
    for cls, name in (("crb_rb8016_class", "Small"), ("crb_rb11015_class", "Large")):
        for v in (1_000, 10_000, 1_000_000):
            r = mv[(cls, v)]
            add(f"Make{name}{VNAME[v]}", usd(r["make_total_usd"]))
            add(f"Buy{name}{VNAME[v]}", usd(r["buy_price_usd"]))
            add(f"Should{name}{VNAME[v]}", usd(r["supplier_should_price_usd"]))
            add(f"BuyOverShould{name}{VNAME[v]}", f"{r['buy_over_supplier_should_price']:.1f}")
        first_make = min(v for (c, v), r in mv.items() if c == cls and r["decision"] == "make")
        add(f"MakeFrom{name}", f"{first_make:,}")

    lines = ["% Auto-generated by src/build_paper_tables.py from results/. Do not edit by hand."]
    seen = set()
    for name, value in m:
        assert re.fullmatch(r"[A-Za-z]+", name), name
        assert name not in seen, name
        seen.add(name)
        lines.append(f"\\newcommand{{\\{name}}}{{{value}}}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------- tables
def _table(caption: str, label: str, colspec: str, header: list[str], rows: list[str], note: str = "", size: str = r"\scriptsize") -> str:
    out = [r"\begin{table*}[htbp]", r"\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}", size, r"\setlength{\tabcolsep}{3.5pt}",
           r"\resizebox{\textwidth}{!}{%", f"\\begin{{tabular}}{{{colspec}}}", r"\toprule", *header, r"\midrule", *rows, r"\bottomrule",
           r"\end{tabular}%", r"}"]
    if note:
        out.append(r"\par\vspace{2pt}\footnotesize\raggedright " + note)
    out.append(r"\end{table*}")
    return "\n".join(out) + "\n"


def _design_str(t: str, a: dict[str, Any]) -> str:
    dv = a["design_variables"]
    if t == "rotary_harmonic":
        return f"{dv['ratio']}:1, size {a['reducer_size_number']:.0f}, {dv['lubrication']}"
    if t in ("linear_ballscrew", "linear_roller_screw"):
        return f"$\\varnothing${a['screw_diameter_mm']:.0f}$\\times${dv['lead_mm']:.0f}\\,mm, $b$={1000 * dv['crank_radius_m']:.0f}\\,mm"
    return f"{a['gear_ratio_or_eq_ratio']:.0f}:1, $\\varnothing${a['normalized_od_mm']:.0f}\\,mm"


BIND_TEX = {"peak_torque": "peak", "continuous_torque_thermal": "thermal", "l10_life": "$L_{10}$", "gear_peak_capacity": "gear",
            "qdd_ratio_definition": "ratio$\\le$10", "impact_static_fos": "impact", "screw_speed": "speed", "reducer_input_speed": "speed",
            "min_catalog_diameter": "min.\\ size"}


def build_tab1_designs(d: dict[str, Any]) -> str:
    act = d["norm"]["actuators"]
    opt = d["opt"]
    rows = []
    for t in TOPO_ORDER:
        a = act[t]
        binding = opt["selected"][t]["binding"]
        bind = ", ".join(BIND_TEX.get(k, k) for k in binding) or BIND_TEX.get(a.get("screw_sizing_constraint", ""), "--")
        l10 = a["durability"].get("l10_h")
        rows.append(
            f"{TOPO_TEX[t]} & {_design_str(t, a)} & {bind} & {opt['n_feasible'][t]}/{opt['n_designs_evaluated'][t]} & "
            f"{a['normalized_mass_no_brake_kg']:.2f} / {a['normalized_mass_with_brake_kg']:.2f} & {a['peak_torque_density_nm_per_kg']:.0f} & "
            f"{a['achieved_cont_torque_thermal_nm']:.0f} & {a['reflected_inertia_kg_m2']:.2f} & {a['estimated_backdrive_torque_nm']:.1f} & "
            f"{a['electrical']['peak_current_a_rms']:.0f} & {a['brake_torque_nm']:.1f} & "
            f"{(f'{l10:,.0f}' if l10 else '--')} & {a['durability']['impact_fos']:.2f} \\\\"
        )
    header = [
        r"Topology & Selected design & Binding & Feasible & Mass (kg) & Peak TD & $T_c$ & $I_{\text{ref}}$ & Backdrive & $I_{\text{pk}}$ & Brake & $L_{10}$ & Impact \\",
        r" & & constraints & /enum. & no / w.\ brake & (N$\cdot$m/kg) & (N$\cdot$m) & (kg$\cdot$m$^2$) & (N$\cdot$m) & (A$_{\text{rms}}$) & (N$\cdot$m) & (h) & margin \\",
    ]
    note = ("Selection rule: minimum unit cost including the holding brake at $V=\\RefVolume$/yr among designs that meet every constraint "
            "(peak, thermal-continuous and momentary torque; 10{,}000\\,h $L_{10}$ at the common duty; speed limits of reducer, screw and motor; "
            "48\\,V voltage limit). Impact margin: momentary rating / 350\\,N$\\cdot$m (RH, QDD) or $C_{0a}/F_{\\text{impact}}$ "
            "(screws, required $\\ge$2). QDD has no catalogue $L_{10}$ basis; its gear stage is sized by tooth capacity (Section~\\ref{sec:design}).")
    return _table("Constraint-optimized knee actuator designs at the common requirement (250\\,N$\\cdot$m peak, 350\\,N$\\cdot$m impact, "
                  "90\\,N$\\cdot$m continuous, 12\\,rad/s, 48\\,V).", "tab:designs", "llccccccccccc", header, rows, note)


def build_tab2_cost(d: dict[str, Any]) -> str:
    bands, ranks, cost = d["bands"], d["ranks"], d["cost"]
    rows = []
    for t in TOPO_ORDER:
        cells = []
        for v in VOLS:
            b = bands[("incl_brake", t, v)]
            cells.append(f"{usd(float(b['p50_median_usd']))} ({usd(float(b['p05_usd']))}--{usd(float(b['p95_usd']))})")
        rows.append(f"{TOPO_TEX[t]} & " + " & ".join(cells) + f" & {usd(cost[t]['1000000']['total_incl_brake_usd'])} \\\\")
    rows.append(r"\midrule")
    rows.append(r"\multicolumn{7}{l}{\textit{Probability of being the cheapest topology (\%), incl.\ brake / excl.\ brake}} \\")
    for s, t in (("RH", "rotary_harmonic"), ("BS", "linear_ballscrew"), ("QDD", "qdd_planetary")):
        cells = [f"{pct(float(ranks[('incl_brake', v)][f'p_cheapest_{s}_pct']))} / {pct(float(ranks[('excl_brake', v)][f'p_cheapest_{s}_pct']))}" for v in VOLS]
        rows.append(f"{TOPO_TEX[t]} & " + " & ".join(cells) + r" & \\")
    header = [r"Topology & $V=100$ & $V=1{,}000$ & $V=10{,}000$ & $V=100{,}000$ & $V=10^6$ & Point value \\",
              r" & \multicolumn{5}{c}{MC median (5--95\%), USD/actuator incl.\ brake} & $10^6$/yr \\"]
    note = ("Medians are the central estimate; the point value (all parameters at their modes) lies at or below the "
            "\\DetPctileOneMMax th percentile at $10^6$/yr because \\PriorAsymPct\\% of the assumed priors have their mode below the "
            "midpoint of their range. PRS is never cheapest in any draw.")
    return _table(f"Unit manufacturing cost (US, 5-year horizon) of the optimized designs across annual volume $V$ "
                  f"(\\NumMCDraws\\ Latin-hypercube draws over \\NumMCPerturbed\\ parameters, common random numbers across topologies).",
                  "tab:cost", "lcccccc", header, rows, note)


def build_tab3_switchovers() -> str:
    sw = {(r["topology"], r["part_id"]): r for r in read_csv(RESULTS_DIR / "process_switchovers.csv")}
    keep = [("linear_ballscrew", "lin_ball_screw_shaft"), ("linear_roller_screw", "prs_nut_and_rollers"), ("rotary_harmonic", "rh_flexspline"),
            ("qdd_planetary", "qdd_planet_gears"), ("rotary_harmonic", "rh_endcap_and_insulators"), ("rotary_harmonic", "rh_main_housing"),
            ("rotary_harmonic", "rh_copper_winding"), ("rotary_harmonic", "rh_stator_laminations"), ("rotary_harmonic", "rotary_harmonic_assembly_eol"),
            ("qdd_planetary", "qdd_planetary_assembly_eol"), ("qdd_planetary", "qdd_ndfeb_magnets")]
    rows = []
    for k in keep:
        r = sw[k]
        rows.append(f"{tex_esc(r['part_id'])} & {tex_esc(r['low_vol_route'])} & {tex_esc(r['high_vol_route'])} & "
                    f"{float(r['v_star_yr']):,.0f} & {float(r['n_cum_star']):,.0f} \\\\")
    header = [r"Part / stage & Low-volume route & High-volume route & $V^*$ (/yr) & $N_{\text{cum}}^*$ \\"]
    return _table("Representative process switch-over volumes $V^*$ (annual) and $N^*_{\\text{cum}}=5V^*$ at which the high-volume "
                  "route becomes cheaper than the low-volume route; both routes are costed at every $V$ and the cheaper is used.",
                  "tab:switchovers", "lp{4.6cm}p{4.8cm}rr", header, rows)


def build_tab4_markups(d: dict[str, Any]) -> str:
    rows = []
    for r in read_csv(RESULTS_DIR / "markup_summary.csv"):
        f = lambda k: f"{r[k]}\\%" if r[k] else "--"  # noqa: E731
        rows.append(f"{tex_esc(r['company'])} & {r['fiscal_year']} & {r['gross_margin_pct']}\\% & {r['gaap_cogs_to_revenue_mult']}$\\times$ & "
                    f"{f('sga_pct')} & {f('rd_pct')} & {f('op_margin_pct')} & {r['source_id']} \\\\")
    header = [r"Company (ticker) & FY & Gross margin & Revenue/COGS & SG\&A & R\&D & Op.\ margin & Source \\"]
    return _table("Audited FY2024--FY2025 statements of precision-motion manufacturers used for the cost-to-price bridge "
                  "(FY2025 mean revenue/COGS $=\\MGaapMean\\times$; with factory overhead $\\MFoh\\times$: $M_{\\text{direct}}=\\MDirect\\times$; "
                  "with distributor margin $\\MDist\\times$: $M_{\\text{retail}}=\\MRetail\\times$).", "tab:markups", "lccccccc", header, rows)


def build_tab5_validation(d: dict[str, Any]) -> str:
    vr = read_csv(RESULTS_DIR / "validation_results.csv")
    loo = {r["benchmark_id"]: r for r in read_csv(RESULTS_DIR / "validation_loo.csv") if r["fit_set"] == "all_benchmarks"}
    rel = {"bom_anchor": "anchor", "independent": "indep."}
    rows = []
    for r in vr:
        lr = loo[r["benchmark_id"]]
        name = re.sub(r"\s*\((Unscaled )?Phase 2 Baseline\)", "", r["product_name"])
        rows.append(
            f"{tex_esc(name)} & {r['evidence_tier']} & {rel[r['relation_to_model']]} & {r['mfg_region']} & {r['assumed_vol_yr']} & "
            f"{usd(float(r['observed_price_usd']))} & {usd(float(r['predicted_price_usd']))} ({float(r['signed_error_pct']):+.0f}\\%) & "
            f"{usd(float(lr['loo_pred_usd']))} ({float(lr['loo_signed_error_pct']):+.0f}\\%) & "
            f"{'yes' if r['within_uncertainty_envelope'] == 'True' else 'no'} \\\\"
        )
    rows.append(r"\midrule")
    rows.append(r"\multicolumn{9}{l}{\textit{Third-party shop quotes for single parts (Qty 100, no fitting)}} \\")
    for r in read_csv(RESULTS_DIR / "shopfloor_validation.csv"):
        rows.append(f"{tex_esc(r['quote_ref'])} & primary & indep. & {r['mfg_region']} & 100 & {float(r['quoted_unit_usd']):,.2f} & "
                    f"{float(r['predicted_price_usd']):,.2f} ({float(r['signed_error_pct']):+.0f}\\%) & -- & -- \\\\")
    header = [r"Product / quote & Evidence & Relation & Region & Stated $V$ & Observed & A-priori prediction & Leave-one-out & In \\",
              r" & tier & to model & & (/yr) & (USD) & at stated $V$ (error) & at $\hat V$ (error) & envelope \\"]
    note = ("\\emph{Anchor}: the reference BOM of that topology was built from this product, so the row checks the cost engine, not an "
            "independent prediction. \\emph{Primary}: exact list price; \\emph{indicative}: published price range. "
            "Leave-one-out: $\\hat V$ (one common catalogue-SKU volume) refitted without the item, then used to predict it.")
    return _table("Validation against observed prices: errors at the a-priori stated SKU volumes first, then with one fitted common "
                  "catalogue volume $\\hat V$ under leave-one-out cross-validation.", "tab:validation", "p{4.6cm}cccccccc", header, rows, note)


def build_tab6_conditions(d: dict[str, Any]) -> str:
    st = d["struct"]
    flips = st["tree_summary"]["single_factor_flips"]
    lvl_tex = {
        ("joint_bearing", "thin_section"): "Joint bearings: thin-section instead of crossed-roller",
        ("joint_bearing", "pivot_excluded"): "Linear knee pivot carries no crossed-roller bearing",
        ("qdd_output", "compact_crb"): "QDD output bearing: compact (RH-size) crossed-roller",
        ("brake", "excluded"): "No holding brake required",
        ("cots_basis", "annual"): "COTS prices at annual (not cumulative) quantity",
        ("requirement", "peak_350"): "Peak torque 350\\,N$\\cdot$m (impact 490)",
        ("requirement", "speed_15"): "Max speed 15\\,rad/s",
        ("requirement", "speed_8"): "Max speed 8\\,rad/s",
        ("requirement", "cont_ratio_0.5"): "Continuous/peak torque 0.5",
    }
    vols = (1_000, 10_000, 100_000, 1_000_000)
    base = {f["annual_volume"]: f["baseline_ranking"].split(" < ")[0] for f in flips}
    rows = ["Baseline (all choices as in Section~\\ref{sec:boundary}) & " + " & ".join(base[v] for v in vols) + r" \\", r"\midrule"]
    for key, label in lvl_tex.items():
        cells = []
        for v in vols:
            f = next(x for x in flips if (x["factor"], x["level"]) == key and x["annual_volume"] == v)
            w = f["ranking"].split(" < ")[0]
            cells.append(f"\\textbf{{{w}}}" if f["winner_changes"] else w)
        rows.append(f"{label} & " + " & ".join(cells) + r" \\")
    rows.append(r"\midrule")
    rows.append(r"\multicolumn{5}{l}{\textit{Break-even prices at which the cheapest topology changes (baseline price in brackets)}} \\")
    be = st["price_breakevens"]
    for cond, label in (("BS cheapest if knee-pivot bearing costs less than", "BS cheapest if knee-pivot bearing $<$"),
                        ("QDD cheaper than RH if QDD output bearing costs less than", "QDD $<$ RH if QDD output bearing $<$")):
        cells = []
        for v in vols:
            r = next(x for x in be if x["condition"] == cond and x["annual_volume"] == v)
            cells.append(f"\\${usd(r['breakeven_price_usd'])} (\\${usd(r['baseline_item_price_usd'])})")
        rows.append(f"{label} & " + " & ".join(cells) + r" \\")
    cells = []
    for v in vols:
        r = next(x for x in be if x["condition"].startswith("QDD cheaper than RH if brake") and x["annual_volume"] == v)
        cells.append(f"{r['breakeven_multiplier']:.2f}$\\times$")
    rows.append("QDD $<$ RH if all brake prices scaled by $<$ & " + " & ".join(cells) + r" \\")
    header = [r"Condition (one choice changed from baseline) & $V=1{,}000$ & $V=10{,}000$ & $V=100{,}000$ & $V=10^6$ \\"]
    note = ("Cheapest topology among RH, BS and QDD, deterministic, incl.\\ brake unless stated; bold = differs from baseline. "
            "Requirement variants re-run the design optimizer (RH has no feasible design at 15\\,rad/s). "
            f"The full tree of \\NumStructCombos\\ combinations is in Fig.~\\ref{{fig:structural}}a and Supplementary Table~S7.")
    return _table("Conditions under which the cheapest topology changes: structural choices, requirement and break-even prices.",
                  "tab:conditions", "lcccc", header, rows, note)


# ------------------------------------------------------------------------------------------ supplement
def build_supplementary_material(d: dict[str, Any]) -> str:
    sources = d["sources"]
    scaling = read_csv(RESULTS_DIR / "scaling_validation.csv")
    ds_rows = read_csv(RESULTS_DIR / "design_space_evaluations.csv")
    ranks = read_csv(RESULTS_DIR / "mc_ranking_survival.csv")
    sobol = d["sobol"]
    single = read_csv(RESULTS_DIR / "structural_single_factor.csv")
    levers = read_csv(RESULTS_DIR / "cost_levers.csv")
    mvb = read_csv(RESULTS_DIR / "make_vs_buy.csv")
    sc = d["scen"]

    src_tex = [f"{tex_esc(s['source_id'])} & {tex_esc(s['manufacturer_or_author'])} & {tex_esc(plain_language(s['document_title']))} & "
               f"{tex_esc(s['verification_status'])} & {tex_esc(s['access_date'])} \\\\" for s in sources]
    scal_tex = [f"{tex_esc(r['product_family'])} & {tex_esc(r['validated_sibling'])} & {tex_esc(r['metric'])} & "
                f"{float(r['catalog_value']):.4g} & {float(r['predicted_value']):.4g} & {float(r['error_pct']):+.1f}\\% \\\\" for r in scaling]
    sv = d["scal"]
    fam_tex = [f"{tex_esc(k)} & {v:.1f}\\% & {sv['by_family_max_abs_pct'][k]:.1f}\\% \\\\" for k, v in sv["by_family_mean_abs_pct"].items()]

    ds_tex = []
    for r in ds_rows:
        dv = json.loads(r["design"])
        dvs = ", ".join(f"{k}={v}" for k, v in dv.items())
        ds_tex.append(f"{SHORT[r['topology']]} & {tex_esc(dvs)} & {'yes' if r['feasible'] == 'True' else 'no'} & "
                      f"{tex_esc(r['violations'].replace(';', ', ')) or '--'} & {float(r['mass_incl_brake_kg']):.2f} & "
                      f"{float(r['peak_current_a_rms']):.0f} & {float(r['brake_torque_nm']):.1f} & {usd(float(r['cost_V10000']))} & "
                      f"{usd(float(r['cost_V1000000']))} \\\\")

    rank_tex = []
    for r in ranks:
        rank_tex.append(
            f"{'incl.' if r['brake_mode'] == 'incl_brake' else 'excl.'} & {int(r['annual_volume']):,} & "
            + " & ".join(f"{pct(float(r[f'p_{p}_pct']))} [{float(r[f'diff_{p.replace('_lt_', '_vs_')}_p05_pct']):+.0f}, "
                         f"{float(r[f'diff_{p.replace('_lt_', '_vs_')}_p95_pct']):+.0f}]"
                         for p in ("BS_lt_RH", "QDD_lt_RH", "BS_lt_QDD", "RH_lt_PRS"))
            + r" \\")

    groups = []
    for r in sobol:
        if r["group"] not in groups:
            groups.append(r["group"])
    glab = {r["group"]: (r["group_label"], r["n_parameters_in_group"]) for r in sobol}
    outs = [f"cost_{s}_V{v}" for v in (10000, 1000000) for s in ("RH", "BS", "QDD")] + \
           [f"diff_{p}_V{v}" for v in (10000, 1000000) for p in ("QDD_minus_RH", "BS_minus_RH")]
    so = {(r["output"], r["group"]): r for r in sobol}
    sob_tex = []
    for g in groups:
        cells = [f"{max(0.0, float(so[(o, g)]['total_order_ST'])):.2f}" for o in outs]
        sob_tex.append(f"{tex_esc(glab[g][0])} ({glab[g][1]}) & " + " & ".join(cells) + r" \\")
    sob_head = " & ".join(o.replace("cost_", "").replace("diff_", "").replace("_minus_", "$-$").replace("_V10000", " 10k")
                          .replace("_V1000000", " 1M") for o in outs)

    single_tex = [f"{tex_esc(r['factor'])} & {tex_esc(r['level'])} & {int(r['annual_volume']):,} & {r['baseline_ranking']} & {r['ranking']} & "
                  f"{'yes' if r['winner_changes'] == 'True' else ''} \\\\" for r in single]

    lev_tex = [f"{tex_esc(r['lever'].replace('+', ' + '))} & {int(r['annual_volume']):,} & {usd(float(r['cost_RH']))} & {usd(float(r['cost_BS']))} & "
               f"{usd(float(r['cost_QDD']))} & {r['ranking']} & {float(r['saving_RH_pct']):.0f} / {float(r['saving_BS_pct']):.0f} / "
               f"{float(r['saving_QDD_pct']):.0f} \\\\" for r in levers]
    mvb_tex = [f"{tex_esc(r['bearing_class'])} & {int(r['annual_volume']):,} & {float(r['make_rings_usd']):.1f} & {float(r['make_total_usd']):.1f} & "
               f"{float(r['buy_price_usd']):.1f} & {tex_esc(r['buy_regime'])} & {r['decision']} & {float(r['supplier_should_price_usd']):.1f} & "
               f"{float(r['buy_over_supplier_should_price']):.1f} \\\\" for r in mvb]

    scen_defs = [("Baseline (US, $b=0.85$, NdFeB \\$145/kg)", "Wright_b_0.85_Baseline"), ("COTS discount exponent $b=0.80$", "Wright_b_0.80_Aggressive"),
                 ("COTS discount exponent $b=0.90$", "Wright_b_0.90_Conservative"), ("NdFeB \\$85/kg", "NdFeB_85_USD_kg_Low"),
                 ("NdFeB \\$230/kg", "NdFeB_230_USD_kg_Shock"), ("China Tier-1 coastal plant", "China_Coastal_Tier1")]
    scen_tex = []
    for lbl, key in scen_defs:
        for v in (10_000, 1_000_000):
            scen_tex.append(f"{lbl} & {v:,} & " + " & ".join(usd(float(sc[(key, t, v)]["total_incl_brake_usd"])) for t in TOPO_ORDER) + r" \\")

    assump_tex = []
    for aid, use, inmc, key, nom, lo, hi, units, rat in d["assump"]:
        key_clean = key.strip("`")
        key_wrap = (tex_esc(key_clean).replace(r"\_", r"\_\allowbreak{}").replace(".", r".\allowbreak{}")
                    .replace(":", r":\allowbreak{}").replace("[", r"[\allowbreak{}"))
        rat_s = rat if len(rat) <= 170 else rat[:167] + "..."
        assump_tex.append(f"{tex_esc(aid)} & {tex_esc(use)} & {inmc} & \\texttt{{\\tiny {key_wrap}}} & {tex_esc(nom)} & {tex_esc(lo)} & "
                          f"{tex_esc(hi)} & {tex_esc(units)} & {tex_esc(rat_s)} \\\\")

    L = [
        r"\documentclass[10pt,letterpaper]{article}",
        r"\usepackage[margin=0.65in]{geometry}",
        r"\usepackage{amsmath,amssymb}",
        r"\usepackage{booktabs,longtable,array,graphicx,xcolor,xurl,microtype}",
        r"\usepackage[colorlinks=true,linkcolor=blue!60!black,urlcolor=blue!60!black]{hyperref}",
        r"\usepackage[utf8]{inputenc}",
        r"\input{generated_macros.tex}",
        r"\title{\textbf{Supplementary Material:} Should-cost of humanoid knee actuators across production volume}",
        r"\author{Nikhil Kumar$^{1}$, Nilesh Kumar$^{2}$ \\ \small $^1$Independent Researcher, Sunnyvale, CA, USA \quad $^2$Independent Researcher, San Jose, CA, USA}",
        r"\date{}",
        r"\begin{document}",
        r"\maketitle",
        r"\tableofcontents",
        r"\clearpage",
        r"\section*{S1. Source ledger}\addcontentsline{toc}{section}{S1. Source ledger}",
        f"All {len(sources)} datasheets, filings, distributor price checks, shop quotes and literature anchors used as inputs.",
        r"\scriptsize",
        r"\begin{longtable}{l>{\raggedright\arraybackslash}p{3.2cm}>{\raggedright\arraybackslash}p{6.5cm}ll}",
        r"\toprule", r"ID & Manufacturer / author & Document & Status & Accessed \\", r"\midrule", r"\endhead",
        *src_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S2. Catalogue scaling-law validation}\addcontentsline{toc}{section}{S2. Catalogue scaling-law validation}",
        (f"Each scaling law was used to predict a catalogue sibling of its baseline product. Across the {sv['n_checks']} checks the absolute "
         f"error has mean {sv['mean_abs_error_pct']:.1f}\\%, median {sv['median_abs_error_pct']:.1f}\\% and maximum {sv['max_abs_error_pct']:.1f}\\%; "
         f"{sv['share_within_10pct']:.0f}\\% of checks fall within $\\pm$10\\%. The Kollmorgen thermal-model row reproduces the anchor motor's own "
         "rating (a self-check); the sibling motors are the out-of-sample test."),
        r"\begin{center}\small\begin{tabular}{lcc}\toprule Product family & Mean $|$error$|$ & Max $|$error$|$ \\ \midrule",
        *fam_tex, r"\bottomrule\end{tabular}\end{center}",
        r"\scriptsize", r"\begin{longtable}{lllrrr}", r"\toprule", r"Product family & Sibling & Metric & Catalogue & Predicted & Error \\",
        r"\midrule", r"\endhead", *scal_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S3. Enumerated design space}\addcontentsline{toc}{section}{S3. Enumerated design space}",
        (f"All \\NumDesignsEval\\ enumerated designs (\\NumDesignsFeasible\\ feasible). Continuous sizes (motor and reducer scale, screw "
         "diameter, QDD gear-stage scale) are set by the binding constraint for each combination of discrete variables. Costs in USD incl.\\ "
         "brake. Violations list the constraints a design fails."),
        r"\scriptsize", r"\begin{longtable}{l>{\raggedright\arraybackslash}p{5.2cm}c>{\raggedright\arraybackslash}p{3.2cm}rrrrr}",
        r"\toprule", r"Topo. & Design variables & Feasible & Violations & Mass (kg) & $I_{\text{pk}}$ (A) & Brake (N$\cdot$m) & $C$(10k) & $C$(1M) \\",
        r"\midrule", r"\endhead", *ds_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S4. Monte Carlo pairwise comparisons}\addcontentsline{toc}{section}{S4. Monte Carlo pairwise comparisons}",
        (f"Probability (\\%) that the first topology is cheaper, with the 5--95\\% interval of the relative cost difference "
         f"(first minus second, \\% of second) in brackets; {unc_n(d)} common-random-number draws."),
        r"\scriptsize", r"\begin{longtable}{llcccc}", r"\toprule",
        r"Brake & $V$ (/yr) & $P$(BS$<$RH) & $P$(QDD$<$RH) & $P$(BS$<$QDD) & $P$(RH$<$PRS) \\", r"\midrule", r"\endhead",
        *rank_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S5. Grouped Sobol indices}\addcontentsline{toc}{section}{S5. Grouped Sobol indices}",
        (f"Total-order indices $S_T$ of \\SobolGroups\\ parameter groups (number of parameters in brackets), Jansen estimators with "
         f"Latin-hypercube $A$/$B$ matrices, $N=\\SobolNBase$ base samples (\\SobolRuns\\ model runs), 100 bootstrap resamples for 95\\% intervals "
         "(\\texttt{results/sobol\\_indices.csv} also gives first-order indices and intervals). Outputs at $V=1{,}000$ are in the CSV file."),
        r"\scriptsize", r"\setlength{\tabcolsep}{2.5pt}", r"\begin{longtable}{p{4.2cm}" + "c" * len(outs) + "}", r"\toprule",
        f"Group & {sob_head} \\\\", r"\midrule", r"\endhead", *sob_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S6. One-at-a-time sensitivity and parametric scenarios}\addcontentsline{toc}{section}{S6. One-at-a-time sensitivity and parametric scenarios}",
        r"\begin{figure}[h!]\centering\includegraphics[width=\textwidth]{../figures/figS1_tornado_v1m.pdf}",
        r"\caption*{Figure S1a. One-at-a-time swings of the largest drivers at $V=10^6$/yr (incl.\ brake).}\end{figure}",
        r"\begin{figure}[h!]\centering\includegraphics[width=\textwidth]{../figures/figS1b_tornado_v100.pdf}",
        r"\caption*{Figure S1b. As Figure S1a at $V=100$/yr.}\end{figure}",
        r"\clearpage",
        r"\begin{figure}[h!]\centering\includegraphics[width=\textwidth]{../figures/figS2_scenarios.pdf}",
        r"\caption*{Figure S2. Parametric scenarios: COTS volume-discount exponent, NdFeB price, manufacturing region and torque-sized brake cost.}\end{figure}",
        r"\begin{center}\small\begin{tabular}{lccccc}\toprule Scenario (incl.\ brake) & $V$ & RH & BS & QDD & PRS \\ \midrule",
        *scen_tex, r"\bottomrule\end{tabular}\end{center}", r"\clearpage",
        r"\section*{S7. Structural scenario tree: single-factor changes}\addcontentsline{toc}{section}{S7. Structural scenario tree: single-factor changes}",
        r"\scriptsize", r"\begin{longtable}{llrllc}", r"\toprule", r"Factor & Level & $V$ (/yr) & Baseline ranking & Ranking & Winner changes \\",
        r"\midrule", r"\endhead", *single_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        r"\section*{S8. Cost levers and make-versus-buy}\addcontentsline{toc}{section}{S8. Cost levers and make-versus-buy}",
        r"\scriptsize", r"\begin{longtable}{>{\raggedright\arraybackslash}p{5.2cm}rrrrlc}", r"\toprule",
        r"Lever & $V$ & RH & BS & QDD & Ranking & Saving RH/BS/QDD (\%) \\", r"\midrule", r"\endhead", *lev_tex, r"\bottomrule", r"\end{longtable}",
        r"\begin{longtable}{lrrrrlcrr}", r"\toprule",
        r"Bearing class & $V$ & Make: rings & Make: total & Buy & Buy regime & Decision & Supplier should-price & Buy / should \\",
        r"\midrule", r"\endhead", *mvb_tex, r"\bottomrule", r"\end{longtable}", r"\normalsize", r"\clearpage",
        f"\\section*{{S9. Assumptions table ({len(d['assump'])} entries)}}\\addcontentsline{{toc}}{{section}}{{S9. Assumptions table}}",
        ("Every \\texttt{ASSUMED} input with nominal value, bounds, units and rationale. \\emph{Use} states where the entry acts; "
         "\\emph{MC} marks the \\NumAssumptionsMC\\ cost-model entries perturbed by the Monte Carlo (which also varies \\NumMCSourced\\ sourced "
         "wage and electricity rates by $\\pm$10\\%)."),
        r"\tiny", r"\setlength{\tabcolsep}{2.0pt}",
        r"\begin{longtable}{lp{1.3cm}c>{\raggedright\arraybackslash}p{3.0cm}>{\centering\arraybackslash}p{1.6cm}ccc>{\raggedright\arraybackslash}p{3.2cm}}",
        r"\toprule", r"ID & Use & MC & File / key & Nom. & Low & High & Units & Rationale \\", r"\midrule", r"\endhead",
        *assump_tex, r"\bottomrule", r"\end{longtable}",
        r"\end{document}",
    ]
    return "\n".join(L) + "\n"


def unc_n(d: dict[str, Any]) -> str:
    return f"{d['unc']['monte_carlo_meta']['n_draws']:,}"


# ------------------------------------------------------------------------------------- markdown mirror
def build_markdown_mirror() -> str:
    tex = (PAPER_DIR / "manuscript.tex").read_text(encoding="utf-8")
    macros = dict(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}\{([^}]*)\}", (PAPER_DIR / "generated_macros.tex").read_text(encoding="utf-8")))
    body = tex
    for k in sorted(macros, key=len, reverse=True):
        body = re.sub(rf"\\{k}(?![A-Za-z])(?:\{{\}})?(?:\\(?=\s))?", lambda m_, v=macros[k]: v, body)
    title_m = re.search(r"\\title\{([^}]+)\}", body)
    abs_m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, re.S)
    kw_m = re.search(r"\\begin\{keyword\}(.*?)\\end\{keyword\}", body, re.S)
    main_m = re.search(r"\\end\{frontmatter\}(.*?)\\bibliographystyle", body, re.S)

    def clean(s: str) -> str:
        s = re.sub(r"\\begin\{figure\*?\}\[.*?\]\s*\\centering\s*\\includegraphics\[.*?\]\{\.\./figures/([^}]+)\.pdf\}\s*\\caption\{(.*?)\}\s*\\label\{[^}]+\}\s*\\end\{figure\*?\}",
                   lambda mm: f"\n![{mm.group(2)}](../figures/{mm.group(1)}.png)\n", s, flags=re.S)
        s = re.sub(r"\\input\{tables/([^}]+)\}", lambda mm: f"\n> *[Table: `paper/tables/{mm.group(1)}`]*\n", s)
        s = re.sub(r"\\section\*?\{([^}]+)\}", r"\n## \1\n", s)
        s = re.sub(r"\\subsection\*?\{([^}]+)\}", r"\n### \1\n", s)
        s = re.sub(r"\\subsubsection\*?\{([^}]+)\}", r"\n#### \1\n", s)
        s = re.sub(r"\\label\{[^}]+\}", "", s)
        s = re.sub(r"\\textbf\{([^}]+)\}", r"**\1**", s)
        s = re.sub(r"\\emph\{([^}]+)\}", r"*\1*", s)
        s = re.sub(r"\\texttt\{([^}]+)\}", r"`\1`", s)
        s = re.sub(r"\\cite\{([^}]+)\}", r"[\1]", s)
        s = re.sub(r"\\ref\{([^}]+)\}", r"[\1]", s)
        for env in ("itemize", "enumerate"):
            s = s.replace(f"\\begin{{{env}}}", "").replace(f"\\end{{{env}}}", "")
        s = re.sub(r"^\s*\\item\s+", "- ", s, flags=re.M)
        s = s.replace(r"\$", "$").replace(r"\%", "%").replace(r"\&", "&").replace(r"\_", "_")
        s = s.replace(r"\,", " ").replace("---", "—").replace("--", "–").replace("~", " ")
        return re.sub(r"\n{3,}", "\n\n", s).strip()

    md = [f"# {title_m.group(1) if title_m else 'Manuscript'}", "",
          "**Authors:** Nikhil Kumar (Sunnyvale, CA, USA) and Nilesh Kumar (San Jose, CA, USA)  ",
          "**Target journal:** *Mechatronics* (Elsevier, `elsarticle`)", "", "## Abstract", "", clean(abs_m.group(1)) if abs_m else "", "",
          "**Keywords:** " + (clean(kw_m.group(1)).replace(r"\sep", "; ") if kw_m else ""), "", clean(main_m.group(1)) if main_m else "", "",
          "## References", "", "See `paper/references.bib`."]
    return "\n".join(md) + "\n"


def main() -> None:
    PAPER_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    for old in TABLES_DIR.glob("*.tex"):
        old.unlink()
    d = load_all()
    (PAPER_DIR / "generated_macros.tex").write_text(build_macros(d), encoding="utf-8")
    (TABLES_DIR / "tab1_designs.tex").write_text(build_tab1_designs(d), encoding="utf-8")
    (TABLES_DIR / "tab2_cost.tex").write_text(build_tab2_cost(d), encoding="utf-8")
    (TABLES_DIR / "tab3_switchovers.tex").write_text(build_tab3_switchovers(), encoding="utf-8")
    (TABLES_DIR / "tab4_markups.tex").write_text(build_tab4_markups(d), encoding="utf-8")
    (TABLES_DIR / "tab5_validation.tex").write_text(build_tab5_validation(d), encoding="utf-8")
    (TABLES_DIR / "tab6_conditions.tex").write_text(build_tab6_conditions(d), encoding="utf-8")
    (PAPER_DIR / "supplementary_material.tex").write_text(build_supplementary_material(d), encoding="utf-8")
    if (PAPER_DIR / "manuscript.tex").exists():
        (PAPER_DIR / "manuscript.md").write_text(build_markdown_mirror(), encoding="utf-8")
    print("Built generated_macros.tex, 6 tables, supplementary_material.tex and manuscript.md.")


if __name__ == "__main__":
    main()
