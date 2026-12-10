"""Structural (model-form) scenarios, scenario tree and break-even conditions.

The Monte Carlo covers parameter uncertainty for FIXED structural choices. This module varies the
structural choices themselves and reports (i) the cheapest topology in every combination (scenario
tree), (ii) which single choice flips the winner, and (iii) break-even conditions: the value of a
price, volume or requirement at which two topologies cost the same.

Structural factors (baseline first):
  joint_bearing   equal_crb        every knee joint carried by a crossed-roller bearing (linear pivot = RB8016 class)
                  thin_section     light-duty boundary: every joint bearing is a thin-section deep-groove pair
                  pivot_excluded   v1 boundary: linear knee pivot bearing outside the system boundary
  qdd_output      large_crb        QDD output bearing around the planetary (RB11015 class)
                  compact_crb      QDD output bearing on a hub (RB8016 class, same as rotary)
  brake           required         every topology carries a torque-sized holding brake
                  excluded         no holding brake costed (e.g., software/posture-based safe state)
  cots_basis      cumulative       COTS tiers read at program quantity Y*V
                  annual           COTS tiers read at annual quantity V
  requirement     baseline / peak_350 / speed_15 / speed_8 / cont_ratio_0.5 (designs re-optimized)
"""
from __future__ import annotations

import copy
import csv
import itertools
import json
import math
from typing import Any

from src.cost_model import RESULTS_DIR, evaluate_actuator_bom, evaluate_cots_item, load_configs
from src.design_optimizer import PRIMARY_TOPOLOGIES, V_REF, evaluate_design_space, scaled_requirement, select_optimum
from src.normalization import load_inputs

SHORT = {"rotary_harmonic": "RH", "linear_ballscrew": "BS", "linear_roller_screw": "PRS", "qdd_planetary": "QDD"}
FACTORS = {
    "joint_bearing": ["equal_crb", "thin_section", "pivot_excluded"],
    "qdd_output": ["large_crb", "compact_crb"],
    "brake": ["required", "excluded"],
    "cots_basis": ["cumulative", "annual"],
    "requirement": ["baseline", "peak_350", "speed_15", "speed_8", "cont_ratio_0.5"],
}
BASELINE = {k: v[0] for k, v in FACTORS.items()}
REQUIREMENT_VARIANTS = {
    "baseline": dict(peak_scale=1.0, speed_scale=1.0),
    "peak_350": dict(peak_scale=1.4, speed_scale=1.0),
    "speed_15": dict(peak_scale=1.0, speed_scale=1.25),
    "speed_8": dict(peak_scale=1.0, speed_scale=8.0 / 12.0),
    "cont_ratio_0.5": dict(peak_scale=1.0, speed_scale=1.0, cont_ratio=0.5),
}
THIN = "bearing_thin_section_pair"
CRB = "bearing_crossed_roller_output"


def apply_structure(topo: str, actuator: dict[str, Any], combo: dict[str, str]) -> dict[str, Any]:
    """Return a scaled BOM with the structural choices applied through cost_design."""
    sb = copy.deepcopy(actuator["scaled_bom"])
    cd = sb.setdefault("cost_design", {})
    subs = dict(cd.get("part_substitutions") or {})
    jb = combo["joint_bearing"]
    if topo.startswith("linear"):
        extras = [e for e in (cd.get("extra_cots") or []) if e["part_id"] != "lin_knee_pivot_bearing"]
        if jb in ("equal_crb", "thin_section"):
            extras.append({"part_id": "lin_knee_pivot_bearing", "name": "Knee pivot joint bearing", "mass_kg": 0.42 if jb == "equal_crb" else 0.09,
                           "items": [{"cots_key": CRB if jb == "equal_crb" else THIN, "qty_mult": 1.0}]})
        cd["extra_cots"] = extras
    if topo == "rotary_harmonic" and jb == "thin_section":
        subs["rh_output_crossed_roller_bearing"] = [{"cots_key": THIN, "qty_mult": 1.0}]
    if topo == "qdd_planetary":
        if jb == "thin_section":
            subs["qdd_output_bearing"] = [{"cots_key": THIN, "qty_mult": 1.0}]
        elif combo["qdd_output"] == "compact_crb":
            subs["qdd_output_bearing"] = [{"cots_key": CRB, "qty_mult": 1.0}]
    cd["part_substitutions"] = subs
    return sb


def config_for(combo: dict[str, str], base_cfg: dict[str, Any]) -> dict[str, Any]:
    if combo["cots_basis"] == BASELINE["cots_basis"]:
        return base_cfg
    cfg = copy.deepcopy(base_cfg)
    cfg["volumes"]["volumes"]["cots_quantity_basis"] = combo["cots_basis"]
    return cfg


def unit_cost(topo: str, actuator: dict[str, Any], combo: dict[str, str], v: float, cfg: dict[str, Any]) -> float:
    r = evaluate_actuator_bom(topo, apply_structure(topo, actuator, combo), float(v), cfg)
    return r["total_incl_brake_usd"] if combo["brake"] == "required" else r["total_excl_brake_usd"]


def optimized_designs_by_requirement() -> dict[str, dict[str, dict[str, Any]]]:
    req0, rh_spec, lin_spec, qdd_spec, ds = load_inputs()
    specs = {"rotary_harmonic": rh_spec, "linear": lin_spec, "qdd_planetary": qdd_spec}
    cfg = load_configs("US")
    out = {}
    for name, kw in REQUIREMENT_VARIANTS.items():
        req = scaled_requirement(req0, **kw)
        rows = evaluate_design_space(req, specs, ds, cfg, [V_REF], PRIMARY_TOPOLOGIES)
        out[name] = {}
        for t in PRIMARY_TOPOLOGIES:
            best = select_optimum(rows, t, V_REF)
            out[name][t] = best["actuator"] if best else None
    return out


def run_scenario_tree(designs_by_req, base_cfg, volumes) -> list[dict[str, Any]]:
    rows = []
    keys = list(FACTORS)
    seen = set()
    for values in itertools.product(*[FACTORS[k] for k in keys]):
        combo = dict(zip(keys, values))
        if combo["joint_bearing"] == "thin_section" and combo["qdd_output"] != "large_crb":
            continue  # qdd_output choice is irrelevant when every joint bearing is thin-section
        sig = tuple(values)
        if sig in seen:
            continue
        seen.add(sig)
        cfg = config_for(combo, base_cfg)
        designs = designs_by_req[combo["requirement"]]
        for v in volumes:
            costs = {t: unit_cost(t, designs[t], combo, v, cfg) for t in PRIMARY_TOPOLOGIES if designs[t] is not None}
            ranked = sorted(costs, key=costs.get)
            n_changed = sum(1 for k in keys if combo[k] != BASELINE[k])
            rows.append({
                **combo,
                "n_factors_changed": n_changed,
                "annual_volume": v,
                **{f"cost_{SHORT[t]}": round(c, 2) for t, c in costs.items()},
                "cheapest": SHORT[ranked[0]],
                "second": SHORT[ranked[1]] if len(ranked) > 1 else "",
                "margin_to_second_pct": round(100.0 * (costs[ranked[1]] / costs[ranked[0]] - 1.0), 2) if len(ranked) > 1 else "",
                "ranking": " < ".join(SHORT[t] for t in ranked),
            })
    return rows


def summarize_tree(rows, volumes) -> dict[str, Any]:
    out: dict[str, Any] = {"winner_share_pct": {}, "single_factor_flips": [], "n_combinations": len({tuple(r[k] for k in FACTORS) for r in rows})}
    for v in volumes:
        sub = [r for r in rows if r["annual_volume"] == v]
        out["winner_share_pct"][str(v)] = {t: round(100.0 * sum(1 for r in sub if r["cheapest"] == t) / len(sub), 1) for t in ("RH", "BS", "QDD")}
    base = {r["annual_volume"]: r for r in rows if r["n_factors_changed"] == 0}
    for r in rows:
        if r["n_factors_changed"] == 1:
            factor = next(k for k in FACTORS if r[k] != BASELINE[k])
            b = base[r["annual_volume"]]
            out["single_factor_flips"].append({
                "factor": factor, "level": r[factor], "annual_volume": r["annual_volume"],
                "baseline_ranking": b["ranking"], "ranking": r["ranking"], "winner_changes": r["cheapest"] != b["cheapest"],
                "ranking_changes": r["ranking"] != b["ranking"],
            })
    return out


def _bisect_log(f, lo: float, hi: float, iters: int = 50) -> float:
    flo = f(lo)
    for _ in range(iters):
        mid = math.sqrt(lo * hi)
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return math.sqrt(lo * hi)


def volume_crossovers(designs, base_cfg) -> list[dict[str, Any]]:
    """Annual volumes at which two topologies' baseline unit costs cross (100 .. 1,000,000 /yr)."""
    grid = [10 ** (2 + 0.1 * k) for k in range(41)]
    out = []
    for a, b in itertools.combinations(PRIMARY_TOPOLOGIES, 2):
        def diff(v, a=a, b=b):
            return unit_cost(a, designs[a], BASELINE, v, base_cfg) - unit_cost(b, designs[b], BASELINE, v, base_cfg)
        d = [diff(v) for v in grid]
        for (v0, d0), (v1, d1) in zip(zip(grid[:-1], d[:-1]), zip(grid[1:], d[1:])):
            if (d0 > 0) != (d1 > 0):
                vx = _bisect_log(diff, v0, v1)
                out.append({"pair": f"{SHORT[a]} vs {SHORT[b]}", "crossover_volume_yr": round(vx, 0),
                            "cheaper_below": SHORT[a] if d0 < 0 else SHORT[b], "cheaper_above": SHORT[b] if d0 < 0 else SHORT[a]})
    return out


def _qty_breakeven(topo_target, part_kind, designs, base_cfg, v, rival_cost) -> tuple[float, float]:
    """Price multiplier m on one bearing line of topo_target at which its cost equals rival_cost.

    Returns (m_star, unit_price_at_v). Cost is affine in m (COTS line enters BOM and EOL-loss linearly).
    """
    a = designs[topo_target]

    def cost_with(m: float) -> float:
        sb = apply_structure(topo_target, a, BASELINE)
        cd = sb["cost_design"]
        if part_kind == "pivot":
            for e in cd["extra_cots"]:
                if e["part_id"] == "lin_knee_pivot_bearing":
                    e["items"] = [{"cots_key": CRB, "qty_mult": m}]
            key = CRB
        else:  # qdd output bearing
            cd["part_substitutions"] = {"qdd_output_bearing": [{"cots_key": "bearing_qdd_output_large", "qty_mult": m}]}
            key = "bearing_qdd_output_large"
        r = evaluate_actuator_bom(topo_target, sb, float(v), base_cfg)
        return r["total_incl_brake_usd"], key

    c0, key = cost_with(0.0)
    c1, _ = cost_with(1.0)
    unit = evaluate_cots_item(key, float(v), base_cfg)["total_usd"]
    m_star = (rival_cost - c0) / (c1 - c0) if c1 != c0 else float("nan")
    return m_star, unit


def price_breakevens(designs, base_cfg, volumes) -> list[dict[str, Any]]:
    out = []
    for v in volumes:
        c = {t: unit_cost(t, designs[t], BASELINE, v, base_cfg) for t in PRIMARY_TOPOLOGIES}
        rival_bs = min(c["rotary_harmonic"], c["qdd_planetary"])
        m, unit = _qty_breakeven("linear_ballscrew", "pivot", designs, base_cfg, v, rival_bs)
        out.append({"condition": "BS cheapest if knee-pivot bearing costs less than", "annual_volume": v,
                    "baseline_item_price_usd": round(unit, 2), "breakeven_price_usd": round(m * unit, 2),
                    "breakeven_multiplier": round(m, 3), "baseline_satisfied": m >= 1.0,
                    "note": "BS never cheapest (even with a free pivot)" if m < 0 else ""})
        m, unit = _qty_breakeven("qdd_planetary", "qdd_out", designs, base_cfg, v, c["rotary_harmonic"])
        out.append({"condition": "QDD cheaper than RH if QDD output bearing costs less than", "annual_volume": v,
                    "baseline_item_price_usd": round(unit, 2), "breakeven_price_usd": round(m * unit, 2),
                    "breakeven_multiplier": round(m, 3), "baseline_satisfied": m >= 1.0,
                    "note": "QDD never cheaper (even with a free output bearing)" if m < 0 else ""})
        # Brake price multiplier at which QDD = RH (brakes are torque-sized: QDD brake is the largest)
        r_q = evaluate_actuator_bom("qdd_planetary", designs["qdd_planetary"]["scaled_bom"], float(v), base_cfg)
        r_r = evaluate_actuator_bom("rotary_harmonic", designs["rotary_harmonic"]["scaled_bom"], float(v), base_cfg)
        db = r_q["brake_addon_usd"] - r_r["brake_addon_usd"]
        m_b = (r_r["total_excl_brake_usd"] - r_q["total_excl_brake_usd"]) / db if db else float("nan")
        out.append({"condition": "QDD cheaper than RH if brake prices are scaled by less than", "annual_volume": v,
                    "baseline_item_price_usd": round(r_q["brake_addon_usd"], 2), "breakeven_price_usd": round(m_b * r_q["brake_addon_usd"], 2),
                    "breakeven_multiplier": round(m_b, 3), "baseline_satisfied": m_b >= 1.0,
                    "note": "QDD cheaper even with no brakes costed" if m_b < 0 and (r_q["total_excl_brake_usd"] > r_r["total_excl_brake_usd"]) is False else ""})
    return out


def requirement_breakevens(map_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Peak-torque values at which the cheapest topology changes (from results/requirement_map.csv)."""
    out = []
    speeds = sorted({float(r["max_speed_rad_s"]) for r in map_rows})
    vols = sorted({int(r["annual_volume"]) for r in map_rows})
    for v in vols:
        for w in speeds:
            sub = sorted((r for r in map_rows if int(r["annual_volume"]) == v and float(r["max_speed_rad_s"]) == w), key=lambda r: float(r["peak_torque_nm"]))
            for r0, r1 in zip(sub[:-1], sub[1:]):
                if r0["cheapest"] != r1["cheapest"]:
                    out.append({"annual_volume": v, "max_speed_rad_s": w, "between_peak_torque_nm": f"{float(r0['peak_torque_nm']):.0f}-{float(r1['peak_torque_nm']):.0f}",
                                "cheapest_below": r0["cheapest"], "cheapest_above": r1["cheapest"]})
    return out


def run_structural_scenarios(write_outputs: bool = True) -> dict[str, Any]:
    base_cfg = load_configs("US")
    volumes = [int(v) for v in base_cfg["volumes"]["volumes"]["annual_actuator_volumes"]]
    designs_by_req = optimized_designs_by_requirement()
    designs = designs_by_req["baseline"]
    tree = run_scenario_tree(designs_by_req, base_cfg, volumes)
    tree_summary = summarize_tree(tree, volumes)
    xovers = volume_crossovers(designs, base_cfg)
    price_be = price_breakevens(designs, base_cfg, volumes)
    req_be = []
    map_path = RESULTS_DIR / "requirement_map.csv"
    if map_path.exists():
        req_be = requirement_breakevens(list(csv.DictReader(map_path.open(encoding="utf-8"))))
    summary = {
        "baseline": BASELINE,
        "factors": FACTORS,
        "requirement_variant_designs": {k: {SHORT[t]: (a["design_variables"] if a else None) for t, a in d.items()} for k, d in designs_by_req.items()},
        "tree_summary": tree_summary,
        "volume_crossovers": xovers,
        "price_breakevens": price_be,
        "requirement_breakevens": req_be,
    }
    if write_outputs:
        for name, rows in (("scenario_tree.csv", tree), ("breakeven_conditions.csv", price_be), ("volume_crossovers.csv", xovers),
                           ("requirement_breakevens.csv", req_be), ("structural_single_factor.csv", tree_summary["single_factor_flips"])):
            if rows:
                with open(RESULTS_DIR / name, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    w.writerows(rows)
        (RESULTS_DIR / "structural_scenarios_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    import time
    t0 = time.time()
    s = run_structural_scenarios()
    print(f"{time.time() - t0:.1f} s, {s['tree_summary']['n_combinations']} combinations")
    print(json.dumps(s["tree_summary"]["winner_share_pct"], indent=1))
    for f in s["tree_summary"]["single_factor_flips"]:
        if f["annual_volume"] in (1000, 10000, 1000000):
            print(f)
    print(s["volume_crossovers"])
    for b in s["price_breakevens"]:
        print(b)
    print(s["requirement_variant_designs"])
