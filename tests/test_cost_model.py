"""Hand-checked unit tests for Phase 4 Process-Based Cost Model (src/cost_model.py)."""
import copy
import json
import math
from pathlib import Path

from src.cost_model import (
    RESULTS_DIR,
    compute_annual_fixed_machine_cost,
    evaluate_actuator_bom,
    evaluate_all_topologies,
    evaluate_cots_item,
    evaluate_custom_route,
    load_configs,
    solve_process_switchover,
)


def test_hand_checked_machine_fixed_cost():
    """Verify Hemsen et al. (2023, L22) annual fixed machine cost on cnc_5axis_mill."""
    cfg = load_configs("US")
    equip = cfg["processes"]["equipment"]["cnc_5axis_mill"]
    # Hand calculation:
    # CapEx = 380,000 * 1.0 = 380,000; life = 6 yr; r_int = 0.065; maint = 0.10; area = 12 m^2; space = 320 $/m^2/yr
    expected = (380_000.0 / 6.0) + (0.5 * 380_000.0 * 0.065) + (380_000.0 * 0.10) + (12.0 * 320.0)
    actual = compute_annual_fixed_machine_cost(equip, cfg["rates"])
    assert abs(actual - expected) < 1e-6, f"Expected {expected}, got {actual}"


def test_tooling_amortization_and_die_replacement():
    """Verify tooling amortization accounts for die replacement when N_cum * k / y > die_life."""
    cfg = load_configs("US")
    tmpl = cfg["processes"]["route_templates"]["al_structural_complex"]["high_vol"]
    # Tooling = $68,000; die_life = 120,000; horizon = 5 yr
    # At V = 10,000 -> N_cum = 50,000 <= 120,000 -> 1 die -> $68,000 / 50,000 = $1.36/unit
    res_10k = evaluate_custom_route(tmpl, "aluminum_7075_t6", 0.462, 0.462, 1, 10_000.0, cfg)
    assert abs(res_10k["tooling_usd"] - (68_000.0 / 50_000.0)) < 1e-6

    # At V = 100,000 -> N_cum = 500,000 -> ceil(500,000 / 120,000) = 5 dies -> 5 * $68,000 / 500,000 = $0.68/unit
    res_100k = evaluate_custom_route(tmpl, "aluminum_7075_t6", 0.462, 0.462, 1, 100_000.0, cfg)
    assert abs(res_100k["tooling_usd"] - (5 * 68_000.0 / 500_000.0)) < 1e-6


def test_cots_exact_tiers_wright_and_floor():
    """Verify published DigiKey tiers are exact, Wright applies only beyond Q_max, and floor holds."""
    cfg = load_configs("US")
    # horizon = 5 yr -> annual V = N_cum / 5
    # Exact published tiers for foc_mosfets_12x: qty 1=$42.84, 100=$19.44, 1000=$16.20, 5000=$12.72
    r1 = evaluate_cots_item("foc_mosfets_12x", 1.0 / 5.0, cfg)
    r100 = evaluate_cots_item("foc_mosfets_12x", 100.0 / 5.0, cfg)
    r1000 = evaluate_cots_item("foc_mosfets_12x", 1000.0 / 5.0, cfg)
    r5000 = evaluate_cots_item("foc_mosfets_12x", 5000.0 / 5.0, cfg)

    assert abs(r1["total_usd"] - 42.84) < 1e-6
    assert abs(r100["total_usd"] - 19.44) < 1e-6
    assert abs(r1000["total_usd"] - 16.20) < 1e-6
    assert abs(r5000["total_usd"] - 12.72) < 1e-6

    # Beyond Q_max=5000: N_cum = 50,000 (V = 10,000) -> 12.72 * (50000/5000)^log2(0.85)
    r50k = evaluate_cots_item("foc_mosfets_12x", 10_000.0, cfg)
    expected_50k = 12.72 * (10.0 ** math.log(0.85, 2))
    assert r50k["regime"] == "wright_beyond_published"
    assert abs(r50k["total_usd"] - expected_50k) < 1e-6

    # At very high volume (V = 1,000,000 -> N_cum = 5,000,000), floor = 0.35 * 12.72 = 4.452
    r5m = evaluate_cots_item("foc_mosfets_12x", 1_000_000.0, cfg)
    assert r5m["regime"] == "wright_floor_bound"
    assert abs(r5m["total_usd"] - (0.35 * 12.72)) < 1e-6


def test_endogenous_process_switchover_accuracy():
    """Verify C_low(V*) == C_high(V*) and monotonicity around endogenous switch-over V*."""
    cfg = load_configs("US")
    for tmpl_name, mat, mass in [
        ("al_structural_complex", "aluminum_7075_t6", 0.462),
        ("stator_laminations", "electrical_steel_no20", 0.353),
        ("polymer_cap_and_guides", "polymer_pa66_gf30", 0.035),
    ]:
        tmpl = cfg["processes"]["route_templates"][tmpl_name]
        ev_lo = lambda v, _t=tmpl, _m=mat, _kg=mass: evaluate_custom_route(_t["low_vol"], _m, _kg, _kg, 1, v, cfg)
        ev_hi = lambda v, _t=tmpl, _m=mat, _kg=mass: evaluate_custom_route(_t["high_vol"], _m, _kg, _kg, 1, v, cfg)
        sw = solve_process_switchover(ev_lo, ev_hi)
        assert sw["switches"] and sw["v_star_yr"] is not None
        v_star = sw["v_star_yr"]
        c_lo_star = ev_lo(v_star)["total_usd"]
        c_hi_star = ev_hi(v_star)["total_usd"]
        assert abs(c_lo_star - c_hi_star) / c_lo_star < 0.015, (
            f"{tmpl_name} crossover mismatch at V*={v_star}: low={c_lo_star}, high={c_hi_star}"
        )
        assert ev_lo(v_star * 0.5)["total_usd"] < ev_hi(v_star * 0.5)["total_usd"]
        assert ev_hi(v_star * 2.0)["total_usd"] < ev_lo(v_star * 2.0)["total_usd"]


def test_zero_double_counting_learning_vs_pbcm():
    """Changing Wright's law progress ratio b MUST NOT alter any PBCM custom part or assembly cost."""
    norm = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    cfg_85 = load_configs("US")
    cfg_80 = copy.deepcopy(cfg_85)
    cfg_80["volumes"]["volumes"]["cots_wright_learning_rate_b"]["value"] = 0.80

    for topo, act in norm["actuators"].items():
        r85 = evaluate_actuator_bom(topo, act["scaled_bom"], 10_000.0, cfg_85)
        r80 = evaluate_actuator_bom(topo, act["scaled_bom"], 10_000.0, cfg_80)
        # Custom PBCM buckets & assembly conversion MUST be identical to machine precision
        for key in (
            "precision_machined_usd",
            "extruded_sheet_laminations_usd",
            "molded_additive_usd",
            "assembly_eol_usd",
            "part_scrap_usd",
        ):
            assert abs(r85[key] - r80[key]) < 1e-12, f"Double-counting leak in {topo}.{key}!"
        # COTS MUST decrease when b drops from 0.85 to 0.80 at V=10,000 (N_cum=50,000 > Q_max)
        assert r80["cots_usd"] < r85["cots_usd"], f"Expected lower COTS at b=0.80 for {topo}"


def test_accounting_identities_and_volume_monotonicity():
    """Verify exact bucket sum reconciliation and monotonic cost drop across volumes."""
    norm = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    cfg_us = load_configs("US")
    cfg_cn = load_configs("CN")
    vols = [int(v) for v in cfg_us["volumes"]["volumes"]["annual_actuator_volumes"]]

    res_us = evaluate_all_topologies(norm, cfg_us)
    res_cn = evaluate_all_topologies(norm, cfg_cn)

    for topo in norm["actuators"]:
        prev_nb = float("inf")
        prev_wb = float("inf")
        for v in vols:
            r = res_us[topo][v]
            reconstructed = (
                r["precision_machined_usd"]
                + r["extruded_sheet_laminations_usd"]
                + r["molded_additive_usd"]
                + r["cots_usd"]
                + r["assembly_eol_usd"]
                + r["scrap_usd"]
            )
            assert abs(reconstructed - r["total_excl_brake_usd"]) < 1e-9
            assert abs((r["total_excl_brake_usd"] + r["brake_addon_usd"]) - r["total_incl_brake_usd"]) < 1e-9
            assert r["total_excl_brake_usd"] < prev_nb, f"Non-monotonic excl-brake cost for {topo} at V={v}"
            assert r["total_incl_brake_usd"] < prev_wb, f"Non-monotonic incl-brake cost for {topo} at V={v}"
            prev_nb = r["total_excl_brake_usd"]
            prev_wb = r["total_incl_brake_usd"]

            # China regional scenario must be strictly lower cost than US baseline
            assert res_cn[topo][v]["total_excl_brake_usd"] < r["total_excl_brake_usd"]
