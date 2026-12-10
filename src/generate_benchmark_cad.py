"""Generate generic, non-proprietary B-Rep STEP (and STL) benchmark CAD parts for
third-party instant quoting on Xometry / Protolabs (Phase 5 shop-floor PBCM validation).

Parts match the Phase 3 normalized Rotary Harmonic knee actuator masses & envelopes:
1. generic_actuator_housing_7075.step: Ø110-118 mm x 75 mm stepped cylindrical housing (~0.46 kg in 7075-T6).
2. generic_actuator_endcap_pa66.step:  Ø105 mm x 16 mm uniform-wall rear PCB cover (~35 g in PA66-GF30, moldable).
"""
from __future__ import annotations

import math
from pathlib import Path
import gmsh

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "cad_benchmarks"


def build_housing_step(out_step: Path) -> float:
    """Create a generic stepped 7075-T6 actuator housing (~164 cm^3 -> ~0.46 kg)."""
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("generic_actuator_housing_7075")
    occ = gmsh.model.occ

    # Main cylinder Ø106 x 72 mm + front mounting flange Ø116 x 6 mm (tuned to ~164 cm^3 -> ~0.46 kg 7075-T6)
    body = occ.addCylinder(0, 0, 0, 0, 0, 72.0, 53.0)
    flange = occ.addCylinder(0, 0, 0, 0, 0, 6.0, 58.0)
    fused, _ = occ.fuse([(3, body)], [(3, flange)])
    solid = fused[0]

    # Cut stepped internal bores:
    # 1) Through-bore Ø78 mm
    # 2) Front CRB/reducer seat Ø96 mm x 24 mm deep (z = 0..24)
    # 3) Rear stator shrink-fit bore Ø92 mm x 42 mm deep (z = 30..72)
    cuts = [
        (3, occ.addCylinder(0, 0, -1.0, 0, 0, 74.0, 39.0)),
        (3, occ.addCylinder(0, 0, -1.0, 0, 0, 25.0, 48.0)),
        (3, occ.addCylinder(0, 0, 30.0, 0, 0, 43.0, 46.0)),
    ]

    # 12x Ø4.5 mm mounting holes on Ø110 mm flange bolt circle
    for i in range(12):
        ang = 2.0 * math.pi * i / 12.0
        x = 55.0 * math.cos(ang)
        y = 55.0 * math.sin(ang)
        cuts.append((3, occ.addCylinder(x, y, -1.0, 0, 0, 8.0, 2.25)))

    # 8x Ø4.2 mm end-cap bolt holes on Ø99 mm circle at rear face (z = 62..73)
    for i in range(8):
        ang = 2.0 * math.pi * i / 8.0
        x = 49.5 * math.cos(ang)
        y = 49.5 * math.sin(ang)
        cuts.append((3, occ.addCylinder(x, y, 62.0, 0, 0, 11.0, 2.1)))

    res, _ = occ.cut([solid], cuts)
    occ.synchronize()

    vol_mm3 = occ.getMass(res[0][0], res[0][1])
    gmsh.write(str(out_step))
    gmsh.finalize()
    return vol_mm3 / 1000.0  # cm^3


def build_endcap_step(out_step: Path) -> float:
    """Create a generic uniform-wall, draft-friendly rear PCB/encoder endcap (~26 cm^3 -> ~35 g PA66-GF30)."""
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("generic_actuator_endcap_pa66")
    occ = gmsh.model.occ

    # Outer cup Ø105 mm x 15 mm tall (uniform 2.1 mm wall & 2.1 mm lid -> ~25.5 cm^3 -> ~35 g PA66-GF30)
    outer = occ.addCylinder(0, 0, 0, 0, 0, 15.0, 52.5)
    # Inner pocket Ø100.8 mm x 12.9 mm deep (leaves 2.1 mm wall and 2.1 mm lid)
    inner = occ.addCylinder(0, 0, 2.1, 0, 0, 14.0, 50.4)
    # Central cable/shaft clearance bore Ø28 mm through lid
    center_hole = occ.addCylinder(0, 0, -1.0, 0, 0, 17.0, 14.0)

    # 6x small perimeter mounting tabs (Ø10 mm, 3.0 mm thick at z=13..16) + Ø4.2 mm bolt holes
    tabs = []
    tab_holes = []
    for i in range(6):
        ang = 2.0 * math.pi * i / 6.0
        x = 49.0 * math.cos(ang)
        y = 49.0 * math.sin(ang)
        tabs.append((3, occ.addCylinder(x, y, 0.0, 0, 0, 3.0, 5.5)))
        tab_holes.append((3, occ.addCylinder(x, y, -1.0, 0, 0, 18.0, 2.1)))

    fused, _ = occ.fuse([(3, outer)], tabs)
    res, _ = occ.cut(fused, [(3, inner), (3, center_hole)] + tab_holes)
    occ.synchronize()

    vol_mm3 = occ.getMass(res[0][0], res[0][1])
    gmsh.write(str(out_step))
    gmsh.finalize()
    return vol_mm3 / 1000.0  # cm^3


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    h_path = OUT_DIR / "generic_actuator_housing_7075.step"
    e_path = OUT_DIR / "generic_actuator_endcap_pa66.step"

    h_cm3 = build_housing_step(h_path)
    e_cm3 = build_endcap_step(e_path)

    print(f"Housing STEP: {h_path.name} | Volume = {h_cm3:.2f} cm^3 | Mass (7075-T6 @ 2.81 g/cm^3) = {h_cm3*2.81/1000:.3f} kg")
    print(f"Endcap  STEP: {e_path.name} | Volume = {e_cm3:.2f} cm^3 | Mass (PA66-GF30 @ 1.36 g/cm^3) = {e_cm3*1.36:.1f} g | Mass (SLS PA12 @ 1.01 g/cm^3) = {e_cm3*1.01:.1f} g")
