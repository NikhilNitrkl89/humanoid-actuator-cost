"""Make-vs-buy of the joint bearing and design/sourcing cost levers for the optimized designs.

Make-vs-buy: the in-house cost of a crossed-roller joint bearing is built bottom-up (two rings by the
bearing_ring_raceway PBCM route + purchased rolling-element set + assembly/inspection), compared with
the purchase price of src/cost_model.py at the same annual volume, and converted to a supplier
should-price (supplier's PBCM cost at its pooled volume x the OEM markup from public filings). The
latter is a plausibility check on the assumed high-volume purchase-price floor.

Levers: integrated encoder, motor-side multi-turn sensing, pawl lock, in-house joint bearing,
China Tier-1 manufacturing, and all design levers combined; savings and resulting rankings are
reported at V = 1k, 10k, 100k and 1M /yr.
"""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
from typing import Any

import yaml

from src.cost_model import CONFIG_DIR, RESULTS_DIR, evaluate_actuator_bom, evaluate_cots_item, evaluate_custom_route, load_configs, val
from src.structural_scenarios import BASELINE, apply_structure

PRIMARY = ["rotary_harmonic", "linear_ballscrew", "qdd_planetary"]
SHORT = {"rotary_harmonic": "RH", "linear_ballscrew": "BS", "linear_roller_screw": "PRS", "qdd_planetary": "QDD"}
VOLUMES = [1_000, 10_000, 100_000, 1_000_000]


def load_lever_cfg() -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "cost_levers.yaml").read_text(encoding="utf-8"))


def make_bearing_cost(bearing: dict[str, Any], mvb: dict[str, Any], v: float, cfg: dict[str, Any]) -> dict[str, float]:
    """In-house cost of one crossed-roller bearing at annual volume v (cheaper of manual/automated assembly)."""
    route = cfg["processes"]["route_templates"][mvb["ring_route_template"]]
    m = val(bearing["ring_pair_mass_kg"])
    rings = min(
        evaluate_custom_route(route[reg], mvb["ring_material"], m, float(mvb["ring_route_ref_mass_kg"]), int(mvb["ring_subpart_count"]), v, cfg)["total_usd"]
        for reg in ("low_vol", "high_vol")
    )
    rolling = evaluate_cots_item(mvb["rolling_elements_cots_key"], v, cfg)["total_usd"]
    asm = mvb["assembly_and_inspection"]
    rate = val(cfg["rates"]["labor"]["assembler_base_usd_hr"])
    horizon = val(cfg["volumes"]["volumes"]["program_horizon_years"])
    manual = val(asm["manual_min"]) / 60.0 * rate
    auto = val(asm["automated_min"]) / 60.0 * rate + val(asm["automation_tooling_usd"]) / (v * horizon)
    return {"rings_usd": rings, "rolling_elements_usd": rolling, "assembly_usd": min(manual, auto), "total_usd": rings + rolling + min(manual, auto)}


def run_make_vs_buy(cfg: dict[str, Any], lever_cfg: dict[str, Any], m_direct: float) -> list[dict[str, Any]]:
    mvb = lever_cfg["make_vs_buy"]
    v_pool = val(mvb["supplier_pool_volume_yr"])
    rows = []
    for name, b in mvb["bearings"].items():
        for v in [100] + VOLUMES:
            make = make_bearing_cost(b, mvb, float(v), cfg)
            buy = evaluate_cots_item(b["buy_cots_key"], float(v), cfg)
            supplier_cost = make_bearing_cost(b, mvb, max(float(v), v_pool), cfg)["total_usd"]
            rows.append({
                "bearing_class": name,
                "annual_volume": v,
                "make_rings_usd": round(make["rings_usd"], 2),
                "make_rolling_elements_usd": round(make["rolling_elements_usd"], 2),
                "make_assembly_usd": round(make["assembly_usd"], 2),
                "make_total_usd": round(make["total_usd"], 2),
                "buy_price_usd": round(buy["total_usd"], 2),
                "buy_regime": buy["regime"],
                "decision": "make" if make["total_usd"] < buy["total_usd"] else "buy",
                "supplier_should_price_usd": round(supplier_cost * m_direct, 2),
                "buy_over_supplier_should_price": round(buy["total_usd"] / (supplier_cost * m_direct), 2),
            })
    return rows


def _subst_items(items: list[dict[str, Any]], frm: str, to: str) -> list[dict[str, Any]]:
    return [dict(it, cots_key=to) if it["cots_key"] == frm else it for it in items]


def lever_bom(topo: str, actuator: dict[str, Any], lever: str, lever_cfg: dict[str, Any], cfg: dict[str, Any], v: float) -> tuple[dict[str, Any], float | None]:
    """Return (scaled BOM, brake override USD or None) with one lever applied."""
    sb = apply_structure(topo, actuator, BASELINE)
    cd = sb["cost_design"]
    subs = dict(cd.get("part_substitutions") or {})
    parts = cfg["bom_map"]["topologies"][topo]["parts"]
    brake_override = None
    levers = lever.split("+")
    for lv in levers:
        if lv in ("integrated_output_encoder", "motor_encoder_multiturn_only"):
            r = lever_cfg["levers"][lv]["replace"]
            for pid, spec in parts.items():
                if spec.get("kind") == "cots" and any(it["cots_key"] == r["from"] for it in spec["items"]):
                    subs[pid] = _subst_items(subs.get(pid, spec["items"]), r["from"], r["to"])
        elif lv == "pawl_lock_instead_of_brake":
            brake_override = evaluate_cots_item(lever_cfg["levers"][lv]["cots_key"], v, cfg)["total_usd"]
        elif lv == "in_house_joint_bearing":
            mvb = lever_cfg["make_vs_buy"]
            for b in mvb["bearings"].values():
                make = make_bearing_cost(b, mvb, v, cfg)["total_usd"]
                buy = evaluate_cots_item(b["buy_cots_key"], v, cfg)["total_usd"]
                if make >= buy:
                    continue
                ratio = make / buy  # express the made bearing as a scaled purchase line (same BOM/EOL treatment)
                for ref in b["used_by"]:
                    t, pid = ref.split(":")
                    if t != topo:
                        continue
                    if pid == "lin_knee_pivot_bearing":
                        for e in cd.get("extra_cots") or []:
                            if e["part_id"] == pid:
                                e["items"] = [{"cots_key": b["buy_cots_key"], "qty_mult": ratio}]
                    else:
                        subs[pid] = [{"cots_key": b["buy_cots_key"], "qty_mult": ratio}]
        elif lv in ("china_tier1_region", "baseline"):
            pass
        else:
            raise ValueError(lv)
    cd["part_substitutions"] = subs
    return sb, brake_override


LEVERS = [
    "baseline",
    "integrated_output_encoder",
    "motor_encoder_multiturn_only",
    "pawl_lock_instead_of_brake",
    "in_house_joint_bearing",
    "china_tier1_region",
    "integrated_output_encoder+pawl_lock_instead_of_brake+in_house_joint_bearing",
]


def run_cost_levers(write_outputs: bool = True) -> dict[str, Any]:
    norm = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    designs = norm["actuators"]
    lever_cfg = load_lever_cfg()
    cfg_us = load_configs("US")
    cfg_cn = load_configs("CN")
    mv = yaml.safe_load((CONFIG_DIR / "markup_and_validation.yaml").read_text(encoding="utf-8"))
    m_direct = val(mv["markup_model"]["oem_direct_markup_on_pbcm"])

    mvb_rows = run_make_vs_buy(cfg_us, lever_cfg, m_direct)
    rows = []
    for lever in LEVERS:
        for v in VOLUMES:
            cfg = cfg_cn if "china" in lever else cfg_us
            costs = {}
            for t in PRIMARY:
                sb, brake_override = lever_bom(t, designs[t], lever, lever_cfg, cfg, float(v))
                r = evaluate_actuator_bom(t, sb, float(v), cfg)
                costs[t] = r["total_excl_brake_usd"] + (brake_override if brake_override is not None else r["brake_addon_usd"])
            ranked = sorted(costs, key=costs.get)
            rows.append({"lever": lever, "annual_volume": v, **{f"cost_{SHORT[t]}": round(c, 2) for t, c in costs.items()},
                         "ranking": " < ".join(SHORT[t] for t in ranked)})
    base = {r["annual_volume"]: r for r in rows if r["lever"] == "baseline"}
    for r in rows:
        b = base[r["annual_volume"]]
        for t in PRIMARY:
            k = f"cost_{SHORT[t]}"
            r[f"saving_{SHORT[t]}_pct"] = round(100.0 * (1.0 - r[k] / b[k]), 2)
    summary = {"make_vs_buy": mvb_rows, "levers": rows, "lever_descriptions": {k: v.get("description", "") for k, v in lever_cfg["levers"].items()}}
    if write_outputs:
        for name, data in (("make_vs_buy.csv", mvb_rows), ("cost_levers.csv", rows)):
            with open(RESULTS_DIR / name, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
                w.writeheader()
                w.writerows(data)
        (RESULTS_DIR / "cost_levers_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = run_cost_levers()
    for r in s["make_vs_buy"]:
        print(r)
    for r in s["levers"]:
        print(f"{r['lever'][:60]:60s} V={r['annual_volume']:>7} RH {r['cost_RH']:7.1f} ({r['saving_RH_pct']:5.1f}%) BS {r['cost_BS']:7.1f} ({r['saving_BS_pct']:5.1f}%) QDD {r['cost_QDD']:7.1f} ({r['saving_QDD_pct']:5.1f}%)  {r['ranking']}")
