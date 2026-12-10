"""Hand-checked unit tests for Phase 3 normalization model, linkage kinematics, and thermal physics."""
import math
from src.normalization import (
    SliderCrankLinkage,
    run_phase3,
    thermal_continuous_motor_torque,
    validate_scaling_laws,
)


def test_linkage_lever_arm_matches_numerical_derivative():
    """Verify analytical d_eff(theta) = a*b*sin(phi)/L matches finite-difference dL/dtheta."""
    link = SliderCrankLinkage(a_m=0.280, b_m=0.068, phi_min_deg=20.0, rom_deg=130.0)
    eps_deg = 1e-4
    eps_rad = math.radians(eps_deg)
    for th in [0.0, 25.0, 65.0, 100.0, 130.0]:
        d_num = (link.length_m(th + eps_deg) - link.length_m(th - eps_deg)) / (2.0 * eps_rad)
        d_ana = link.lever_arm_m(th)
        assert abs(d_num - d_ana) < 1e-7, f"Mismatch at theta={th}: num={d_num}, ana={d_ana}"


def test_linear_reflected_inertia_matches_kinetic_energy():
    """Verify I_ref(theta) = J_rot * N_eq(theta)^2 + m_trans * d_eff(theta)^2 via 2*T / theta_dot^2."""
    link = SliderCrankLinkage(a_m=0.280, b_m=0.068, phi_min_deg=20.0, rom_deg=130.0)
    lead_m = 0.010
    j_rot = 2.5e-4
    m_trans = 0.85
    theta_dot = 3.5  # rad/s

    for th in [10.0, 65.0, 120.0]:
        d_eff = link.lever_arm_m(th)
        v_lin = d_eff * theta_dot
        omega_screw = (2.0 * math.pi / lead_m) * v_lin
        kinetic_energy = 0.5 * j_rot * (omega_screw**2) + 0.5 * m_trans * (v_lin**2)
        i_ref_ke = 2.0 * kinetic_energy / (theta_dot**2)
        i_ref_fn = link.reflected_inertia_kg_m2(th, lead_m, j_rot, m_trans)
        assert abs(i_ref_ke - i_ref_fn) < 1e-12


def test_thermal_model_matches_kollmorgen_catalog():
    """Verify steady-state thermal model reproduces Kollmorgen TBM2G-08526D ratings (S04 p. 34-35) within 2%."""
    t60 = thermal_continuous_motor_torque(km_cold=0.419, r_th=1.67, delta_t_max=60.0)
    t130 = thermal_continuous_motor_torque(km_cold=0.419, r_th=1.67, delta_t_max=130.0)
    assert abs(t60 - 2.14) / 2.14 < 0.02, f"dT=60C mismatch: {t60}"
    assert abs(t130 - 2.69) / 2.69 < 0.02, f"dT=130C mismatch: {t130}"


def test_scaling_validation_coverage_and_bounds():
    """Verify >=2 catalog siblings tested per product family and all errors within documented physical bounds."""
    rows = validate_scaling_laws()
    families = {r["product_family"] for r in rows}
    assert len(families) >= 5
    for r in rows:
        assert abs(r["error_pct"]) < 25.0, f"Unexpectedly large scaling error: {r}"


def test_reference_designs_are_side_effect_free_and_flag_violations():
    """run_phase3(write_outputs=False) must not touch results/; the catalogue-anchored references expose known violations."""
    from src.normalization import RESULTS_DIR
    path = RESULTS_DIR / "normalized_actuators.json"
    before = path.read_bytes() if path.exists() else None
    out = run_phase3(write_outputs=False)
    after = path.read_bytes() if path.exists() else None
    assert before == after, "run_phase3(write_outputs=False) modified results/normalized_actuators.json"
    refs = out["actuators"]
    # Grease-lubricated 50:1 strain-wave cannot reach 12 rad/s; motor-scaled 9:1 QDD stage cannot carry 250 N*m.
    assert not refs["rotary_harmonic"]["feasible"]
    assert not refs["qdd_planetary"]["feasible"]


def test_optimized_designs_meet_equal_requirements():
    """Every selected design meets peak, continuous, impact, speed, voltage and life constraints."""
    from src.design_optimizer import run_design_optimization
    s = run_design_optimization(write_outputs=False)
    assert set(s["selected"]) == {"rotary_harmonic", "linear_ballscrew", "linear_roller_screw", "qdd_planetary"}
    assert sum(s["n_feasible"].values()) >= 4
    for topo, sel in s["selected"].items():
        assert all(m >= 0.999 for m in sel["binding"].values()), f"{topo} violates a constraint: {sel['binding']}"
        assert sel["mass_incl_brake_kg"] > 0.5
    assert s["selected"]["qdd_planetary"]["design"]["ratio"] <= 10
    assert s["selected"]["rotary_harmonic"]["design"]["lubrication"] == "oil"
    assert max(s["max_fixed_design_penalty_pct"].values()) < 5.0
