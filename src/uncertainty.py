"""Uncertainty and sensitivity engine: Monte Carlo, grouped Sobol indices, tornado and scenario cases.

- Monte Carlo: N = 2,000 Latin-hypercube draws of every ASSUMED parameter (triangular low/mode/high)
  plus +/-10% on SOURCED macro rates (wages, electricity), with common random numbers across topologies
  so that pairwise comparisons isolate design differences. Designs are held fixed at the optimized
  designs (results/normalized_actuators.json). Medians and 5-95% intervals are the central estimates;
  the deterministic (all-modes) value is reported with its percentile in the MC distribution.
- Grouped Sobol indices (Saltelli first-order, Jansen total-order) for unit costs and for the pairwise
  cost differences that decide the ranking.
- One-at-a-time tornado over 16 engineering/economic driver groups at V = 100, 10,000, 1,000,000 /yr.
- Scenario cases: (A) COTS learning rate b; (B) NdFeB price; (C) manufacturing region.
"""
from __future__ import annotations

import copy
import csv
import json
import math
import random
from pathlib import Path
from typing import Any

from src.cost_model import (
    RESULTS_DIR,
    evaluate_actuator_bom,
    evaluate_all_topologies,
    load_configs,
    val,
)

TOPOLOGIES = (
    "rotary_harmonic",
    "linear_ballscrew",
    "linear_roller_screw",
    "qdd_planetary",
)


def _percentile(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolated percentile (0 <= q <= 100) on an already-sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return sorted_vals[0]
    pos = (q / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _inv_triangular(u: float, low: float, mode: float, high: float) -> float:
    """Inverse CDF of Triangular(low, mode, high) for u in [0, 1]."""
    if high <= low:
        return mode
    mode = max(low, min(high, mode))
    fc = (mode - low) / (high - low)
    if u < fc:
        return low + math.sqrt(u * (high - low) * (mode - low))
    return high - math.sqrt((1.0 - u) * (high - low) * (high - mode))


# Inputs used only by the cost-lever / make-vs-buy analysis (src/cost_levers.py), not by any costed design.
LEVER_ONLY_KEYS = (
    "bearing_rolling_elements_cage_set",
    "encoder_offaxis_chip_on_board",
    "multiturn_counter_addon",
    "solenoid_pawl_lock",
    "bearing_ring_raceway",
)


def _collect_uncertain_targets(cfg: dict[str, Any]) -> list[tuple[str, dict[str, Any], str]]:
    """Discover every ASSUMED scalar/tiered node and uncertain SOURCED macro rate in configs.

    Returns list of (kind, target_dict, label) where kind in {'scalar_assumed', 'cots_tiered_assumed', 'sourced_macro_10pct'}.
    """
    targets: list[tuple[str, dict[str, Any], str]] = []
    macro_keys = {
        "machinist_base_usd_hr",
        "cnc_operator_base_usd_hr",
        "assembler_base_usd_hr",
        "electricity_usd_kwh",
    }

    def walk(obj: Any, path: str = "") -> None:
        if isinstance(obj, dict):
            tag = obj.get("tag")
            if tag == "ASSUMED" and "low" in obj and "high" in obj:
                if "value" in obj:
                    targets.append(("scalar_assumed", obj, path))
                elif "tiers" in obj:
                    targets.append(("cots_tiered_assumed", obj, path))
            elif tag == "SOURCED" and "value" in obj and any(path.endswith(k) for k in macro_keys):
                targets.append(("sourced_macro_10pct", obj, path))
            for k, v in obj.items():
                if k == "tiers":
                    continue
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{path}[{i}]")

    for section in ("volumes", "rates", "materials", "processes", "cots", "bom_map"):
        walk(cfg[section], section)
    return [t for t in targets if not any(k in t[2] for k in LEVER_ONLY_KEYS)]


def prior_asymmetry(targets: list[tuple[str, dict[str, Any], str]]) -> dict[str, Any]:
    """Share of triangular priors whose mode lies below the midpoint of [low, high] (cost-optimistic skew)."""
    sc = [n for k, n, _ in targets if k == "scalar_assumed"]
    tr = [n for k, n, _ in targets if k == "cots_tiered_assumed"]
    sc_below = sum(1 for n in sc if float(n["value"]) < 0.5 * (float(n["low"]) + float(n["high"])))
    tr_below = sum(1 for n in tr if 1.0 < 0.5 * (float(n["low"]) + float(n["high"])))
    return {
        "n_scalar": len(sc), "n_scalar_mode_below_midpoint": sc_below,
        "n_cots_price_ladders": len(tr), "n_cots_mode_below_midpoint": tr_below,
        "share_mode_below_midpoint_pct": round(100.0 * (sc_below + tr_below) / max(1, len(sc) + len(tr)), 1),
    }


def _sample_world(targets, nominals, u_row) -> None:
    """Set every uncertain parameter in-place from a vector of uniforms."""
    for p_idx, (kind, node, _) in enumerate(targets):
        u = u_row[p_idx]
        if kind == "cots_tiered_assumed":
            lo, mode, hi, base_prices = nominals[p_idx]
            mult = _inv_triangular(u, lo, mode, hi)
            for t_dict, p0 in zip(node["tiers"], base_prices):
                t_dict["unit_usd"] = p0 * mult
        else:
            lo, mode, hi = nominals[p_idx]
            node["value"] = _inv_triangular(u, lo, mode, hi)


def _nominals(targets) -> list[Any]:
    out: list[Any] = []
    for kind, node, _ in targets:
        if kind == "scalar_assumed":
            out.append((float(node["low"]), float(node["value"]), float(node["high"])))
        elif kind == "cots_tiered_assumed":
            out.append((float(node["low"]), 1.0, float(node["high"]), [float(t["unit_usd"]) for t in node["tiers"]]))
        else:
            v0 = float(node["value"])
            out.append((0.90 * v0, v0, 1.10 * v0))
    return out


PAIRS = [
    ("linear_ballscrew", "rotary_harmonic"),
    ("linear_ballscrew", "qdd_planetary"),
    ("qdd_planetary", "rotary_harmonic"),
    ("rotary_harmonic", "linear_roller_screw"),
    ("linear_ballscrew", "linear_roller_screw"),
    ("qdd_planetary", "linear_roller_screw"),
]
SHORT = {"rotary_harmonic": "RH", "linear_ballscrew": "BS", "linear_roller_screw": "PRS", "qdd_planetary": "QDD"}


def run_monte_carlo(
    normalized_data: dict[str, Any],
    n_draws: int = 2000,
    seed: int = 42,
    region: str = "US",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Latin-hypercube triangular Monte Carlo over all uncertain parameters (common random numbers)."""
    rng = random.Random(seed)
    base_cfg = load_configs(region=region)
    volumes = [int(v) for v in base_cfg["volumes"]["volumes"]["annual_actuator_volumes"]]
    v_min, v_max = volumes[0], volumes[-1]

    det = {t: {v: evaluate_actuator_bom(t, normalized_data["actuators"][t]["scaled_bom"], float(v), base_cfg) for v in volumes} for t in TOPOLOGIES}

    work_cfg = copy.deepcopy(base_cfg)
    targets = _collect_uncertain_targets(work_cfg)
    n_params = len(targets)
    nominals = _nominals(targets)
    asym = prior_asymmetry(targets)  # must be computed before the in-place sampling below

    lhs_u: list[list[float]] = []
    for _ in range(n_params):
        strata = [(i + rng.random()) / n_draws for i in range(n_draws)]
        rng.shuffle(strata)
        lhs_u.append(strata)

    samples = {m: {t: {v: [] for v in volumes} for t in TOPOLOGIES} for m in ("excl_brake", "incl_brake")}
    vp = {m: {t: [] for t in TOPOLOGIES} for m in ("excl_brake", "incl_brake")}

    for d in range(n_draws):
        _sample_world(targets, nominals, [lhs_u[i][d] for i in range(n_params)])
        for topo in TOPOLOGIES:
            bom = normalized_data["actuators"][topo]["scaled_bom"]
            for v in volumes:
                r = evaluate_actuator_bom(topo, bom, float(v), work_cfg)
                samples["excl_brake"][topo][v].append(r["total_excl_brake_usd"])
                samples["incl_brake"][topo][v].append(r["total_incl_brake_usd"])
            for m in ("excl_brake", "incl_brake"):
                vp[m][topo].append(samples[m][topo][v_min][-1] / samples[m][topo][v_max][-1])

    band_rows: list[dict[str, Any]] = []
    key = {"excl_brake": "total_excl_brake_usd", "incl_brake": "total_incl_brake_usd"}
    for m in ("excl_brake", "incl_brake"):
        for topo in TOPOLOGIES:
            for v in volumes:
                arr = sorted(samples[m][topo][v])
                p05, p25, p50, p75, p95 = (_percentile(arr, q) for q in (5, 25, 50, 75, 95))
                dval = det[topo][v][key[m]]
                band_rows.append({
                    "region": region.upper(),
                    "brake_mode": m,
                    "topology": topo,
                    "annual_volume": v,
                    "mean_usd": round(sum(arr) / n_draws, 2),
                    "p05_usd": round(p05, 2),
                    "p25_usd": round(p25, 2),
                    "p50_median_usd": round(p50, 2),
                    "p75_usd": round(p75, 2),
                    "p95_usd": round(p95, 2),
                    "ci90_halfwidth_pct": round(100.0 * (p95 - p05) / (2.0 * p50), 2),
                    "deterministic_usd": round(dval, 2),
                    "deterministic_percentile": round(100.0 * sum(1 for x in arr if x <= dval) / n_draws, 1),
                    "median_over_deterministic": round(p50 / dval, 3),
                })

    vp_bands = {m: {t: {"p05": round(_percentile(sorted(vp[m][t]), 5), 2), "p50": round(_percentile(sorted(vp[m][t]), 50), 2),
                        "p95": round(_percentile(sorted(vp[m][t]), 95), 2)} for t in TOPOLOGIES} for m in vp}

    rank_rows: list[dict[str, Any]] = []
    for m in ("excl_brake", "incl_brake"):
        for v in volumes:
            st = {t: samples[m][t][v] for t in TOPOLOGIES}
            row: dict[str, Any] = {"region": region.upper(), "brake_mode": m, "annual_volume": v}
            for a, b in PAIRS:
                row[f"p_{SHORT[a]}_lt_{SHORT[b]}_pct"] = round(100.0 * sum(1 for x, y in zip(st[a], st[b]) if x < y) / n_draws, 2)
                diffs = sorted((x - y) / y * 100.0 for x, y in zip(st[a], st[b]))
                row[f"diff_{SHORT[a]}_vs_{SHORT[b]}_median_pct"] = round(_percentile(diffs, 50), 2)
                row[f"diff_{SHORT[a]}_vs_{SHORT[b]}_p05_pct"] = round(_percentile(diffs, 5), 2)
                row[f"diff_{SHORT[a]}_vs_{SHORT[b]}_p95_pct"] = round(_percentile(diffs, 95), 2)
            wins = {t: 0 for t in TOPOLOGIES}
            for i in range(n_draws):
                wins[min(TOPOLOGIES, key=lambda t: st[t][i])] += 1
            for t in TOPOLOGIES:
                row[f"p_cheapest_{SHORT[t]}_pct"] = round(100.0 * wins[t] / n_draws, 2)
            rank_rows.append(row)

    mc_meta = {
        "n_draws": n_draws,
        "seed": seed,
        "n_perturbed_parameters": n_params,
        "prior_asymmetry": asym,
        "design_basis": normalized_data.get("design_basis", ""),
        "volume_penalty_bands": vp_bands,
    }
    return band_rows, rank_rows, mc_meta


SOBOL_GROUPS = [
    ("cots_list_prices", "COTS list-price ladders", lambda k, p: k == "cots_tiered_assumed" or p.endswith("cots_regional_factor")),
    ("cots_floors", "COTS OEM price floors", lambda k, p: p.endswith("floor_fraction_of_max_tier")),
    ("cots_learning", "COTS learning rate b", lambda k, p: p.endswith("cots_wright_learning_rate_b")),
    ("horizon", "Program horizon (amortization)", lambda k, p: p.endswith("program_horizon_years")),
    ("cycle_times", "Process cycle times", lambda k, p: (p.startswith("processes.route_templates") and p.endswith("cycle_min")) or "cycle_mass" in p or "cycle_time_mass" in p),
    ("tooling", "Tooling and dies", lambda k, p: (p.startswith("processes.route_templates") and p.endswith("tooling_usd")) or p.endswith("tooling_cost_regional_factor")),
    ("yields", "Yields and scrap", lambda k, p: (p.startswith("processes.route_templates") and p.endswith("yield_rate")) or "scrap_recovery" in p or "eol_reject" in p),
    ("btf", "Buy-to-fly ratios", lambda k, p: p.endswith(".btf")),
    ("materials", "Material prices", lambda k, p: p.startswith("materials.materials")),
    ("equipment", "Equipment, facility and utilization", lambda k, p: p.startswith("processes.equipment") or (p.startswith("rates.facility_and_capital") and "electricity" not in p)),
    ("labor_energy", "Labor and energy rates", lambda k, p: p.startswith("rates.labor") or "electricity" in p),
    ("assembly", "Assembly and end-of-line test", lambda k, p: p.startswith("processes.assembly_and_test")),
    ("electronics", "Inverter current-to-cost scaling", lambda k, p: p.startswith("cots.electronics_scaling")),
]


def _group_of(kind: str, path: str) -> str:
    for gid, _, rule in SOBOL_GROUPS:
        if rule(kind, path):
            return gid
    raise ValueError(f"Unassigned parameter {path}")


def run_sobol_grouped(normalized_data: dict[str, Any], n_base: int = 1024, seed: int = 7, volumes=(1_000, 10_000, 1_000_000),
                      n_boot: int = 100) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Grouped Sobol indices of unit cost (incl. brake) and of pairwise cost differences.

    Estimators (Jansen 1999; Saltelli et al. 2010): first-order S_g = 1 - E[(f_B - f_ABg)^2] / (2 Var),
    total-order ST_g = E[(f_A - f_ABg)^2] / (2 Var); AB_g = A with group g taken from B; A, B are
    independent Latin-hypercube matrices.
    Cost: n_base * (G + 2) model evaluations. 95% intervals by bootstrap over base rows.
    """
    rng = random.Random(seed)
    cfg = load_configs("US")
    targets = _collect_uncertain_targets(cfg)
    nominals = _nominals(targets)
    groups = [g for g, _, _ in SOBOL_GROUPS]
    gidx = {g: [i for i, (k, _, p) in enumerate(targets) if _group_of(k, p) == g] for g in groups}
    groups = [g for g in groups if gidx[g]]
    n_par = len(targets)

    def lhs_matrix() -> list[list[float]]:
        cols = []
        for _ in range(n_par):
            c = [(i + rng.random()) / n_base for i in range(n_base)]
            rng.shuffle(c)
            cols.append(c)
        return [[cols[j][i] for j in range(n_par)] for i in range(n_base)]

    A = lhs_matrix()
    B = lhs_matrix()

    def outputs(u_row) -> dict[str, float]:
        _sample_world(targets, nominals, u_row)
        out: dict[str, float] = {}
        for v in volumes:
            c = {t: evaluate_actuator_bom(t, normalized_data["actuators"][t]["scaled_bom"], float(v), cfg)["total_incl_brake_usd"] for t in TOPOLOGIES}
            for t in TOPOLOGIES:
                out[f"cost_{SHORT[t]}_V{v}"] = c[t]
            for a, b in PAIRS[:3]:
                out[f"diff_{SHORT[a]}_minus_{SHORT[b]}_V{v}"] = c[a] - c[b]
        return out

    fA = [outputs(r) for r in A]
    fB = [outputs(r) for r in B]
    fAB = {}
    for g in groups:
        rows = []
        for a_row, b_row in zip(A, B):
            r = list(a_row)
            for i in gidx[g]:
                r[i] = b_row[i]
            rows.append(outputs(r))
        fAB[g] = rows

    keys = list(fA[0].keys())
    label = {g: lab for g, lab, _ in SOBOL_GROUPS}

    def indices(rows_idx: list[int], k: str, g: str) -> tuple[float, float]:
        ya = [fA[i][k] for i in rows_idx]
        yb = [fB[i][k] for i in rows_idx]
        yab = [fAB[g][i][k] for i in rows_idx]
        allv = ya + yb
        mu = sum(allv) / len(allv)
        var = sum((x - mu) ** 2 for x in allv) / (len(allv) - 1)
        if var <= 0:
            return 0.0, 0.0
        n = len(rows_idx)
        s1 = 1.0 - sum((b - ab) ** 2 for b, ab in zip(yb, yab)) / (2 * n) / var  # Jansen first order
        st = sum((a - ab) ** 2 for a, ab in zip(ya, yab)) / (2 * n) / var  # Jansen total order
        return s1, st

    out_rows = []
    all_idx = list(range(n_base))
    boots = [[rng.randrange(n_base) for _ in range(n_base)] for _ in range(n_boot)]
    for k in keys:
        mean_k = sum(r[k] for r in fA + fB) / (2 * n_base)
        sd_k = math.sqrt(sum((r[k] - mean_k) ** 2 for r in fA + fB) / (2 * n_base - 1))
        for g in groups:
            s1, st = indices(all_idx, k, g)
            bt = [indices(b, k, g) for b in boots]
            b1 = sorted(x[0] for x in bt)
            bs = sorted(x[1] for x in bt)
            out_rows.append({
                "output": k,
                "group": g,
                "group_label": label[g],
                "n_parameters_in_group": len(gidx[g]),
                "first_order_S": round(s1, 4),
                "first_order_ci95_low": round(_percentile(b1, 2.5), 4),
                "first_order_ci95_high": round(_percentile(b1, 97.5), 4),
                "total_order_ST": round(st, 4),
                "total_order_ci95_low": round(_percentile(bs, 2.5), 4),
                "total_order_ci95_high": round(_percentile(bs, 97.5), 4),
                "output_mean": round(mean_k, 2),
                "output_sd": round(sd_k, 2),
            })
    meta = {"n_base": n_base, "n_groups": len(groups), "n_model_runs": n_base * (len(groups) + 2), "seed": seed,
            "group_sizes": {g: len(gidx[g]) for g in groups}, "n_parameters": n_par}
    return out_rows, meta


def _apply_driver_perturbation(cfg: dict[str, Any], driver_id: str, bound: str) -> None:
    """Mutate a single logical parameter group in cfg to its 'low' or 'high' config bound."""
    assert bound in {"low", "high"}
    proc = cfg["processes"]
    rates = cfg["rates"]
    mats = cfg["materials"]["materials"]
    cots = cfg["cots"]["cots_items"]
    vols = cfg["volumes"]["volumes"]

    prec_routes = (
        "al_structural_complex",
        "al_simple_cover_tube",
        "steel_shaft_or_rotor_bell",
        "strain_wave_flexspline",
        "strain_wave_circular_spline",
        "strain_wave_wg_cam",
        "planetary_qdd_gear",
        "ball_screw_shaft",
        "ball_screw_nut",
        "prs_screw_shaft",
        "prs_nut_and_rollers",
    )

    if driver_id == "precision_cycle_times":
        for rn in prec_routes:
            for reg in ("low_vol", "high_vol"):
                for st in proc["route_templates"][rn][reg]["steps"]:
                    st["cycle_min"]["value"] = float(st["cycle_min"][bound])

    elif driver_id == "precision_yields":
        # Note: higher yield = lower cost; we pass bound directly so Tornado orders cleanly
        for rn in prec_routes:
            for reg in ("low_vol", "high_vol"):
                y = proc["route_templates"][rn][reg]["yield_rate"]
                y["value"] = float(y[bound])

    elif driver_id == "precision_tooling_capex":
        for rn in prec_routes:
            for reg in ("low_vol", "high_vol"):
                t = proc["route_templates"][rn][reg]["tooling_usd"]
                t["value"] = float(t[bound])

    elif driver_id == "equipment_capex":
        for eq in proc["equipment"].values():
            if eq["capex_usd"].get("tag") == "ASSUMED":
                eq["capex_usd"]["value"] = float(eq["capex_usd"][bound])
            else:
                # Derived from Hemsen L22 -> perturb via regional equipment_capex_regional_factor
                pass
        fac_f = rates["facility_and_capital"]["equipment_capex_regional_factor"]
        fac_f["value"] = float(fac_f[bound])

    elif driver_id == "direct_labor_rates":
        mult = 0.90 if bound == "low" else 1.10
        for rk in ("machinist_base_usd_hr", "cnc_operator_base_usd_hr", "assembler_base_usd_hr"):
            rates["labor"][rk]["value"] = float(rates["labor"][rk]["value"]) * mult
        tt = rates["labor"]["test_technician_base_usd_hr"]
        tt["value"] = float(tt[bound])

    elif driver_id == "machine_utilization":
        for uk in ("max_equipment_utilization", "shared_jobshop_utilization"):
            rates["facility_and_capital"][uk]["value"] = float(rates["facility_and_capital"][uk][bound])

    elif driver_id == "cots_wright_b":
        vols["cots_wright_learning_rate_b"]["value"] = float(vols["cots_wright_learning_rate_b"][bound])

    elif driver_id == "output_and_thrust_bearings":
        for bk in (
            "bearing_crossed_roller_output",
            "bearing_qdd_output_large",
            "bearing_angular_contact_thrust_pair",
            "bearing_wg_elliptical",
            "bearing_thin_section_pair",
            "bearing_qdd_planets_and_rotor",
            "bearing_spherical_rod_ends_pair",
        ):
            item = cots[bk]
            item["floor_fraction_of_max_tier"]["value"] = float(item["floor_fraction_of_max_tier"][bound])
            if item.get("tag") == "ASSUMED" and "low" in item:
                m = float(item[bound])
                for t in item["tiers"]:
                    t["unit_usd"] = float(t["unit_usd"]) * m

    elif driver_id == "output_encoder_19bit":
        item = cots["encoder_output_19bit_offaxis"]
        item["floor_fraction_of_max_tier"]["value"] = float(item["floor_fraction_of_max_tier"][bound])

    elif driver_id == "ndfeb_magnet_price":
        mats["ndfeb_sintered_sh"]["price_usd_kg"]["value"] = float(mats["ndfeb_sintered_sh"]["price_usd_kg"][bound])

    elif driver_id == "metals_cu_and_steel":
        for mk in (
            "aluminum_7075_t6",
            "aluminum_6061_t6",
            "aluminum_a380_diecast",
            "steel_4340_sncm439",
            "steel_4140_20mncr5",
            "steel_52100_bearing",
            "steel_1018_backiron",
            "copper_magnet_wire",
        ):
            mats[mk]["price_usd_kg"]["value"] = float(mats[mk]["price_usd_kg"][bound])

    elif driver_id == "assembly_and_eol":
        for topo_asm in proc["assembly_and_test"].values():
            for reg in ("low_vol", "high_vol"):
                topo_asm[reg]["tooling_usd"]["value"] = float(topo_asm[reg]["tooling_usd"][bound])
                for st in topo_asm[reg]["steps"]:
                    st["cycle_min"]["value"] = float(st["cycle_min"][bound])

    elif driver_id == "program_horizon_years":
        vols["program_horizon_years"]["value"] = float(vols["program_horizon_years"][bound])

    elif driver_id == "motor_laminations_winding":
        for rn in ("stator_laminations", "copper_stator_winding", "finished_magnet_segments"):
            for reg in ("low_vol", "high_vol"):
                proc["route_templates"][rn][reg]["tooling_usd"]["value"] = float(
                    proc["route_templates"][rn][reg]["tooling_usd"][bound]
                )
                for st in proc["route_templates"][rn][reg]["steps"]:
                    st["cycle_min"]["value"] = float(st["cycle_min"][bound])

    elif driver_id == "holding_brake_pricing":
        for bk in ("holding_brake_light_3nm", "holding_brake_heavy_10nm"):
            item = cots[bk]
            item["floor_fraction_of_max_tier"]["value"] = float(item["floor_fraction_of_max_tier"][bound])
            m = float(item[bound])
            for t in item["tiers"]:
                t["unit_usd"] = float(t["unit_usd"]) * m

    elif driver_id == "foc_electronics_cots":
        for ek in ("foc_mosfets_12x", "foc_gate_driver_and_mcu", "foc_pcb_fab_passives_connectors"):
            item = cots[ek]
            item["floor_fraction_of_max_tier"]["value"] = float(item["floor_fraction_of_max_tier"][bound])
            if item.get("tag") == "ASSUMED" and "low" in item:
                m = float(item[bound])
                for t in item["tiers"]:
                    t["unit_usd"] = float(t["unit_usd"]) * m
    else:
        raise ValueError(f"Unknown tornado driver: {driver_id}")


TORNADO_DRIVERS = [
    ("precision_cycle_times", "Precision Machining & Grinding Cycle Times"),
    ("precision_yields", "Precision Machining / Grinding Yields"),
    ("precision_tooling_capex", "Precision Dies, Molds & Tooling CapEx"),
    ("equipment_capex", "Machine Tool & Equipment CapEx"),
    ("direct_labor_rates", "Direct Labor Wages & Technician Rates"),
    ("machine_utilization", "Equipment Uptime & Job-Shop Utilization"),
    ("cots_wright_b", "COTS Wright's Law Learning Rate (b = 0.80-0.90)"),
    ("output_and_thrust_bearings", "Output / Thrust Bearings Pricing & OEM Floor"),
    ("output_encoder_19bit", "19-Bit Off-Axis Output Encoder OEM Floor"),
    ("ndfeb_magnet_price", "Sintered NdFeB Magnet Price ($85-$230/kg)"),
    ("metals_cu_and_steel", "Structural Al, Alloy Steel & Copper Prices"),
    ("assembly_and_eol", "Assembly & EOL Dynamometer Test Cycle/Tooling"),
    ("program_horizon_years", "Program Amortization Horizon (3-7 Years)"),
    ("motor_laminations_winding", "Stator Lamination Stamping & Winding Process"),
    ("foc_electronics_cots", "48 V FOC Electronics PCBA & OEM Floor"),
    ("holding_brake_pricing", "Holding Brake Price Ladder & OEM Floor"),
]


def run_tornado_analysis(normalized_data: dict[str, Any], region: str = "US") -> list[dict[str, Any]]:
    """One-at-a-time tornado over all driver groups at V = 100, 10k and 1M (unit cost incl. brake)."""
    base_cfg = load_configs(region=region)
    eval_vols = (100, 10_000, 1_000_000)
    rows: list[dict[str, Any]] = []

    base_res = {
        topo: {v: evaluate_actuator_bom(topo, normalized_data["actuators"][topo]["scaled_bom"], float(v), base_cfg) for v in eval_vols}
        for topo in TOPOLOGIES
    }

    for topo in TOPOLOGIES:
        bom = normalized_data["actuators"][topo]["scaled_bom"]
        for v in eval_vols:
            nom_cost = base_res[topo][v]["total_incl_brake_usd"]
            topo_vol_rows = []
            for drv_id, drv_label in TORNADO_DRIVERS:
                cfg_lo = copy.deepcopy(base_cfg)
                cfg_hi = copy.deepcopy(base_cfg)
                _apply_driver_perturbation(cfg_lo, drv_id, "low")
                _apply_driver_perturbation(cfg_hi, drv_id, "high")
                c_lo_bound = evaluate_actuator_bom(topo, bom, float(v), cfg_lo)["total_incl_brake_usd"]
                c_hi_bound = evaluate_actuator_bom(topo, bom, float(v), cfg_hi)["total_incl_brake_usd"]
                c_min = min(c_lo_bound, c_hi_bound)
                c_max = max(c_lo_bound, c_hi_bound)
                swing = c_max - c_min
                topo_vol_rows.append(
                    {
                        "region": region.upper(),
                        "topology": topo,
                        "annual_volume": v,
                        "driver_id": drv_id,
                        "driver_label": drv_label,
                        "nominal_usd": round(nom_cost, 2),
                        "cost_at_low_param_usd": round(c_lo_bound, 2),
                        "cost_at_high_param_usd": round(c_hi_bound, 2),
                        "min_usd": round(c_min, 2),
                        "max_usd": round(c_max, 2),
                        "swing_usd": round(swing, 2),
                        "swing_pct_of_nominal": round(100.0 * swing / nom_cost, 2),
                    }
                )
            topo_vol_rows.sort(key=lambda r: r["swing_usd"], reverse=True)
            for rank, item in enumerate(topo_vol_rows, 1):
                item["rank"] = rank
            rows.extend(topo_vol_rows)

    return rows


def run_scenario_cases(normalized_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Scenario suites: COTS learning rate, NdFeB price, manufacturing region (designs held fixed)."""
    base_us = load_configs("US")
    base_cn = load_configs("CN")
    volumes = [int(v) for v in base_us["volumes"]["volumes"]["annual_actuator_volumes"]]
    rows: list[dict[str, Any]] = []

    def record_cfg(group: str, scenario: str, cfg: dict[str, Any], topos=TOPOLOGIES, bom_overrides=None):
        for topo in topos:
            bom = bom_overrides[topo] if (bom_overrides and topo in bom_overrides) else normalized_data["actuators"][topo]["scaled_bom"]
            for v in volumes:
                r = evaluate_actuator_bom(topo, bom, float(v), cfg)
                rows.append(
                    {
                        "scenario_group": group,
                        "scenario_name": scenario,
                        "region": cfg["region_code"],
                        "topology": topo,
                        "annual_volume": v,
                        "total_excl_brake_usd": round(r["total_excl_brake_usd"], 2),
                        "brake_addon_usd": round(r["brake_addon_usd"], 2),
                        "total_incl_brake_usd": round(r["total_incl_brake_usd"], 2),
                    }
                )

    # Scenario A: COTS Wright Learning Rate b = 0.80 / 0.85 / 0.90
    for b_val, label in [(0.80, "Wright_b_0.80_Aggressive"), (0.85, "Wright_b_0.85_Baseline"), (0.90, "Wright_b_0.90_Conservative")]:
        c = copy.deepcopy(base_us)
        c["volumes"]["volumes"]["cots_wright_learning_rate_b"]["value"] = b_val
        record_cfg("A_learning_rate", label, c)

    # Scenario B: NdFeB Rare-Earth Magnet Price Swing ($85 / $145 / $230 per kg)
    for m_price, label in [(85.0, "NdFeB_85_USD_kg_Low"), (145.0, "NdFeB_145_USD_kg_Baseline"), (230.0, "NdFeB_230_USD_kg_Shock")]:
        c = copy.deepcopy(base_us)
        c["materials"]["materials"]["ndfeb_sintered_sh"]["price_usd_kg"]["value"] = m_price
        record_cfg("B_magnet_price", label, c)

    # Scenario C: Manufacturing Region (US Primary vs. China Tier-1 Coastal)
    record_cfg("C_region", "US_Primary", base_us)
    record_cfg("C_region", "China_Coastal_Tier1", base_cn)

    return rows


def run_phase6_uncertainty(n_draws: int = 2000, seed: int = 42, write_outputs: bool = True, sobol_n_base: int = 1024) -> dict[str, Any]:
    """Run Monte Carlo, Sobol, tornado and scenario cases and export CSV/JSON artifacts."""
    normalized_data = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))

    band_rows, rank_rows, mc_meta = run_monte_carlo(normalized_data, n_draws=n_draws, seed=seed, region="US")
    tornado_rows = run_tornado_analysis(normalized_data, region="US")
    scenario_rows = run_scenario_cases(normalized_data)
    sobol_rows, sobol_meta = run_sobol_grouped(normalized_data, n_base=sobol_n_base)

    summary = {
        "monte_carlo_meta": mc_meta,
        "sobol_meta": sobol_meta,
        "mc_cost_bands": band_rows,
        "mc_ranking_survival": rank_rows,
        "top3_tornado_drivers_v1m": {
            topo: [
                {"rank": r["rank"], "driver": r["driver_label"], "swing_usd": r["swing_usd"], "swing_pct": r["swing_pct_of_nominal"]}
                for r in tornado_rows
                if r["topology"] == topo and r["annual_volume"] == 1_000_000 and r["rank"] <= 3
            ]
            for topo in TOPOLOGIES
        },
        "top3_tornado_drivers_v100": {
            topo: [
                {"rank": r["rank"], "driver": r["driver_label"], "swing_usd": r["swing_usd"], "swing_pct": r["swing_pct_of_nominal"]}
                for r in tornado_rows
                if r["topology"] == topo and r["annual_volume"] == 100 and r["rank"] <= 3
            ]
            for topo in TOPOLOGIES
        },
    }

    if write_outputs:
        _write_csv(RESULTS_DIR / "mc_cost_bands.csv", band_rows)
        _write_csv(RESULTS_DIR / "mc_ranking_survival.csv", rank_rows)
        _write_csv(RESULTS_DIR / "tornado_drivers.csv", tornado_rows)
        _write_csv(RESULTS_DIR / "scenario_cases.csv", scenario_rows)
        _write_csv(RESULTS_DIR / "sobol_indices.csv", sobol_rows)
        (RESULTS_DIR / "uncertainty_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    import time
    t0 = time.time()
    s = run_phase6_uncertainty(n_draws=2000, seed=42, write_outputs=True)
    meta = s["monte_carlo_meta"]
    print(f"done in {time.time() - t0:.1f} s; {meta['n_perturbed_parameters']} parameters; prior asymmetry {meta['prior_asymmetry']}")
    for r in s["mc_cost_bands"]:
        if r["brake_mode"] == "incl_brake":
            print(f"{r['topology']:20s} V={r['annual_volume']:>7} median {r['p50_median_usd']:8.1f} [{r['p05_usd']:.0f}-{r['p95_usd']:.0f}] det {r['deterministic_usd']:.1f} (pct {r['deterministic_percentile']})")
    for r in s["mc_ranking_survival"]:
        if r["brake_mode"] == "incl_brake":
            print({k: v for k, v in r.items() if k.startswith("p_")}, r["annual_volume"])
