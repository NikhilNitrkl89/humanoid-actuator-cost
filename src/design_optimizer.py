"""Constrained minimum-cost design selection for each actuator topology.

For every topology the discrete design variables (strain-wave ratio and lubrication; screw lead
and crank radius; planetary ratio) are enumerated, the continuous sizes (reducer size, screw
diameter, motor diameter, gear-stage scale) are set by the binding constraint inside
src/normalization.py, and each design is priced with the PBCM engine (src/cost_model.py).
The selected design is the cheapest one that satisfies every constraint at the reference
annual volume. The same procedure is repeated over a grid of joint requirements to build the
requirement maps (which topology is cheapest for which joint).

Outputs:
  results/design_space_evaluations.csv   every enumerated design: constraints, mass, cost(V)
  results/optimized_designs.json         selected designs + volume-wise optimum envelope
  results/normalized_actuators.json      'actuators' replaced by the optimized designs
                                         ('reference_actuators' keeps the catalog-anchored designs)
  results/requirement_map.csv            cheapest feasible topology over requirement grids
"""
from __future__ import annotations

import copy
import csv
import json
import math
from pathlib import Path
from typing import Any

from src.cost_model import evaluate_actuator_bom, load_configs
from src.normalization import RESULTS_DIR, build_design, load_inputs

V_REF = 10000
TOPOLOGIES = ["rotary_harmonic", "linear_ballscrew", "linear_roller_screw", "qdd_planetary"]
PRIMARY_TOPOLOGIES = ["rotary_harmonic", "linear_ballscrew", "qdd_planetary"]


def enumerate_designs(topology: str, ds: dict[str, Any]) -> list[dict[str, Any]]:
    if topology == "rotary_harmonic":
        return [{"ratio": int(n), "lubrication": lub} for n in ds["rotary_harmonic"]["ratios"] for lub in ds["rotary_harmonic"]["lubrication_options"]]
    if topology == "linear_ballscrew":
        return [{"lead_mm": float(p), "crank_b_m": float(b)} for p in ds["linear_screw"]["leads_mm"] for b in ds["linear_screw"]["crank_radius_m"]]
    if topology == "linear_roller_screw":
        return [{"lead_mm": float(p), "crank_b_m": float(b)} for p in ds["linear_screw"]["roller_screw_leads_mm"] for b in ds["linear_screw"]["crank_radius_m"]]
    if topology == "qdd_planetary":
        return [{"ratio": float(n), "gear_capacity_rule": True} for n in ds["qdd_planetary"]["ratios"]]
    raise ValueError(topology)


def scaled_requirement(req: dict[str, Any], peak_scale: float = 1.0, speed_scale: float = 1.0, cont_ratio: float | None = None) -> dict[str, Any]:
    """Requirement variant: peak/impact/continuous torque scaled together (or continuous set by ratio), speeds scaled together."""
    r = copy.deepcopy(req)
    jr = r["joint_requirement"]
    tp0 = float(jr["peak_torque_nm"]["value"])
    jr["peak_torque_nm"]["value"] = tp0 * peak_scale
    jr["momentary_impact_torque_nm"]["value"] = float(jr["momentary_impact_torque_nm"]["value"]) * peak_scale
    if cont_ratio is None:
        jr["continuous_torque_nm"]["value"] = float(jr["continuous_torque_nm"]["value"]) * peak_scale
    else:
        jr["continuous_torque_nm"]["value"] = tp0 * peak_scale * cont_ratio
    jr["max_angular_velocity_rad_s"]["value"] = float(jr["max_angular_velocity_rad_s"]["value"]) * speed_scale
    jr["rated_angular_velocity_rad_s"]["value"] = float(jr["rated_angular_velocity_rad_s"]["value"]) * speed_scale
    return r


def evaluate_design_space(req, specs, ds, cfg, volumes, topologies=TOPOLOGIES) -> list[dict[str, Any]]:
    rows = []
    for topo in topologies:
        for params in enumerate_designs(topo, ds):
            a, _, _ = build_design(topo, params, req, specs, ds)
            costs = {}
            for v in volumes:
                res = evaluate_actuator_bom(topo, a["scaled_bom"], float(v), cfg)
                costs[int(v)] = res["total_incl_brake_usd"]
            rows.append({"topology": topo, "params": params, "actuator": a, "cost_incl_brake": costs})
    return rows


def select_optimum(rows: list[dict[str, Any]], topo: str, volume: int) -> dict[str, Any] | None:
    cands = [r for r in rows if r["topology"] == topo and r["actuator"]["feasible"]]
    if not cands:
        return None
    return min(cands, key=lambda r: (r["cost_incl_brake"][volume], r["actuator"]["normalized_mass_with_brake_kg"]))


def _flat_row(r: dict[str, Any], volumes: list[int]) -> dict[str, Any]:
    a = r["actuator"]
    out = {
        "topology": r["topology"],
        "design": json.dumps(a["design_variables"], sort_keys=True),
        "feasible": a["feasible"],
        "violations": ";".join(a["violations"]),
        "mass_incl_brake_kg": a["normalized_mass_with_brake_kg"],
        "peak_current_a_rms": a["electrical"]["peak_current_a_rms"],
        "brake_torque_nm": a["brake_torque_nm"],
        "reflected_inertia_kg_m2": a["reflected_inertia_kg_m2"],
        "l10_h": a["durability"]["l10_h"],
        "impact_fos": a["durability"]["impact_fos"],
    }
    for k, c in a["constraints"].items():
        out[f"margin_{k}"] = c["margin"]
    for v in volumes:
        out[f"cost_V{v}"] = round(r["cost_incl_brake"][v], 2)
    return out


def run_design_optimization(write_outputs: bool = True) -> dict[str, Any]:
    req, rh_spec, lin_spec, qdd_spec, ds = load_inputs()
    specs = {"rotary_harmonic": rh_spec, "linear": lin_spec, "qdd_planetary": qdd_spec}
    cfg = load_configs("US")
    volumes = [int(v) for v in cfg["volumes"]["volumes"]["annual_actuator_volumes"]]
    rows = evaluate_design_space(req, specs, ds, cfg, volumes)

    selected, envelope = {}, {}
    for topo in TOPOLOGIES:
        best = select_optimum(rows, topo, V_REF)
        if best is None:
            raise RuntimeError(f"No feasible design for {topo}")
        selected[topo] = best
        envelope[topo] = {}
        for v in volumes:
            bv = select_optimum(rows, topo, v)
            envelope[topo][v] = {
                "design": bv["actuator"]["design_variables"],
                "cost_usd": round(bv["cost_incl_brake"][v], 2),
                "fixed_design_cost_usd": round(best["cost_incl_brake"][v], 2),
                "fixed_design_penalty_pct": round(100.0 * (best["cost_incl_brake"][v] / bv["cost_incl_brake"][v] - 1.0), 2),
            }

    summary = {
        "reference_volume": V_REF,
        "selection_rule": "minimum unit cost incl. brake at the reference annual volume subject to all constraints",
        "n_designs_evaluated": {t: sum(1 for r in rows if r["topology"] == t) for t in TOPOLOGIES},
        "n_feasible": {t: sum(1 for r in rows if r["topology"] == t and r["actuator"]["feasible"]) for t in TOPOLOGIES},
        "selected": {t: {"design": s["actuator"]["design_variables"], "label": s["actuator"]["label"],
                         "cost_incl_brake_usd": {str(v): round(s["cost_incl_brake"][v], 2) for v in volumes},
                         "mass_incl_brake_kg": s["actuator"]["normalized_mass_with_brake_kg"],
                         "binding": {k: c["margin"] for k, c in s["actuator"]["constraints"].items() if c["margin"] < 1.02}}
                     for t, s in selected.items()},
        "volume_envelope": {t: {str(v): e for v, e in env.items()} for t, env in envelope.items()},
        "max_fixed_design_penalty_pct": {t: max(e["fixed_design_penalty_pct"] for e in env.values()) for t, env in envelope.items()},
    }

    if write_outputs:
        flat = [_flat_row(r, volumes) for r in rows]
        keys = []
        for f in flat:
            for k in f:
                if k not in keys:
                    keys.append(k)
        with open(RESULTS_DIR / "design_space_evaluations.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(flat)
        (RESULTS_DIR / "optimized_designs.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        norm_path = RESULTS_DIR / "normalized_actuators.json"
        norm = json.loads(norm_path.read_text(encoding="utf-8"))
        norm["design_basis"] = f"optimized (minimum cost incl. brake at V = {V_REF:,}/yr, all constraints met)"
        norm["actuators"] = {t: selected[t]["actuator"] for t in TOPOLOGIES}
        norm_path.write_text(json.dumps(norm, indent=2), encoding="utf-8")
    return summary


def run_requirement_maps(write_outputs: bool = True) -> list[dict[str, Any]]:
    """Cheapest feasible topology over (peak torque x max speed) and (peak torque x annual volume) grids."""
    req0, rh_spec, lin_spec, qdd_spec, ds = load_inputs()
    specs = {"rotary_harmonic": rh_spec, "linear": lin_spec, "qdd_planetary": qdd_spec}
    cfg = load_configs("US")
    volumes = [int(v) for v in cfg["volumes"]["volumes"]["annual_actuator_volumes"]]
    tp0 = float(req0["joint_requirement"]["peak_torque_nm"]["value"])
    w0 = float(req0["joint_requirement"]["max_angular_velocity_rad_s"]["value"])
    peak_scales = [0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6]
    speed_scales = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
    out = []
    for ps in peak_scales:
        for ss in speed_scales:
            req = scaled_requirement(req0, ps, ss)
            rows = evaluate_design_space(req, specs, ds, cfg, volumes, PRIMARY_TOPOLOGIES)
            for v in volumes:
                best = {}
                for topo in PRIMARY_TOPOLOGIES:
                    b = select_optimum(rows, topo, v)
                    best[topo] = b["cost_incl_brake"][v] if b else None
                feas = {t: c for t, c in best.items() if c is not None}
                ranked = sorted(feas.items(), key=lambda x: x[1])
                out.append({
                    "peak_torque_nm": round(tp0 * ps, 1),
                    "max_speed_rad_s": round(w0 * ss, 2),
                    "annual_volume": v,
                    **{f"cost_{t}": (round(c, 2) if c is not None else "") for t, c in best.items()},
                    "cheapest": ranked[0][0] if ranked else "none",
                    "runner_up": ranked[1][0] if len(ranked) > 1 else "",
                    "gap_to_runner_up_pct": round(100.0 * (ranked[1][1] / ranked[0][1] - 1.0), 2) if len(ranked) > 1 else "",
                })
    if write_outputs:
        with open(RESULTS_DIR / "requirement_map.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)
    return out


if __name__ == "__main__":
    import time
    t0 = time.time()
    s = run_design_optimization()
    print(f"optimization {time.time() - t0:.1f} s")
    for t, sel in s["selected"].items():
        print(t, sel["design"], sel["cost_incl_brake_usd"], sel["mass_incl_brake_kg"], sel["binding"])
    print("feasible:", s["n_feasible"])
    print("fixed-design penalty max %:", s["max_fixed_design_penalty_pct"])
    t1 = time.time()
    m = run_requirement_maps()
    print(f"requirement maps: {len(m)} cells in {time.time() - t1:.1f} s")
