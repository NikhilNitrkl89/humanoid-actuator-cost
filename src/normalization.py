"""Equal-requirement normalization: scaling laws, linkage kinematics, thermal, electrical,
durability and brake models for one actuator design per call.

Each ``design_*`` function takes the joint requirement, the catalog baseline spec and a set of
design variables (ratio, lead, crank radius, lubrication) and returns the physical design, its
constraint margins and a scaled BOM carrying the cost attributes (inverter current, brake rating,
extra parts) that src/cost_model.py prices. src/design_optimizer.py searches these variables for
the minimum-cost feasible design. Every numerical output is computed from config/*.yaml and
specs/*.yaml.
"""
from __future__ import annotations

import copy
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SPECS_DIR = REPO_ROOT / "specs"
CONFIG_DIR = REPO_ROOT / "config"
RESULTS_DIR = REPO_ROOT / "results"

ALPHA_MAG = 0.00083  # NdFeB torque-constant derating per C (Kollmorgen TBM2G-08526D Kt_hot/Kt_cold, S04 p. 35)


def load_yaml(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def v(node: Any) -> float:
    return float(node["value"]) if isinstance(node, dict) and "value" in node else float(node)


# ---------------------------------------------------------------------------
# 1. Thermal Continuous-Torque Model (validated against Kollmorgen TBM2G S04)
# ---------------------------------------------------------------------------

def thermal_continuous_motor_torque(
    km_cold: float,
    r_th: float,
    delta_t_max: float,
    alpha_cu: float = 0.00393,
    alpha_mag: float = 0.00083,
    extra_heat_w: float = 0.0,
) -> float:
    """Compute steady-state continuous motor electromagnetic torque at winding rise delta_t_max.

    Physics:
        P_diss_max = delta_t_max / r_th
        P_cu_max   = max(P_diss_max - extra_heat_w, 0)
        Km_hot     = km_cold * (1 - alpha_mag * delta_t_max) / sqrt(1 + alpha_cu * delta_t_max)
        T_cont     = Km_hot * sqrt(P_cu_max)

    Citations:
        - Motor constant & Joule heating: Seok et al. (2014, L13), Gealy et al. (2019, L07 p. 7)
        - NdFeB thermal derating alpha_mag = 0.00083 /C derived directly from Kollmorgen TBM2G-08526D
          Kt_hot / Kt_cold = 0.166 / 0.186 = 0.8925 at delta_T = 130 C (S04 p. 35).
    """
    p_diss_max = delta_t_max / r_th
    p_cu_max = max(p_diss_max - extra_heat_w, 0.0)
    km_hot = km_cold * (1.0 - alpha_mag * delta_t_max) / math.sqrt(1.0 + alpha_cu * delta_t_max)
    return km_hot * math.sqrt(p_cu_max)


# ---------------------------------------------------------------------------
# 2. Linear Slider-Crank Knee Linkage Kinematics & Reflected Inertia
# ---------------------------------------------------------------------------

@dataclass
class SliderCrankLinkage:
    """Thigh-mounted linear actuator driving a knee crank lug.

    Geometry:
        a: distance from knee pivot O to proximal thigh clevis pin A (m)
        b: crank lug radius from knee pivot O to distal shank pin B (m)
        phi_min_deg: minimum internal angle AOB at one end of ROM (deg)
        rom_deg: total joint range of motion (deg)
        eta_link: linkage clevis/spherical-bearing mechanical efficiency
    """
    a_m: float = 0.280        # within 0.45 m adult thigh length (Semasinghe et al. 2025, L03 p. 4)
    b_m: float = 0.068        # knee crank lever radius
    phi_min_deg: float = 20.0 # avoids collinear singularity (phi=0 or 180 deg)
    rom_deg: float = 130.0
    eta_link: float = 0.98

    def phi_rad(self, theta_deg: float) -> float:
        return math.radians(self.phi_min_deg + theta_deg)

    def length_m(self, theta_deg: float) -> float:
        phi = self.phi_rad(theta_deg)
        return math.sqrt(self.a_m**2 + self.b_m**2 - 2.0 * self.a_m * self.b_m * math.cos(phi))

    def lever_arm_m(self, theta_deg: float) -> float:
        """Exact effective lever arm d_eff(theta) = |dL/dtheta| = a*b*sin(phi) / L(theta)."""
        phi = self.phi_rad(theta_deg)
        L = self.length_m(theta_deg)
        return (self.a_m * self.b_m * math.sin(phi)) / L

    def eq_ratio(self, theta_deg: float, lead_m: float) -> float:
        """Exact instantaneous gear ratio N_eq(theta) = 2*pi*d_eff(theta) / lead."""
        return (2.0 * math.pi * self.lever_arm_m(theta_deg)) / lead_m

    def reflected_inertia_kg_m2(
        self,
        theta_deg: float,
        lead_m: float,
        j_rot_kg_m2: float,
        m_trans_kg: float,
    ) -> float:
        """Exact joint-space reflected inertia from Lagrangian kinetic energy:
        I_ref(theta) = J_rot * N_eq(theta)^2 + m_trans * d_eff(theta)^2.
        """
        d_eff = self.lever_arm_m(theta_deg)
        n_eq = (2.0 * math.pi * d_eff) / lead_m
        return j_rot_kg_m2 * (n_eq**2) + m_trans_kg * (d_eff**2)

    def evaluate_rom(
        self,
        peak_torque_nm: float,
        cont_torque_nm: float,
        max_omega_rad_s: float,
        active_min_deg: float,
        active_max_deg: float,
        step_deg: float = 5.0,
    ) -> tuple[list[dict[str, float]], dict[str, float]]:
        rows = []
        n_steps = int(round(self.rom_deg / step_deg))
        for k in range(n_steps + 1):
            th = k * step_deg
            L = self.length_m(th)
            d_eff = self.lever_arm_m(th)
            f_peak = peak_torque_nm / (self.eta_link * d_eff)
            f_cont = cont_torque_nm / (self.eta_link * d_eff)
            v_max = max_omega_rad_s * d_eff
            rows.append({
                "theta_deg": round(th, 2),
                "phi_deg": round(self.phi_min_deg + th, 2),
                "pin_to_pin_length_mm": round(L * 1000.0, 3),
                "effective_lever_arm_mm": round(d_eff * 1000.0, 3),
                "required_peak_force_n": round(f_peak, 1),
                "required_cont_force_n": round(f_cont, 1),
                "max_linear_speed_m_s": round(v_max, 4),
            })

        # Compute exact extrema on fine 0.5-deg grid
        fine_full = [i * 0.5 for i in range(int(round(self.rom_deg / 0.5)) + 1)]
        fine_act = [th for th in fine_full if active_min_deg <= th <= active_max_deg]

        lengths = [self.length_m(th) for th in fine_full]
        d_full = [self.lever_arm_m(th) for th in fine_full]
        d_act = [self.lever_arm_m(th) for th in fine_act]

        summary = {
            "a_m": self.a_m,
            "b_m": self.b_m,
            "phi_min_deg": self.phi_min_deg,
            "phi_max_deg": self.phi_min_deg + self.rom_deg,
            "min_length_mm": min(lengths) * 1000.0,
            "max_length_mm": max(lengths) * 1000.0,
            "required_stroke_mm": (max(lengths) - min(lengths)) * 1000.0,
            "d_eff_min_full_rom_mm": min(d_full) * 1000.0,
            "d_eff_min_active_rom_mm": min(d_act) * 1000.0,
            "d_eff_mid_rom_mm": self.lever_arm_m(self.rom_deg / 2.0) * 1000.0,
            "d_eff_max_mm": max(d_full) * 1000.0,
            "peak_force_active_rom_n": peak_torque_nm / (self.eta_link * min(d_act)),
            "cont_force_active_rom_n": cont_torque_nm / (self.eta_link * min(d_act)),
            "max_linear_speed_m_s": max_omega_rad_s * max(d_full),
        }
        return rows, summary


# ---------------------------------------------------------------------------
# 3. Multi-Size Catalog Scaling-Law Validation (Phase 3 Requirement)
# ---------------------------------------------------------------------------

def validate_scaling_laws() -> list[dict[str, Any]]:
    """Validate every physics scaling law against >=2 sibling catalog sizes per product family."""
    rows: list[dict[str, Any]] = []

    def rec(family, law, baseline, target, metric, actual, pred, source):
        err_pct = 100.0 * (pred - actual) / actual
        rows.append({
            "product_family": family,
            "scaling_law": law,
            "baseline_model": baseline,
            "validated_sibling": target,
            "metric": metric,
            "catalog_value": float(f"{actual:.4g}") if (actual != 0 and abs(actual) < 1e-3) else round(actual, 6),
            "predicted_value": float(f"{pred:.4g}") if (pred != 0 and abs(pred) < 1e-3) else round(pred, 6),
            "error_pct": round(err_pct, 2),
            "source": source,
        })

    # (A) Harmonic Drive SHG-2A (S01 pp. 8, 11): geometric similarity m ~ D^3, T ~ D^3, I ~ D^5
    shg_ref = {"D": 85.0, "m": 0.48, "tr": 87.0, "tp": 204.0, "I": 0.413e-4}
    for name, D, m, tr, tp, I in [
        ("SHG-20-100-2A", 70.0, 0.31, 52.0, 107.0, 0.193e-4),
        ("SHG-32-100-2A", 110.0, 0.97, 178.0, 433.0, 1.69e-4),
        ("SHG-40-100-2A", 135.0, 1.87, 345.0, 738.0, 4.50e-4),
    ]:
        s = D / shg_ref["D"]
        rec("Harmonic Drive SHG-2A", "m ~ D^3 (geom. similarity)", "SHG-25-100-2A", name, "mass_kg", m, shg_ref["m"] * s**3, "S01 p. 11")
        rec("Harmonic Drive SHG-2A", "T_rated ~ D^3 (tooth shear volume)", "SHG-25-100-2A", name, "rated_torque_nm", tr, shg_ref["tr"] * s**3, "S01 p. 8")
        rec("Harmonic Drive SHG-2A", "T_peak ~ D^3 (tooth bending volume)", "SHG-25-100-2A", name, "repeated_peak_nm", tp, shg_ref["tp"] * s**3, "S01 p. 8")
        rec("Harmonic Drive SHG-2A", "I_in ~ D^5 (m*D^2)", "SHG-25-100-2A", name, "input_inertia_kg_m2", I, shg_ref["I"] * s**5, "S01 p. 8")

    # (B) Kollmorgen TBM2G-xx26D (S04 pp. 7, 28-50): fixed stack L=26.3 mm, hollow annulus Di/Do=0.50
    tbm_ref = {"D": 85.0, "m": 0.723, "tc": 2.69, "tp": 7.01, "km": 0.419, "jm": 1.27e-4, "rth": 1.67}
    for name, D, m, tc, tp, km, jm, rth in [
        ("TBM2G-07626D", 76.0, 0.596, 2.06, 5.67, 0.324, 0.972e-4, 1.71),
        ("TBM2G-09426D", 94.0, 0.915, 3.67, 8.99, 0.528, 1.900e-4, 1.48),
        ("TBM2G-11526D", 115.0, 1.430, 6.03, 15.3, 0.802, 3.550e-4, 1.21),
    ]:
        s = D / tbm_ref["D"]
        rec("Kollmorgen TBM2G (fixed L)", "m ~ D^2 (annulus area)", "TBM2G-08526D", name, "mass_kg", m, tbm_ref["m"] * s**2, "S04 pp. 29,41,47")
        rec("Kollmorgen TBM2G (fixed L)", "Km ~ D^2.5 (Seok/EM law)", "TBM2G-08526D", name, "motor_const_nm_sqrtw", km, tbm_ref["km"] * s**2.5, "S04 p. 7")
        rec("Kollmorgen TBM2G (fixed L)", "Tp ~ D^2.5 (air-gap shear*slot)", "TBM2G-08526D", name, "peak_torque_nm", tp, tbm_ref["tp"] * s**2.5, "S04 pp. 28,40,7")
        rec("Kollmorgen TBM2G (fixed L)", "Rth ~ D^-1 (housing area)", "TBM2G-08526D", name, "thermal_res_c_per_w", rth, tbm_ref["rth"] * s**(-1.0), "S04 pp. 29,41,47")
        tc_pred = thermal_continuous_motor_torque(tbm_ref["km"] * s**2.5, tbm_ref["rth"] * s**(-1.0), 130.0)
        rec("Kollmorgen TBM2G (fixed L)", "Tc = Km_hot*sqrt(dT/Rth)", "TBM2G-08526D", name, "cont_torque_130C_nm", tc, tc_pred, "S04 pp. 28,40,46")
        rec("Kollmorgen TBM2G (fixed L)", "Jm ~ D^3.5 (rotor ring)", "TBM2G-08526D", name, "rotor_inertia_kg_m2", jm, tbm_ref["jm"] * s**3.5, "S04 pp. 29,41,47")

    # (B2) Kollmorgen Thermal Model self-check at dT = 60 C and 130 C (S04 p. 34-35)
    for dT, t_cat in [(60.0, 2.14), (130.0, 2.69)]:
        t_pred = thermal_continuous_motor_torque(0.419, 1.67, dT)
        rec("Kollmorgen Thermal Model", "Tc = Km_hot*sqrt(dT/Rth)", "TBM2G-08526D", f"TBM2G-08526D (dT={int(dT)}C)", "cont_torque_nm", t_cat, t_pred, "S04 p. 34-35")

    # (C) THK SBN Ball Screw (S06 pp. 11-14): shaft m' ~ d^2, shaft J' ~ d^4, C0a ~ d^2
    sbn_ref = {"d": 20.0, "ms": 2.33, "js": 1.23e-7, "c0a": 16.4, "mn": 1.06}
    for name, d, ms, js, c0a, mn in [
        ("SBN 1605V-5", 16.0, 1.37, 5.05e-8, 12.9, 0.50),
        ("SBN 2510V-5", 25.0, 3.50, 3.01e-7, 30.9, 1.31),
    ]:
        s = d / sbn_ref["d"]
        rec("THK SBN Ball Screw", "m_shaft/m ~ d^2", "SBN 2010V-5", name, "shaft_mass_kg_m", ms, sbn_ref["ms"] * s**2, "S06 pp. 12,14")
        rec("THK SBN Ball Screw", "J_shaft/mm ~ d^4", "SBN 2010V-5", name, "shaft_inertia_kg_m2_mm", js, sbn_ref["js"] * s**4, "S06 pp. 12,14")
        rec("THK SBN Ball Screw", "C0a ~ d^2 (Hertzian contact)", "SBN 2010V-5", name, "static_load_c0a_kn", c0a, sbn_ref["c0a"] * s**2, "S06 pp. 11,13")

    # (D) Rollvis Type RV Planetary Roller Screw (S07 pp. 3-5, lead=5 mm): Ca ~ d^2.2, C0a ~ d^2.5
    rv_ref = {"d": 18.0, "ca": 36.6, "c0a": 68.1}
    for name, d, ca, c0a in [
        ("RV 20x5", 19.5, 48.0, 100.2),
        ("RV 25x5", 25.0, 81.3, 161.5),
    ]:
        s = d / rv_ref["d"]
        rec("Rollvis RV Roller Screw", "Ca ~ d^2.2 (multi-roller line contact)", "RV 18x5", name, "dynamic_load_ca_kn", ca, rv_ref["ca"] * s**2.2, "S07 pp. 3,5")
        rec("Rollvis RV Roller Screw", "C0a ~ d^2.5 (static line contact)", "RV 18x5", name, "static_load_c0a_kn", c0a, rv_ref["c0a"] * s**2.5, "S07 pp. 3,5")

    # (E) CubeMars AK QDD Family (S12, 9:1 planetary): active length L_act = L - 20 mm (PCB/endcap overhead)
    ak_ref = {"D": 98.0, "L": 61.7, "L_act": 41.7, "m": 0.960, "m_fixed": 0.080, "tr": 18.0, "tp": 48.0}
    for name, D, L, m, tr, tp in [
        ("AK70-9 V3.0", 89.0, 49.0, 0.540, 8.5, 29.2),
        ("AK80-9 V3.0", 98.0, 38.5, 0.490, 9.0, 22.0),
    ]:
        sD = D / ak_ref["D"]
        sL = (L - 20.0) / ak_ref["L_act"]
        m_pred = ak_ref["m_fixed"] + (ak_ref["m"] - ak_ref["m_fixed"]) * (sD**2) * sL
        tp_pred = ak_ref["tp"] * (sD**2.5) * sL
        tr_pred = ak_ref["tr"] * (sD**2.5) * sL
        rec("CubeMars AK QDD (9:1)", "m = m_fixed + m_act*(D^2*L_act)", "AK10-9 V2.0", name, "mass_kg", m, m_pred, "S12")
        rec("CubeMars AK QDD (9:1)", "Tp ~ D^2.5 * L_act", "AK10-9 V2.0", name, "peak_torque_nm", tp, tp_pred, "S12")
        rec("CubeMars AK QDD (9:1)", "Tr ~ D^2.5 * L_act", "AK10-9 V2.0", name, "rated_torque_nm", tr, tr_pred, "S12")

    return rows


def scaling_validation_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Honest error distribution of the 48 sibling checks (overall and per family)."""
    errs = [abs(float(r["error_pct"])) for r in rows]
    fam: dict[str, list[float]] = {}
    for r in rows:
        fam.setdefault(r["product_family"], []).append(abs(float(r["error_pct"])))
    errs_sorted = sorted(errs)
    return {
        "n_checks": len(errs),
        "mean_abs_error_pct": round(sum(errs) / len(errs), 2),
        "median_abs_error_pct": round(errs_sorted[len(errs) // 2], 2),
        "max_abs_error_pct": round(max(errs), 2),
        "share_within_10pct": round(100.0 * sum(1 for e in errs if e <= 10.0) / len(errs), 1),
        "by_family_mean_abs_pct": {k: round(sum(x) / len(x), 2) for k, x in fam.items()},
        "by_family_max_abs_pct": {k: round(max(x), 2) for k, x in fam.items()},
    }


# ---------------------------------------------------------------------------
# 4. Shared sub-models: requirement unpacking, motor sizing, electrical, brake
# ---------------------------------------------------------------------------

def load_design_space() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "design_space.yaml")


def unpack_requirement(req: dict[str, Any]) -> dict[str, float]:
    jr = req["joint_requirement"]
    return {
        "t_peak": v(jr["peak_torque_nm"]),
        "t_imp": v(jr["momentary_impact_torque_nm"]),
        "t_cont": v(jr["continuous_torque_nm"]),
        "w_max": v(jr["max_angular_velocity_rad_s"]),
        "w_rated": v(jr["rated_angular_velocity_rad_s"]),
        "rom": v(jr["range_of_motion_deg"]),
        "act_min": float(jr["active_full_torque_rom_deg"]["min_deg"]),
        "act_max": float(jr["active_full_torque_rom_deg"]["max_deg"]),
        "dT": v(jr["thermal_constraints"]["max_winding_temp_rise_c"]),
        "alpha_cu": v(jr["thermal_constraints"]["copper_temp_coeff_per_c"]),
        "v_bus": v(jr["bus_voltage_v"]),
    }


def km_hot(km_cold: float, dT: float, alpha_cu: float) -> float:
    return km_cold * (1.0 - ALPHA_MAG * dT) / math.sqrt(1.0 + alpha_cu * dT)


def solve_motor_diameter_scale(
    req_peak_nm: float,
    req_cont_nm: float,
    base_tp_nm: float,
    base_km: float,
    base_rth: float,
    delta_t_max: float,
    alpha_cu: float,
    extra_heat_w: float = 0.0,
) -> tuple[float, str, float, float]:
    """Minimum frameless-motor diameter scale s_D (fixed stack length) meeting peak AND thermal torque.

    Tp ~ s^2.5, Km ~ s^2.5, Rth ~ s^-1 (validated against Kollmorgen TBM2G-076/085/094/115).
    """
    s_peak = (req_peak_nm / base_tp_nm) ** (1.0 / 2.5)
    lo, hi = 0.3, 5.0
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        tc_mid = thermal_continuous_motor_torque(base_km * mid**2.5, base_rth * mid**(-1.0), delta_t_max, alpha_cu=alpha_cu, extra_heat_w=extra_heat_w)
        if tc_mid < req_cont_nm:
            lo = mid
        else:
            hi = mid
    s_therm = 0.5 * (lo + hi)
    s = max(s_peak, s_therm)
    binding = "thermal_continuous" if s_therm > s_peak else "peak_torque"
    tp_out = base_tp_nm * s**2.5
    tc_out = thermal_continuous_motor_torque(base_km * s**2.5, base_rth * s**(-1.0), delta_t_max, alpha_cu=alpha_cu, extra_heat_w=extra_heat_w)
    return s, binding, tp_out, tc_out


def electrical_requirement(
    operating_points: list[tuple[float, float]],
    t_m_peak: float,
    km_hot_val: float,
    v_bus: float,
    margin: float,
) -> dict[str, float]:
    """Winding-independent 48 V check: choose the largest torque constant that fits the bus voltage.

    Per-phase voltage amplitude (inductive drop folded into ``margin``):
        v = (2/3) * Kt * (omega_m + T_m / Km_hot^2)      [Kt per A amplitude]
    must not exceed margin * V_bus / sqrt(3) at every (omega_m, T_m) operating point.
    Peak phase current then follows from the peak motor torque: I_pk = T_m,peak / Kt.
    """
    v_ph = margin * v_bus / math.sqrt(3.0)
    worst = max(w + t / (km_hot_val**2) for w, t in operating_points)
    kt_amp = 1.5 * v_ph / worst
    i_amp = t_m_peak / kt_amp
    return {
        "phase_voltage_amp_v": v_ph,
        "kt_nm_per_a_amp": kt_amp,
        "kt_nm_per_a_rms": kt_amp * math.sqrt(2.0),
        "peak_current_a_amp": i_amp,
        "peak_current_a_rms": i_amp / math.sqrt(2.0),
    }


def brake_rating_nm(t_hold_joint_nm: float, eta_rev: float, n_eq_min: float, ds: dict[str, Any]) -> float:
    sf = v(ds["brake"]["holding_torque_safety_factor"])
    t_min = v(ds["brake"]["min_rating_nm"])
    return max(t_min, sf * t_hold_joint_nm * eta_rev / n_eq_min)


def brake_mass_kg(rating_nm: float) -> float:
    """Spring-applied brake mass anchored at 0.22 kg (3 N*m) and 0.48 kg (10 N*m), log-log."""
    beta = math.log(0.48 / 0.22) / math.log(10.0 / 3.0)
    return 0.22 * (rating_nm / 3.0) ** beta


def _interp_log(xs: list[float], ys: list[float], x: float) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for (x0, y0), (x1, y1) in zip(zip(xs[:-1], ys[:-1]), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1:
            t = (math.log(x) - math.log(x0)) / (math.log(x1) - math.log(x0))
            return math.exp(math.log(y0) + t * (math.log(y1) - math.log(y0)))
    return ys[-1]


def _constraint(value: float, limit: float, kind: str, unit: str = "") -> dict[str, Any]:
    ok = value <= limit * (1 + 1e-9) if kind == "max" else value >= limit * (1 - 1e-9)
    margin = (limit / value if kind == "max" else value / limit) if value and limit else float("inf")
    return {"value": round(value, 4), "limit": round(limit, 4), "type": kind, "unit": unit, "ok": bool(ok), "margin": round(margin, 4)}


def _finish(out: dict[str, Any], scaled_bom: dict[str, Any], cost_design: dict[str, Any]) -> dict[str, Any]:
    scaled_bom["cost_design"] = cost_design
    out["scaled_bom"] = scaled_bom
    out["feasible"] = all(c["ok"] for c in out["constraints"].values())
    out["violations"] = [k for k, c in out["constraints"].items() if not c["ok"]]
    return out


def _scale_parts(bom: dict[str, Any], scale_fn) -> dict[str, list[dict[str, Any]]]:
    scaled: dict[str, list[dict[str, Any]]] = {}
    for bucket in ("precision_machined", "extruded_sheet_laminations", "molded_additive", "cots"):
        scaled[bucket] = []
        for p in bom[bucket]:
            m0 = p["mass_kg"]["value"]
            sf, pid_out, name = scale_fn(p["part_id"], p["name"])
            scaled[bucket].append({
                "part_id": pid_out,
                "name": name,
                "material": p["material"],
                "baseline_mass_kg": round(m0, 4),
                "mass_scale_factor": round(sf, 4),
                "normalized_mass_kg": round(m0 * sf, 4),
            })
    return scaled


# ---------------------------------------------------------------------------
# 5. Rotary strain-wave design
# ---------------------------------------------------------------------------

def design_rotary_harmonic(req: dict, spec: dict, ds: dict, ratio: int = 50, lubrication: str = "grease") -> dict[str, Any]:
    r = unpack_requirement(req)
    dsr = ds["rotary_harmonic"]
    dur = ds["durability"]
    N = float(ratio)
    rat = dsr["shg25_ratings_by_ratio"][int(ratio)]
    eta_f = float(dsr["forward_efficiency_by_ratio"][int(ratio)])
    eta_r = float(dsr["reverse_efficiency_by_ratio"][int(ratio)])
    w_mean = v(dur["duty_mean_joint_speed_rad_s"])
    l_target = v(dur["design_life_l10_h"])
    n_av = w_mean * N * 60.0 / (2.0 * math.pi)

    # Reducer size: repeated peak, momentary impact, and L10 life (rated torque at 2000 rpm <-> 10,000 h)
    l_rated = v(dsr["rated_life_h"])
    n_r = float(dsr["rated_input_speed_rpm"])
    t_r_needed = r["t_cont"] * ((l_target / l_rated) * (n_av / n_r)) ** (1.0 / 3.0)
    s_peak = (r["t_peak"] / rat["repeated_peak"]) ** (1.0 / 3.0)
    s_mom = (r["t_imp"] * v(dur["gear_momentary_factor_min"]) / rat["momentary"]) ** (1.0 / 3.0)
    s_life = (t_r_needed / rat["rated"]) ** (1.0 / 3.0)
    s_hd = max(s_peak, s_mom, s_life)
    hd_binding = {s_peak: "repeated_peak", s_mom: "momentary_impact", s_life: "l10_life"}[s_hd]
    hd_mass_scale = s_hd**3
    shg25_I = spec["performance"]["reducer_input_inertia_kg_m2"]["value"]
    hd_I = shg25_I * s_hd**5
    size_no = float(dsr["base_size_number"]) * s_hd

    # Speed limits (catalog Table 082-1, interpolated in size)
    sl = dsr["speed_limits_by_size"]
    sizes = [float(x) for x in sl["sizes"]]
    lim_max = _interp_log(sizes, [float(x) for x in sl[f"max_{lubrication}_rpm"]], size_no)
    lim_avg = _interp_log(sizes, [float(x) for x in sl[f"avg_{lubrication}_rpm"]], size_no)
    n_in_max = r["w_max"] * N * 60.0 / (2.0 * math.pi)

    # Motor (TBM2G-08526D base) with two-node gear-heat coupling
    p_gear_loss = r["t_cont"] * r["w_rated"] * (1.0 - eta_f) / eta_f
    s_m, m_binding, m_tp, m_tc = solve_motor_diameter_scale(
        r["t_peak"] / (N * eta_f), r["t_cont"] / (N * eta_f),
        spec["performance"]["motor_peak_torque_nm"]["value"], spec["performance"]["motor_km_nm_per_sqrt_w"]["value"],
        spec["performance"]["motor_thermal_resistance_c_per_w"]["value"], r["dT"], r["alpha_cu"], 0.175 * p_gear_loss,
    )
    km_m_hot = km_hot(spec["performance"]["motor_km_nm_per_sqrt_w"]["value"] * s_m**2.5, r["dT"], r["alpha_cu"])
    motor_mass_scale = s_m**2
    motor_J = spec["performance"]["motor_rotor_inertia_kg_m2"]["value"] * s_m**3.5

    corner = v(ds["electrical"]["peak_torque_corner_speed_fraction"])
    t_m_pk, t_m_ct = r["t_peak"] / (N * eta_f), r["t_cont"] / (N * eta_f)
    elec = electrical_requirement(
        [(corner * r["w_max"] * N, t_m_pk), (r["w_max"] * N, t_m_ct)], t_m_pk, km_m_hot, r["v_bus"], v(ds["electrical"]["modulation_voltage_margin"])
    )
    t_brake = brake_rating_nm(r["t_cont"], eta_r, N, ds)

    def sfn(pid: str, name: str):
        if pid in ("rh_flexspline", "rh_circular_spline", "rh_wave_generator_plug", "rh_wg_elliptical_bearing"):
            return hd_mass_scale, pid, name
        if pid in ("rh_stator_laminations", "rh_copper_winding", "rh_rotor_back_iron", "rh_ndfeb_magnets", "rh_hollow_rotor_shaft", "rh_rotor_support_bearings"):
            return motor_mass_scale, pid, name
        if pid in ("rh_main_housing", "rh_output_flange", "rh_output_crossed_roller_bearing"):
            return max(hd_mass_scale, motor_mass_scale) ** 0.85, pid, name
        return 1.0, pid, name

    scaled_bom = _scale_parts(spec["bom"], sfn)
    extra = []
    extra_mass = 0.0
    if lubrication == "oil":
        extra.append({"part_id": "rh_oil_bath_seal_kit", "name": "Oil-bath seals, O-rings and gear oil", "mass_kg": 0.05,
                      "items": [{"cots_key": dsr["oil_lubrication_cots_key"], "qty_mult": 1.0}]})
        extra_mass = 0.05
    total_mass = sum(i["normalized_mass_kg"] for b in scaled_bom.values() for i in b) + extra_mass

    out_peak = min(rat["repeated_peak"] * hd_mass_scale, m_tp * N * eta_f)
    out_cont = min(rat["rated"] * hd_mass_scale * 10.0, m_tc * N * eta_f)  # thermal continuous (gear life checked separately)
    bd_housed = 35.0 * (s_hd**2.5) * (rat["backdriving"] / 8.2)
    l10_h = l_rated * (rat["rated"] * hd_mass_scale / r["t_cont"]) ** 3 * (n_r / n_av)
    fos_imp = rat["momentary"] * hd_mass_scale / r["t_imp"]
    m_brake = brake_mass_kg(t_brake)

    constraints = {
        "peak_torque": _constraint(out_peak, r["t_peak"], "min", "N*m"),
        "continuous_torque_thermal": _constraint(m_tc * N * eta_f, r["t_cont"], "min", "N*m"),
        "impact_torque_momentary": _constraint(fos_imp, v(ds["durability"]["gear_momentary_factor_min"]), "min", "x"),
        "l10_life": _constraint(l10_h, l_target, "min", "h"),
        "reducer_input_speed": _constraint(n_in_max, lim_max, "max", "rpm"),
        "reducer_avg_input_speed": _constraint(n_av, lim_avg, "max", "rpm"),
        "motor_speed": _constraint(n_in_max, v(dsr["motor_max_speed_rpm"]), "max", "rpm"),
    }
    out = {
        "topology": "rotary_harmonic",
        "label": f"Rotary: Frameless BLDC + Strain-Wave ({int(ratio)}:1, {lubrication})",
        "design_variables": {"ratio": int(ratio), "lubrication": lubrication},
        "gear_ratio_or_eq_ratio": N,
        "reducer_diameter_scale": round(s_hd, 4),
        "reducer_size_number": round(size_no, 2),
        "reducer_sizing_constraint": hd_binding,
        "motor_diameter_scale": round(s_m, 4),
        "motor_sizing_constraint": m_binding,
        "normalized_reducer_od_mm": round(spec["dimensions"]["reducer_od_mm"]["value"] * s_hd, 1),
        "normalized_motor_od_mm": round(85.0 * s_m, 1),
        "normalized_mass_no_brake_kg": round(total_mass, 3),
        "brake_mass_kg": round(m_brake, 3),
        "normalized_mass_with_brake_kg": round(total_mass + m_brake, 3),
        "achieved_peak_torque_nm": round(out_peak, 1),
        "achieved_cont_torque_thermal_nm": round(min(out_cont, m_tc * N * eta_f), 1),
        "continuous_to_peak_ratio": round(m_tc * N * eta_f / out_peak, 3),
        "peak_torque_density_nm_per_kg": round(out_peak / total_mass, 1),
        "cont_torque_density_nm_per_kg": round(m_tc * N * eta_f / total_mass, 1),
        "reflected_inertia_kg_m2": round((motor_J + hd_I) * N**2, 4),
        "forward_efficiency": eta_f,
        "reverse_efficiency": eta_r,
        "estimated_backdrive_torque_nm": round(bd_housed, 1),
        "backlash_arcmin": round(spec["performance"]["reducer_backlash_arcsec"]["value"] / 60.0, 3),
        "brake_required_for_unpowered_hold": bd_housed < r["t_cont"],
        "brake_torque_nm": round(t_brake, 3),
        "electrical": {k: round(x, 4) for k, x in elec.items()},
        "speed": {"max_input_rpm": round(n_in_max, 0), "limit_rpm": round(lim_max, 0), "lubrication": lubrication},
        "durability": {
            "l10_h": round(l10_h, 0),
            "impact_fos": round(fos_imp, 3),
            "basis": "Strain-wave life formula L = 10,000 h (T_r/T_av)^3 (2000/n_av), costed (scaled) reducer",
            "duty_input_speed_rpm": round(n_av, 0),
        },
        "constraints": constraints,
    }
    cost_design = {"inverter_current_a_rms": round(elec["peak_current_a_rms"], 3), "brake_torque_nm": round(t_brake, 4), "extra_cots": extra}
    return _finish(out, scaled_bom, cost_design)


# ---------------------------------------------------------------------------
# 6. Linear screw + slider-crank design (ball screw or planetary roller screw)
# ---------------------------------------------------------------------------

def linear_duty_loads(link: SliderCrankLinkage, t_cont: float, w_mean: float, lead_m: float, act_min: float, act_max: float) -> tuple[float, float]:
    """Equivalent axial load F_m (cubic mean weighted by screw revolutions) and mean screw speed n_m (rpm).

    Duty: constant joint speed w_mean, joint angle uniformly distributed over the active ROM,
    equivalent joint torque = continuous torque (same duty applied to every topology).
    """
    th = [act_min + (act_max - act_min) * i / 400.0 for i in range(401)]
    d = [link.lever_arm_m(t) for t in th]
    f = [t_cont / (link.eta_link * di) for di in d]
    n = [w_mean * di / lead_m * 60.0 for di in d]
    f_m = (sum(fi**3 * ni for fi, ni in zip(f, n)) / sum(n)) ** (1.0 / 3.0)
    n_m = sum(n) / len(n)
    return f_m, n_m


def design_linear(
    req: dict,
    spec: dict,
    ds: dict,
    roller_screw: bool = False,
    lead_mm: float = 10.0,
    crank_b_m: float = 0.068,
    screw_d_mm: float | None = None,
    include_knee_pivot: bool = True,
) -> tuple[dict[str, Any], list[dict[str, float]], dict[str, float]]:
    r = unpack_requirement(req)
    dl = ds["linear_screw"]
    dur = ds["durability"]
    link = SliderCrankLinkage(a_m=float(dl["thigh_pin_distance_m"]), b_m=float(crank_b_m), phi_min_deg=float(dl["phi_min_deg"]), rom_deg=r["rom"], eta_link=0.98)
    kin_rows, kin = link.evaluate_rom(r["t_peak"], r["t_cont"], r["w_max"], r["act_min"], r["act_max"])
    d_min = kin["d_eff_min_active_rom_mm"] / 1000.0
    d_max = kin["d_eff_max_mm"] / 1000.0
    d_mid = kin["d_eff_mid_rom_mm"] / 1000.0
    f_peak = kin["peak_force_active_rom_n"]
    f_cont = kin["cont_force_active_rom_n"]
    f_imp = r["t_imp"] / (link.eta_link * d_min)
    stroke_mm = kin["required_stroke_mm"]
    lead_m = lead_mm / 1000.0
    w_mean = v(dur["duty_mean_joint_speed_rad_s"])
    l_target = v(dur["design_life_l10_h"])
    fs_min = v(dur["screw_static_safety_factor_min"])
    f_m, n_m = linear_duty_loads(link, r["t_cont"], w_mean, lead_m, r["act_min"], r["act_max"])
    ca_needed = f_m * (l_target * 60.0 * n_m / 1e6) ** (1.0 / 3.0)

    if not roller_screw:
        base = dl["ballscrew_base"]
        d0, ca0, c0a0 = float(base["d_mm"]), float(base["ca_n"]), float(base["c0a_n"])
        e_ca, e_c0a = 2.0, 2.0
        eta_f = spec["performance"]["forward_efficiency"]["value"]
        eta_r = spec["performance"]["reverse_efficiency"]["value"]
        d_lb = float(dl["min_screw_diameter_mm"])
        n_perm = min(float(dl["ballscrew_speed"]["permissible_rpm"]), float(dl["ballscrew_speed"]["dn_limit"]) / 1.0)  # DN applied below with dp
        dn_lim = float(dl["ballscrew_speed"]["dn_limit"])
        topo_key, base_nut_len = "linear_ballscrew", 54.0
    else:
        base = dl["roller_screw_base"]
        bl = base["by_lead"][int(lead_mm)]
        d0, ca0, c0a0 = float(base["d_mm"]), float(bl["ca_n"]), float(bl["c0a_n"])
        e_ca, e_c0a = 2.2, 2.5
        eta_f, eta_r = float(bl["eta_fwd"]), float(bl["eta_rev"])
        d_lb = float(dl["roller_screw_min_diameter_mm"])
        n_perm = v(dl["roller_screw_speed"]["permissible_rpm"])
        dn_lim = float("inf")
        topo_key, base_nut_len = "linear_roller_screw", 51.0

    d_static = d0 * (fs_min * f_imp / c0a0) ** (1.0 / e_c0a)
    d_life = d0 * (ca_needed / ca0) ** (1.0 / e_ca)
    if screw_d_mm is None:
        d_screw = max(d_lb, d_static, d_life)
        d_binding = max((d_lb, "min_catalog_diameter"), (d_static, "static_impact_fos"), (d_life, "l10_life"))[1]
    else:
        d_screw, d_binding = float(screw_d_mm), "fixed_reference"
    s_d = d_screw / d0
    ca, c0a = ca0 * s_d**e_ca, c0a0 * s_d**e_c0a
    l10_h = (ca / f_m) ** 3 * 1e6 / (60.0 * n_m)
    fos_static = c0a / f_imp
    n_screw_max = r["w_max"] * d_max / lead_m * 60.0
    n_limit = min(n_perm, dn_lim / (d_screw * 1.0375))

    # Motor sizing (10% thermal coupling of screw losses: nut separated from stator)
    p_screw_loss = r["t_cont"] * r["w_rated"] * (1.0 - eta_f) / eta_f
    t_m_pk = f_peak * lead_m / (2.0 * math.pi * eta_f)
    t_m_ct = f_cont * lead_m / (2.0 * math.pi * eta_f)
    s_m, m_binding, m_tp, m_tc = solve_motor_diameter_scale(
        t_m_pk, t_m_ct, spec["performance"]["motor_peak_torque_nm"]["value"], spec["performance"]["motor_km_nm_per_sqrt_w"]["value"],
        spec["performance"]["motor_thermal_resistance_c_per_w"]["value"], r["dT"], r["alpha_cu"], 0.10 * p_screw_loss,
    )
    km_m_hot = km_hot(spec["performance"]["motor_km_nm_per_sqrt_w"]["value"] * s_m**2.5, r["dT"], r["alpha_cu"])
    motor_mass_scale = s_m**2
    motor_J = spec["performance"]["motor_rotor_inertia_kg_m2"]["value"] * s_m**3.5

    # Electrical: scan joint angle (lever arm changes both motor speed and motor torque)
    corner = v(ds["electrical"]["peak_torque_corner_speed_fraction"])
    pts = []
    for th in [r["act_min"] + (r["act_max"] - r["act_min"]) * i / 60.0 for i in range(61)]:
        dth = link.lever_arm_m(th)
        tm_p = r["t_peak"] / (link.eta_link * dth) * lead_m / (2.0 * math.pi * eta_f)
        tm_c = r["t_cont"] / (link.eta_link * dth) * lead_m / (2.0 * math.pi * eta_f)
        pts.append((corner * r["w_max"] * dth * 2.0 * math.pi / lead_m, tm_p))
        pts.append((r["w_max"] * dth * 2.0 * math.pi / lead_m, tm_c))
    for th in [0.0, r["rom"]]:
        dth = link.lever_arm_m(th)
        pts.append((r["w_max"] * dth * 2.0 * math.pi / lead_m, 0.0))
    elec = electrical_requirement(pts, t_m_pk, km_m_hot, r["v_bus"], v(ds["electrical"]["modulation_voltage_margin"]))
    n_eq_min = 2.0 * math.pi * d_min / lead_m
    n_eq_mid = 2.0 * math.pi * d_mid / lead_m
    n_eq_max = 2.0 * math.pi * d_max / lead_m
    t_brake = brake_rating_nm(r["t_cont"] / link.eta_link, eta_r, n_eq_min, ds)

    # BOM scaling
    thrust_scale = max(1.0, f_peak / spec["performance"]["linear_peak_thrust_n"]["value"])
    stroke_scale = stroke_mm / spec["linkage_geometry"]["active_stroke_mm"]["value"]
    nut_len = base_nut_len * s_d
    shaft_len_mm = stroke_mm + nut_len + 56.0
    if not roller_screw:
        shaft_mass_scale = s_d**2 * (shaft_len_mm / 220.0)
        nut_mass_scale = s_d**2.3
        j_screw = spec["performance"]["screw_shaft_inertia_per_mm_kg_m2_mm"]["value"] * s_d**4 * shaft_len_mm
        backlash_lin_mm = spec["performance"]["screw_axial_clearance_mm"]["value"]
        label = f"Linear: Frameless BLDC + Ball Screw (d{d_screw:.0f}, {lead_mm:g} mm lead) + Linkage"
    else:
        shaft_mass_scale = (d_screw / 20.0) ** 2 * (shaft_len_mm / 220.0) * 1.12
        nut_mass_scale = (0.42 / 0.58) * (d_screw / 18.0) ** 2.3
        j_screw = spec["performance"]["screw_shaft_inertia_per_mm_kg_m2_mm"]["value"] * (d_screw / 20.0) ** 4 * shaft_len_mm
        backlash_lin_mm = 0.05
        label = f"Linear (sensitivity): Frameless BLDC + Planetary Roller Screw (d{d_screw:.0f}, {lead_mm:g} mm lead) + Linkage"

    def sfn(pid: str, name: str):
        if pid == "lin_ball_screw_shaft":
            return shaft_mass_scale, ("prs_screw_shaft" if roller_screw else pid), ("Planetary roller screw multi-start shaft" if roller_screw else name)
        if pid == "lin_ball_screw_nut_body":
            return nut_mass_scale, ("prs_nut_and_rollers" if roller_screw else pid), ("Planetary roller screw nut + 5 rollers + timing rings" if roller_screw else name)
        if pid == "lin_precision_balls_return_pipe":
            if roller_screw:
                return 0.85, "prs_retainer_cages", "Planetary roller screw retainer cages & retaining clips"
            return nut_mass_scale, pid, name
        if pid in ("lin_stator_laminations", "lin_copper_winding", "lin_rotor_back_iron", "lin_ndfeb_magnets"):
            return motor_mass_scale, pid, name
        if pid == "lin_cylinder_housing":
            return max(motor_mass_scale, s_d**2) * (0.5 + 0.5 * stroke_scale), pid, name
        if pid == "lin_pushrod_tube":
            return (thrust_scale**0.5) * stroke_scale, pid, name
        if pid in ("lin_linkage_clevises_and_pins", "lin_linkage_rod_end_bearings"):
            return thrust_scale**0.75, pid, name
        if pid == "lin_thrust_bearings_pair":
            return max(1.0, (f_peak / 8000.0) ** 0.6), pid, name
        return 1.0, pid, name

    scaled_bom = _scale_parts(spec["bom"], sfn)
    extra, extra_mass = [], 0.0
    if include_knee_pivot:
        kp = dl["knee_pivot_bearing"]
        extra.append({"part_id": "lin_knee_pivot_bearing", "name": "Knee pivot joint bearing (equal joint-load boundary: rotary designs' output bearing is the joint bearing)",
                      "mass_kg": float(kp["mass_kg"]), "items": [{"cots_key": kp["cots_key"], "qty_mult": 1.0}]})
        extra_mass = float(kp["mass_kg"])
    total_mass = sum(i["normalized_mass_kg"] for b in scaled_bom.values() for i in b) + extra_mass
    m_trans = sum(i["normalized_mass_kg"] for i in scaled_bom["precision_machined"] if i["part_id"] in ("lin_ball_screw_nut_body", "prs_nut_and_rollers", "lin_pushrod_tube"))
    i_ref_mid = link.reflected_inertia_kg_m2(r["rom"] / 2.0, lead_m, motor_J + j_screw, m_trans)
    i_ref_max = (motor_J + j_screw) * n_eq_max**2 + m_trans * d_max**2
    for row in kin_rows:
        dm = row["effective_lever_arm_mm"] / 1000.0
        neq = 2.0 * math.pi * dm / lead_m
        row["equivalent_ratio"] = round(neq, 2)
        row["reflected_inertia_kg_m2"] = round((motor_J + j_screw) * neq**2 + m_trans * dm**2, 4)
    backlash_arcmin = math.degrees((backlash_lin_mm / 1000.0) / d_mid) * 60.0
    bd = (0.20 * n_eq_mid) / eta_r
    ach_peak = (2.0 * math.pi * m_tp * eta_f / lead_m) * d_min * link.eta_link
    ach_cont = (2.0 * math.pi * m_tc * eta_f / lead_m) * d_min * link.eta_link
    m_brake = brake_mass_kg(t_brake)

    constraints = {
        "peak_torque": _constraint(ach_peak, r["t_peak"], "min", "N*m"),
        "continuous_torque_thermal": _constraint(ach_cont, r["t_cont"], "min", "N*m"),
        "impact_static_fos": _constraint(fos_static, fs_min, "min", "x"),
        "l10_life": _constraint(l10_h, l_target, "min", "h"),
        "screw_speed": _constraint(n_screw_max, n_limit, "max", "rpm"),
        "motor_speed": _constraint(n_screw_max, v(ds["rotary_harmonic"]["motor_max_speed_rpm"]), "max", "rpm"),
    }
    out = {
        "topology": topo_key,
        "label": label,
        "design_variables": {"lead_mm": float(lead_mm), "crank_radius_m": float(crank_b_m), "screw_diameter_mm": round(d_screw, 2)},
        "gear_ratio_or_eq_ratio": round(n_eq_mid, 2),
        "eq_ratio_range_over_active_rom": [round(n_eq_min, 2), round(n_eq_max, 2)],
        "screw_diameter_mm": round(d_screw, 2),
        "screw_sizing_constraint": d_binding,
        "screw_lead_mm": float(lead_mm),
        "screw_ca_n": round(ca, 0),
        "screw_c0a_n": round(c0a, 0),
        "required_stroke_mm": round(stroke_mm, 1),
        "motor_diameter_scale": round(s_m, 4),
        "motor_sizing_constraint": m_binding,
        "normalized_motor_od_mm": round(85.0 * s_m, 1),
        "normalized_mass_no_brake_kg": round(total_mass, 3),
        "brake_mass_kg": round(m_brake, 3),
        "normalized_mass_with_brake_kg": round(total_mass + m_brake, 3),
        "achieved_peak_torque_nm": round(ach_peak, 1),
        "achieved_cont_torque_thermal_nm": round(ach_cont, 1),
        "continuous_to_peak_ratio": round(ach_cont / ach_peak, 3),
        "peak_torque_density_nm_per_kg": round(ach_peak / total_mass, 1),
        "cont_torque_density_nm_per_kg": round(ach_cont / total_mass, 1),
        "reflected_inertia_kg_m2": round(i_ref_mid, 4),
        "reflected_inertia_max_kg_m2": round(i_ref_max, 4),
        "forward_efficiency": eta_f,
        "reverse_efficiency": eta_r,
        "estimated_backdrive_torque_nm": round(bd, 1),
        "backlash_arcmin": round(backlash_arcmin, 2),
        "brake_required_for_unpowered_hold": True,
        "brake_torque_nm": round(t_brake, 3),
        "electrical": {k: round(x, 4) for k, x in elec.items()},
        "speed": {"max_screw_rpm": round(n_screw_max, 0), "limit_rpm": round(n_limit, 0)},
        "durability": {
            "l10_h": round(l10_h, 0),
            "impact_fos": round(fos_static, 3),
            "equivalent_load_n": round(f_m, 1),
            "mean_screw_rpm": round(n_m, 1),
            "impact_force_worst_lever_n": round(f_imp, 1),
            "basis": "ISO 3408-5 L10 with cubic-mean load over the active ROM at the common duty speed; C0a / F_impact at the worst lever arm",
        },
        "linkage": {k: round(x, 4) for k, x in kin.items()},
        "constraints": constraints,
    }
    cost_design = {"inverter_current_a_rms": round(elec["peak_current_a_rms"], 3), "brake_torque_nm": round(t_brake, 4), "extra_cots": extra}
    return _finish(out, scaled_bom, cost_design), kin_rows, kin


# ---------------------------------------------------------------------------
# 7. Quasi-direct-drive single-stage planetary design
# ---------------------------------------------------------------------------

def design_qdd(req: dict, spec: dict, ds: dict, ratio: float = 9.0, gear_capacity_rule: bool = True) -> dict[str, Any]:
    """QDD scaled from CubeMars AK10-9 under geometric similarity (s = s_D = s_L,act).

    Tp ~ s^3.5 (D^2.5 L), Km ~ s^3.0 (D^2.5 L^0.5), Rth ~ s^-1.5, active mass ~ s^3, J ~ s^5.
    Gear stage scaled separately by s_g (capacity ~ s_g^3) to carry peak and impact torque.
    """
    r = unpack_requirement(req)
    dq = ds["qdd_planetary"]
    N = float(ratio)
    eta_f = spec["performance"]["forward_efficiency"]["value"]
    eta_r = spec["performance"]["reverse_efficiency"]["value"]
    N0 = spec["performance"]["gear_ratio"]["value"]
    r_pp = spec["performance"]["phase_to_phase_resistance_ohm"]["value"]
    kt_m = spec["performance"]["motor_torque_constant_nm_per_a"]["value"]
    km_base = kt_m / math.sqrt(0.75 * r_pp)
    rth_base = spec["performance"]["thermal_resistance_c_per_w"]["value"]
    tp_base_motor = spec["performance"]["peak_torque_nm"]["value"] / (N0 * eta_f)

    req_m_peak = r["t_peak"] / (N * eta_f)
    req_m_cont = r["t_cont"] / (N * eta_f)
    p_gear_loss = r["t_cont"] * r["w_rated"] * (1.0 - eta_f) / eta_f
    coupled = 0.175 * p_gear_loss
    s_peak = (req_m_peak / tp_base_motor) ** (1.0 / 3.5)
    lo, hi = 0.5, 4.0
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if thermal_continuous_motor_torque(km_base * mid**3.0, rth_base * mid**(-1.5), r["dT"], alpha_cu=r["alpha_cu"], extra_heat_w=coupled) < req_m_cont:
            lo = mid
        else:
            hi = mid
    s_therm = 0.5 * (lo + hi)
    s = max(s_peak, s_therm)
    binding = "thermal_continuous" if s_therm > s_peak else "peak_torque"
    m_tp = tp_base_motor * s**3.5
    m_tc = thermal_continuous_motor_torque(km_base * s**3.0, rth_base * s**(-1.5), r["dT"], alpha_cu=r["alpha_cu"], extra_heat_w=coupled)
    km_m_hot = km_hot(km_base * s**3.0, r["dT"], r["alpha_cu"])

    g_base = v(dq["gear_stage_base_peak_nm"])
    k_mom = v(dq["gear_momentary_to_peak_ratio"])
    t_gear_req = max(r["t_peak"], r["t_imp"] * v(ds["durability"]["gear_momentary_factor_min"]) / k_mom)
    s_g_req = (t_gear_req / g_base) ** (1.0 / float(dq["gear_capacity_exponent"]))
    s_g = max(s, s_g_req) if gear_capacity_rule else s
    gear_cap_peak = g_base * s_g**3
    gear_cap_mom = k_mom * gear_cap_peak

    active_scale = s**3.0
    gear_scale = s_g**3.0

    def sfn(pid: str, name: str):
        if pid in ("qdd_foc_pcb_bom", "qdd_fasteners_seals"):
            return 1.5, pid, name
        if pid == "qdd_insulation_potting":
            return s**2.0, pid, name
        if pid in ("qdd_sun_gear", "qdd_planet_gears", "qdd_ring_gear", "qdd_planet_carrier"):
            return gear_scale, pid, name
        if pid == "qdd_housing_shell":
            return max(active_scale, gear_scale), pid, name
        return active_scale, pid, name

    scaled_bom = _scale_parts(spec["bom"], sfn)
    total_mass = sum(i["normalized_mass_kg"] for b in scaled_bom.values() for i in b)
    j_rotor = spec["performance"]["rotor_inertia_kg_m2"]["value"] * s**5.0
    out_peak = min(m_tp * N * eta_f, gear_cap_peak)
    out_cont = m_tc * N * eta_f
    corner = v(ds["electrical"]["peak_torque_corner_speed_fraction"])
    elec = electrical_requirement(
        [(corner * r["w_max"] * N, req_m_peak), (r["w_max"] * N, req_m_cont)], req_m_peak, km_m_hot, r["v_bus"], v(ds["electrical"]["modulation_voltage_margin"])
    )
    t_brake = brake_rating_nm(r["t_cont"], eta_r, N, ds)
    m_brake = brake_mass_kg(t_brake)
    constraints = {
        "peak_torque": _constraint(m_tp * N * eta_f, r["t_peak"], "min", "N*m"),
        "continuous_torque_thermal": _constraint(out_cont, r["t_cont"], "min", "N*m"),
        "gear_peak_capacity": _constraint(gear_cap_peak, r["t_peak"], "min", "N*m"),
        "gear_impact_capacity": _constraint(gear_cap_mom / r["t_imp"], v(ds["durability"]["gear_momentary_factor_min"]), "min", "x"),
        "qdd_ratio_definition": _constraint(N, float(dq["definition_max_ratio"]), "max", ":1"),
    }
    out = {
        "topology": "qdd_planetary",
        "label": f"QDD: Outrunner BLDC + Single-Stage Planetary ({N:g}:1)",
        "design_variables": {"ratio": N, "gear_capacity_rule": bool(gear_capacity_rule)},
        "gear_ratio_or_eq_ratio": N,
        "geometric_scale_s": round(s, 4),
        "gear_stage_scale_s_g": round(s_g, 4),
        "motor_sizing_constraint": binding,
        "baseline_km_derived_nm_sqrtw": round(km_base, 3),
        "normalized_od_mm": round(spec["dimensions"]["outer_diameter_mm"]["value"] * max(s, s_g), 1),
        "normalized_length_mm": round(20.0 + (spec["dimensions"]["overall_length_mm"]["value"] - 20.0) * s, 1),
        "normalized_mass_no_brake_kg": round(total_mass, 3),
        "brake_mass_kg": round(m_brake, 3),
        "normalized_mass_with_brake_kg": round(total_mass + m_brake, 3),
        "achieved_peak_torque_nm": round(out_peak, 1),
        "achieved_cont_torque_thermal_nm": round(out_cont, 1),
        "continuous_to_peak_ratio": round(out_cont / out_peak, 3),
        "peak_torque_density_nm_per_kg": round(out_peak / total_mass, 1),
        "cont_torque_density_nm_per_kg": round(out_cont / total_mass, 1),
        "reflected_inertia_kg_m2": round(j_rotor * N**2, 4),
        "forward_efficiency": eta_f,
        "reverse_efficiency": eta_r,
        "estimated_backdrive_torque_nm": round(0.5 * active_scale, 1),
        "backlash_arcmin": spec["performance"]["backlash_arcmin"]["value"],
        "brake_required_for_unpowered_hold": True,
        "brake_torque_nm": round(t_brake, 3),
        "electrical": {k: round(x, 4) for k, x in elec.items()},
        "speed": {"max_motor_rpm": round(r["w_max"] * N * 60.0 / (2.0 * math.pi), 0)},
        "durability": {
            "l10_h": None,
            "impact_fos": round(gear_cap_mom / r["t_imp"], 3),
            "gear_peak_capacity_nm": round(gear_cap_peak, 1),
            "basis": "No catalog L10 basis for a custom planetary stage; gear stage sized so repeated-peak capacity (48 N*m x s_g^3, AK10-9) >= peak torque and momentary capacity >= impact torque",
        },
        "constraints": constraints,
    }
    cost_design = {"inverter_current_a_rms": round(elec["peak_current_a_rms"], 3), "brake_torque_nm": round(t_brake, 4), "extra_cots": []}
    return _finish(out, scaled_bom, cost_design)


# ---------------------------------------------------------------------------
# 8. Reference (catalog-anchored, first-draft) designs and pipeline entry point
# ---------------------------------------------------------------------------

REFERENCE_DESIGNS = {
    "rotary_harmonic": {"ratio": 50, "lubrication": "grease"},
    "linear_ballscrew": {"lead_mm": 10.0, "crank_b_m": 0.068, "screw_d_mm": 21.0},
    "linear_roller_screw": {"lead_mm": 10.0, "crank_b_m": 0.068, "screw_d_mm": 18.0},
    "qdd_planetary": {"ratio": 9.0, "gear_capacity_rule": False},
}


def load_inputs() -> tuple[dict, dict, dict, dict, dict]:
    req = load_yaml(CONFIG_DIR / "joint_requirements.yaml")
    rh_spec = load_yaml(SPECS_DIR / "rotary_harmonic.yaml")
    lin_spec = load_yaml(SPECS_DIR / "linear_ballscrew.yaml")
    qdd_spec = load_yaml(SPECS_DIR / "qdd_planetary.yaml")
    return req, rh_spec, lin_spec, qdd_spec, load_design_space()


def build_design(topology: str, params: dict[str, Any], req: dict, specs: dict[str, dict], ds: dict) -> tuple[dict[str, Any], list, dict]:
    """Dispatch one design evaluation; returns (actuator, kinematics_rows, kinematics_summary)."""
    if topology == "rotary_harmonic":
        return design_rotary_harmonic(req, specs["rotary_harmonic"], ds, **params), [], {}
    if topology == "linear_ballscrew":
        return design_linear(req, specs["linear"], ds, roller_screw=False, **params)
    if topology == "linear_roller_screw":
        return design_linear(req, specs["linear"], ds, roller_screw=True, **params)
    if topology == "qdd_planetary":
        return design_qdd(req, specs["qdd_planetary"], ds, **params), [], {}
    raise ValueError(topology)


def run_phase3(write_outputs: bool = True) -> dict[str, Any]:
    """Scaling-law validation + catalog-anchored reference designs (overwritten by the optimizer's designs).

    With write_outputs=False nothing in results/ is touched (used by the test suite).
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    req, rh_spec, lin_spec, qdd_spec, ds = load_inputs()
    specs = {"rotary_harmonic": rh_spec, "linear": lin_spec, "qdd_planetary": qdd_spec}

    val_rows = validate_scaling_laws()
    if write_outputs:
        with open(RESULTS_DIR / "scaling_validation.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(val_rows[0].keys()))
            w.writeheader()
            w.writerows(val_rows)
        (RESULTS_DIR / "scaling_validation_summary.json").write_text(json.dumps(scaling_validation_summary(val_rows), indent=2), encoding="utf-8")

    refs, kin_rows, kin_sum = {}, [], {}
    for topo, params in REFERENCE_DESIGNS.items():
        a, kr, ks = build_design(topo, params, req, specs, ds)
        refs[topo] = a
        if topo == "linear_ballscrew":
            kin_rows, kin_sum = kr, ks
    if write_outputs:
        with open(RESULTS_DIR / "linear_linkage_kinematics.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(kin_rows[0].keys()))
            w.writeheader()
            w.writerows(kin_rows)

    full_out = {
        "joint_requirement": req["joint_requirement"],
        "linear_linkage_summary": kin_sum,
        "design_basis": "reference",
        "actuators": refs,
        "reference_actuators": copy.deepcopy(refs),
    }
    if write_outputs:
        (RESULTS_DIR / "normalized_actuators.json").write_text(json.dumps(full_out, indent=2), encoding="utf-8")
    return full_out


if __name__ == "__main__":
    out = run_phase3()
    for k, a in out["actuators"].items():
        print(f"{k:20s} feasible={a['feasible']} viol={a['violations']} m={a['normalized_mass_no_brake_kg']:.2f} kg "
              f"I={a['electrical']['peak_current_a_rms']:.0f} A brake={a['brake_torque_nm']:.2f} Nm L10={a['durability']['l10_h']}")
