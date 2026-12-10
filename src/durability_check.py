"""Durability and impact check of the COSTED designs under one common duty cycle.

All topologies share the same duty (config/design_space.yaml -> durability): equivalent joint torque =
continuous torque, mean joint speed omega_d, joint angle uniformly distributed over the active ROM, and a
350 N*m landing impact applied at the least favorable joint angle. The rated quantities come from the
catalog bases used in src/normalization.py and are scaled exactly as the costed parts are scaled:

- strain-wave reducer: L = L_r (T_r/T_av)^3 (n_r/n_av) with the SHG-25-2A ratings of the selected ratio,
  scaled by s_HD^3 (S01); momentary-peak limit vs. impact torque;
- ball / roller screw: ISO 3408-5 L10 = (Ca/F_m)^3 10^6/(60 n_m) with the cubic-mean axial load over the ROM
  (S05, S06, S07); static factor C0a / F_impact at the worst lever arm;
- QDD planetary: no catalog life basis for a custom stage, so its repeated-peak and momentary capacity
  (48 N*m x s_g^3 from the AK10-9 rating, S12) are checked against peak and impact torque.

Rows are written for the optimized (costed) designs and for the catalog-anchored reference designs.
"""
from __future__ import annotations

import csv
import json

from src.cost_model import RESULTS_DIR


def _rows_for(set_name: str, actuators: dict) -> list[dict]:
    rows = []
    for topo, a in actuators.items():
        d = a["durability"]
        c = a["constraints"]
        rows.append({
            "design_set": set_name,
            "topology": topo,
            "topology_or_variant": f"{set_name}:{topo}",
            "design": json.dumps(a["design_variables"], sort_keys=True),
            "l10_hours_common_duty": d.get("l10_h") if d.get("l10_h") is not None else "",
            "impact_350nm_safety_factor": d.get("impact_fos"),
            "meets_10kh_l10": (c["l10_life"]["ok"] if "l10_life" in c else ""),
            "meets_impact_requirement": all(v["ok"] for k, v in c.items() if "impact" in k),
            "speed_limits_met": all(v["ok"] for k, v in c.items() if "speed" in k),
            "all_constraints_met": a["feasible"],
            "violations": ";".join(a["violations"]),
            "basis": d.get("basis", ""),
        })
    return rows


def run_durability_check(write_outputs: bool = True) -> list[dict]:
    norm = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    rows = _rows_for("optimized", norm["actuators"])
    if "reference_actuators" in norm:
        rows += _rows_for("reference", norm["reference_actuators"])
    if write_outputs:
        with open(RESULTS_DIR / "durability_l10_check.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    return rows


if __name__ == "__main__":
    for r in run_durability_check():
        print(f"{r['topology_or_variant']:36s} L10={r['l10_hours_common_duty']!s:>9} impact FoS={r['impact_350nm_safety_factor']} feasible={r['all_constraints_met']} {r['violations']}")
