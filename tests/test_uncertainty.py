"""Tests for durability, Monte Carlo, Sobol, scenarios, tornado, the structural tree and cost levers."""
import json

from src.cost_model import RESULTS_DIR
from src.durability_check import run_durability_check
from src.uncertainty import (
    TORNADO_DRIVERS,
    TOPOLOGIES,
    run_monte_carlo,
    run_scenario_cases,
    run_sobol_grouped,
    run_tornado_analysis,
)


def _norm():
    return json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))


def test_durability_common_duty_for_optimized_designs():
    """Optimized designs meet the common 10,000 h L10 duty and the impact requirement; PRS has the largest margins."""
    rows = {r["topology_or_variant"]: r for r in run_durability_check(write_outputs=False)}
    for topo in ("rotary_harmonic", "linear_ballscrew", "linear_roller_screw"):
        r = rows[f"optimized:{topo}"]
        assert r["l10_hours_common_duty"] >= 9_990, r
        assert r["all_constraints_met"] is True, r
    assert rows["optimized:qdd_planetary"]["all_constraints_met"] is True
    prs, bs = rows["optimized:linear_roller_screw"], rows["optimized:linear_ballscrew"]
    assert prs["l10_hours_common_duty"] > 5 * bs["l10_hours_common_duty"]
    assert prs["impact_350nm_safety_factor"] > bs["impact_350nm_safety_factor"] >= 2.0
    # The catalogue-anchored 9:1 QDD reference violates the impact requirement (motivates the optimizer).
    assert rows["reference:qdd_planetary"]["impact_350nm_safety_factor"] < 1.0


def test_monte_carlo_reproducibility_and_quantile_ordering():
    """Deterministic seeding, p05 <= p50 <= p95, and cheapest probabilities summing to 100%."""
    norm = _norm()
    b1, r1, m1 = run_monte_carlo(norm, n_draws=60, seed=123, region="US")
    b2, r2, m2 = run_monte_carlo(norm, n_draws=60, seed=123, region="US")
    assert b1 == b2 and r1 == r2 and m1 == m2, "Monte Carlo must be reproducible with a fixed seed"
    assert m1["n_perturbed_parameters"] >= 200
    for row in b1:
        assert row["p05_usd"] <= row["p25_usd"] <= row["p50_median_usd"] <= row["p75_usd"] <= row["p95_usd"]
    for row in r1:
        p_sum = sum(row[f"p_cheapest_{s}_pct"] for s in ("RH", "BS", "PRS", "QDD"))
        assert abs(p_sum - 100.0) < 0.15, f"Cheapest probabilities must sum to 100%, got {p_sum}"


def test_sobol_indices_are_bounded_and_total_exceeds_first_order():
    """Grouped Jansen estimators: S_T within [0, 1] (+ noise) and S_T >= S_1 - noise for every group/output."""
    rows, meta = run_sobol_grouped(_norm(), n_base=48, seed=3, volumes=(10_000,))
    assert meta["n_groups"] >= 10
    for r in rows:
        assert -0.15 <= r["total_order_ST"] <= 1.15, r
        assert r["total_order_ST"] >= r["first_order_S"] - 0.25, r


def test_scenario_monotonicity_invariants():
    """Learning-rate, magnet-price and regional scenario orderings."""
    rows = run_scenario_cases(_norm())
    idx = {(r["scenario_name"], r["topology"], r["annual_volume"]): r["total_excl_brake_usd"] for r in rows}
    for topo in TOPOLOGIES:
        for v in (10_000, 100_000, 1_000_000):
            assert idx[("Wright_b_0.80_Aggressive", topo, v)] <= idx[("Wright_b_0.85_Baseline", topo, v)] <= idx[("Wright_b_0.90_Conservative", topo, v)]
        assert idx[("NdFeB_85_USD_kg_Low", topo, 1_000_000)] < idx[("NdFeB_145_USD_kg_Baseline", topo, 1_000_000)] < idx[("NdFeB_230_USD_kg_Shock", topo, 1_000_000)]
        for v in (100, 10_000, 1_000_000):
            assert idx[("China_Coastal_Tier1", topo, v)] < idx[("US_Primary", topo, v)]
    # The large-gap QDD motor carries more NdFeB than the frameless strain-wave motor.
    qdd_swing = idx[("NdFeB_230_USD_kg_Shock", "qdd_planetary", 1_000_000)] - idx[("NdFeB_85_USD_kg_Low", "qdd_planetary", 1_000_000)]
    rh_swing = idx[("NdFeB_230_USD_kg_Shock", "rotary_harmonic", 1_000_000)] - idx[("NdFeB_85_USD_kg_Low", "rotary_harmonic", 1_000_000)]
    assert qdd_swing > rh_swing


def test_tornado_bounds_bracket_nominal():
    """Tornado min <= nominal <= max for every topology, volume and driver."""
    rows = run_tornado_analysis(_norm(), region="US")
    assert len(rows) == len(TOPOLOGIES) * 3 * len(TORNADO_DRIVERS)
    for r in rows:
        assert r["min_usd"] <= r["nominal_usd"] + 0.02
        assert r["max_usd"] >= r["nominal_usd"] - 0.02
        assert r["swing_usd"] >= 0.0


def test_structural_tree_and_breakevens_are_consistent():
    """Full factorial tree, winner shares summing to 100%, and break-even prices on the correct side of baseline."""
    s = json.loads((RESULTS_DIR / "structural_scenarios_summary.json").read_text(encoding="utf-8"))
    f = s["factors"]
    n_full = 1
    for levels in f.values():
        n_full *= len(levels)
    # With thin-section bearings at every joint the QDD output-bearing choice is redundant; those combinations are dropped.
    n_redundant = n_full // (len(f["joint_bearing"]) * len(f["qdd_output"])) * (len(f["qdd_output"]) - 1)
    assert s["tree_summary"]["n_combinations"] == n_full - n_redundant
    for v, shares in s["tree_summary"]["winner_share_pct"].items():
        assert abs(sum(shares.values()) - 100.0) < 0.6, (v, shares)
    for be in s["price_breakevens"]:
        if be.get("breakeven_price_usd") is None:
            continue
        if be["baseline_satisfied"]:
            assert be["breakeven_price_usd"] >= be["baseline_item_price_usd"] - 0.01, be
        else:
            assert be["breakeven_price_usd"] <= be["baseline_item_price_usd"] + 0.01, be


def test_cost_levers_and_make_vs_buy():
    """Design levers never raise cost; make-vs-buy rows are internally consistent."""
    from src.cost_levers import run_cost_levers
    s = run_cost_levers(write_outputs=False)
    for r in s["levers"]:
        if r["lever"] == "baseline" or "china" in r["lever"]:
            continue
        for t in ("RH", "BS", "QDD"):
            assert r[f"saving_{t}_pct"] >= -0.01, r
    for r in s["make_vs_buy"]:
        parts = r["make_rings_usd"] + r["make_rolling_elements_usd"] + r["make_assembly_usd"]
        assert abs(parts - r["make_total_usd"]) < 0.05, r
        assert r["decision"] == ("make" if r["make_total_usd"] < r["buy_price_usd"] else "buy"), r
