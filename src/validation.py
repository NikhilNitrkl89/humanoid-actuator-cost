"""Price benchmarks, markup model, and order-independent volume/markup decomposition.

- Benchmarks are priced with the unchanged PBCM engine (src/cost_model.py); no cost parameter is fitted.
- Prices are compared at the a-priori (stated) SKU volumes first. The only fitted quantity is one common
  catalog SKU volume V_hat (geometric bias zeroed in log space); its out-of-sample error is reported by
  leave-one-out cross-validation.
- Benchmarks are tagged by evidence tier (primary = exact list price; indicative = secondary range) and by
  relation to the model (bom_anchor = product that defined a reference BOM; independent otherwise).
- The gap between a low-volume price and the high-volume manufacturing cost is split into volume and
  markup contributions with order-independent (Shapley and log-ratio) decompositions.
"""
from __future__ import annotations

import copy
import math

import csv
import json
from pathlib import Path
from typing import Any

import yaml

from src.cost_model import (
    BUCKETS,
    CONFIG_DIR,
    REPO_ROOT,
    RESULTS_DIR,
    evaluate_actuator_bom,
    evaluate_cots_item,
    evaluate_custom_route,
    load_configs,
    val,
)

SPECS_DIR = REPO_ROOT / "specs"


def load_spec_bom(spec_filename: str, mass_scale: float = 1.0, part_filter: set[str] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Build a BOM dict compatible with evaluate_actuator_bom() from a Phase 2 spec YAML."""
    spec = yaml.safe_load((SPECS_DIR / spec_filename).read_text(encoding="utf-8"))
    out: dict[str, list[dict[str, Any]]] = {b: [] for b in BUCKETS}
    for b in BUCKETS:
        for p in spec["bom"][b]:
            if part_filter is not None and p["part_id"] not in part_filter:
                continue
            m = float(p["mass_kg"]["value"]) * mass_scale
            out[b].append(
                {
                    "part_id": p["part_id"],
                    "name": p["name"],
                    "baseline_mass_kg": float(p["mass_kg"]["value"]),
                    "normalized_mass_kg": m,
                }
            )
    return out


def build_benchmark_bom(
    entry: dict[str, Any],
    normalized_data: dict[str, Any],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any] | None, float]:
    """Return (bom_dict, part_map_override, assembly_fraction) for a calibration/validation product."""
    scope = entry["scope"]

    if scope == "full_module_no_brake":
        # Unscaled CubeMars AK10-9 V2.0 (0.960 kg, single 14-bit encoder, 1.0x MOSFETs, thin-section 6812 bearing)
        bom = load_spec_bom("qdd_planetary.yaml", mass_scale=1.0)
        override = {
            "qdd_output_bearing": {
                "kind": "cots",
                "items": [{"cots_key": "bearing_thin_section_pair", "qty_mult": 0.75}],
            },
            "qdd_foc_pcb_bom": {
                "kind": "cots",
                "items": [
                    {"cots_key": "foc_mosfets_12x", "qty_mult": 1.0},
                    {"cots_key": "foc_gate_driver_and_mcu", "qty_mult": 1.0},
                    {"cots_key": "foc_pcb_fab_passives_connectors", "qty_mult": 1.0},
                    {"cots_key": "encoder_motor_14bit_magnetic", "qty_mult": 1.0},
                ],
            },
        }
        return bom, override, 1.0

    if scope in {"scaled_qdd_module_0605kg", "scaled_qdd_module_0485kg"}:
        ms = float(entry["mass_scale_vs_ak10_9"])
        bom = load_spec_bom("qdd_planetary.yaml", mass_scale=ms)
        override = {
            "qdd_output_bearing": {
                "kind": "cots",
                "items": [{"cots_key": "bearing_thin_section_pair", "qty_mult": 0.65}],
            },
            "qdd_foc_pcb_bom": {
                "kind": "cots",
                "items": [
                    {"cots_key": "foc_mosfets_12x", "qty_mult": 0.75},
                    {"cots_key": "foc_gate_driver_and_mcu", "qty_mult": 1.0},
                    {"cots_key": "foc_pcb_fab_passives_connectors", "qty_mult": 0.90},
                    {"cots_key": "encoder_motor_14bit_magnetic", "qty_mult": 1.0},
                ],
            },
        }
        return bom, override, 1.0

    if scope == "ball_screw_subassembly":
        # THK BNK2010-2.5RRG0+499LC5Y: shaft (499 mm catalog length -> 0.499 m * 1.81 kg/m = 0.903 kg) + nut + balls
        bom = load_spec_bom(
            "linear_ballscrew.yaml",
            mass_scale=1.0,
            part_filter={"lin_ball_screw_shaft", "lin_ball_screw_nut_body", "lin_precision_balls_return_pipe"},
        )
        for p in bom["precision_machined"]:
            if p["part_id"] == "lin_ball_screw_shaft":
                p["normalized_mass_kg"] = 0.499 * 1.81  # S05 p. 2 shaft mass 1.81 kg/m * 499 mm catalog length
        return bom, None, 0.35

    if scope == "bss2010_250mm_subassembly":
        # MISUMI BSS2010-250 C5: 250 mm shaft (0.250 m * 1.81 kg/m = 0.4525 kg) + nut + balls
        bom = load_spec_bom(
            "linear_ballscrew.yaml",
            mass_scale=1.0,
            part_filter={"lin_ball_screw_shaft", "lin_ball_screw_nut_body", "lin_precision_balls_return_pipe"},
        )
        for p in bom["precision_machined"]:
            if p["part_id"] == "lin_ball_screw_shaft":
                p["normalized_mass_kg"] = 0.250 * 1.81
        return bom, None, 0.35

    if scope == "harmonic_component_set":
        # Unscaled Harmonic Drive SHG-25-100-2A 3-piece component set (0.480 kg)
        bom = load_spec_bom(
            "rotary_harmonic.yaml",
            mass_scale=1.0,
            part_filter={"rh_flexspline", "rh_circular_spline", "rh_wave_generator_plug", "rh_wg_elliptical_bearing"},
        )
        return bom, None, 0.25

    ref = normalized_data.get("reference_actuators", normalized_data["actuators"])

    if scope == "normalized_full_module_no_brake":
        # Catalog-anchored reference design, actuator-level scope (no design-specific joint/brake/electrical adders)
        topo = entry["topology"]
        bom = copy.deepcopy(ref[topo]["scaled_bom"])
        bom.pop("cost_design", None)
        return bom, None, 1.0

    if scope == "prs_subassembly":
        # Reference Rollvis RV 18x10 PRS sub-assembly (shaft + nut/5 rollers + retainer cages)
        norm_bom = ref["linear_roller_screw"]["scaled_bom"]
        keep = {"prs_screw_shaft", "prs_nut_and_rollers", "prs_retainer_cages"}
        bom = {b: [p for p in norm_bom[b] if p["part_id"] in keep] for b in BUCKETS}
        return bom, None, 0.45

    raise ValueError(f"Unsupported benchmark scope: {scope}")


def evaluate_benchmark_item(
    entry: dict[str, Any],
    dataset_split: str,
    markup_cfg: dict[str, Any],
    normalized_data: dict[str, Any],
    configs_by_region: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate a single calibration or validation product through the frozen Phase 4 PBCM engine."""
    region = entry["mfg_region"]
    configs = configs_by_region[region]
    bom, override, asm_frac = build_benchmark_bom(entry, normalized_data)
    topo = entry["topology"]

    v_nom = val(entry["assumed_commercial_volume_yr"])
    v_lo = float(entry["assumed_commercial_volume_yr"]["low"])
    v_hi = float(entry["assumed_commercial_volume_yr"]["high"])

    def calc_should_cost(volume: float) -> float:
        r_full = evaluate_actuator_bom(topo, bom, volume, configs, part_map_override=override, include_assembly=True)
        if abs(asm_frac - 1.0) < 1e-9:
            return r_full["total_excl_brake_usd"]
        r_no_asm = evaluate_actuator_bom(topo, bom, volume, configs, part_map_override=override, include_assembly=False)
        asm_delta = r_full["total_excl_brake_usd"] - r_no_asm["total_excl_brake_usd"]
        return r_no_asm["total_excl_brake_usd"] + asm_frac * asm_delta

    sc_nom = calc_should_cost(v_nom)
    sc_v_lo = calc_should_cost(v_lo)  # lower volume -> higher cost
    sc_v_hi = calc_should_cost(v_hi)  # higher volume -> lower cost

    # Channel markup from audited financial filings
    foh = val(markup_cfg["factory_overhead_to_gaap_cogs"])
    foh_lo = float(markup_cfg["factory_overhead_to_gaap_cogs"]["low"])
    foh_hi = float(markup_cfg["factory_overhead_to_gaap_cogs"]["high"])

    m_gaap = val(markup_cfg["oem_gaap_cogs_to_price_fy25_mean"])
    # Audited GAAP multiplier range across the 8 company-years (1.364 HDS FY25 to 1.601 Leaderdrive FY24)
    m_gaap_lo, m_gaap_hi = 1.364, 1.601

    if entry["channel"] == "oem_direct":
        m_nom = foh * m_gaap
        m_lo = foh_lo * m_gaap_lo
        m_hi = foh_hi * m_gaap_hi
    elif entry["channel"] == "distributor_retail":
        dist = val(markup_cfg["distributor_channel_markup"])
        dist_lo = float(markup_cfg["distributor_channel_markup"]["low"])
        dist_hi = float(markup_cfg["distributor_channel_markup"]["high"])
        m_nom = foh * m_gaap * dist
        m_lo = foh_lo * m_gaap_lo * dist_lo
        m_hi = foh_hi * m_gaap_hi * dist_hi
    else:
        raise ValueError(f"Unknown channel: {entry['channel']}")

    pred_nom = sc_nom * m_nom
    pred_band_low = sc_v_hi * m_lo
    pred_band_high = sc_v_lo * m_hi

    # Uniform low-volume catalog SKU reference (V = 250/yr across all benchmarks, zero per-item tuning)
    sc_v1m = calc_should_cost(1_000_000.0)
    sc_v250 = calc_should_cost(250.0)
    pred_v250 = sc_v250 * m_nom

    obs_nom = val(entry["observed_price_usd"])
    obs_lo = float(entry["observed_low_usd"])
    obs_hi = float(entry["observed_high_usd"])

    # Solve exact implied annual SKU volume V_implied where frozen PBCM * filing markup == observed price
    import math as _math
    lo_v, hi_v = 20.0, 50_000.0
    for _ in range(40):
        mid_v = _math.sqrt(lo_v * hi_v)
        if calc_should_cost(mid_v) * m_nom > obs_nom:
            lo_v = mid_v
        else:
            hi_v = mid_v
    v_implied = _math.sqrt(lo_v * hi_v)

    signed_err_pct = (pred_nom - obs_nom) / obs_nom * 100.0
    abs_err_pct = abs(signed_err_pct)
    signed_err_v250_pct = (pred_v250 - obs_nom) / obs_nom * 100.0
    abs_err_v250_pct = abs(signed_err_v250_pct)
    # Check if predicted envelope overlaps observed price range
    envelope_overlaps = (pred_band_low <= obs_hi) and (pred_band_high >= obs_lo)

    # Predicted-price curve on a log-volume grid (used for the fitted-volume and leave-one-out analysis)
    grid = [10 ** (1.0 + 0.1 * k) for k in range(39)]  # 10 ... 63,000 /yr
    curve = [(gv, calc_should_cost(gv) * m_nom) for gv in grid]

    return {
        "split": dataset_split,
        "evidence_tier": entry.get("evidence_tier", "primary"),
        "relation_to_model": entry.get("relation_to_model", "independent"),
        "benchmark_id": entry["id"],
        "topology": topo,
        "product_name": entry["product_name"],
        "mfg_region": region,
        "channel": entry["channel"],
        "assumed_vol_yr": int(round(v_nom)),
        "vol_range_yr": f"{int(round(v_lo))}-{int(round(v_hi))}",
        "pbcm_should_cost_usd": round(sc_nom, 2),
        "markup_multiplier": round(m_nom, 3),
        "predicted_price_usd": round(pred_nom, 2),
        "predicted_band_low_usd": round(pred_band_low, 2),
        "predicted_band_high_usd": round(pred_band_high, 2),
        "observed_price_usd": round(obs_nom, 2),
        "observed_range_usd": f"${obs_lo:.2f}-${obs_hi:.2f}",
        "signed_error_pct": round(signed_err_pct, 2),
        "abs_error_pct": round(abs_err_pct, 2),
        "pred_at_uniform_v250_usd": round(pred_v250, 2),
        "signed_err_v250_pct": round(signed_err_v250_pct, 2),
        "abs_err_v250_pct": round(abs_err_v250_pct, 2),
        "v_implied_yr": int(round(v_implied)),
        "within_uncertainty_envelope": envelope_overlaps,
        "source_id": entry["observed_price_usd"]["source_id"],
        "_curve": curve,
        "_c_mfg_1m": sc_v1m,
    }


def _pred_at(curve: list[tuple[float, float]], v: float) -> float:
    """Log-log interpolation of a predicted-price curve."""
    if v <= curve[0][0]:
        return curve[0][1]
    for (v0, p0), (v1, p1) in zip(curve[:-1], curve[1:]):
        if v0 <= v <= v1:
            t = (math.log(v) - math.log(v0)) / (math.log(v1) - math.log(v0))
            return math.exp(math.log(p0) + t * (math.log(p1) - math.log(p0)))
    return curve[-1][1]


def fit_catalog_volume(rows: list[dict[str, Any]]) -> float:
    """Common SKU volume V_hat at which the mean log error of the given benchmarks is zero."""
    def mean_log_err(v: float) -> float:
        return sum(math.log(_pred_at(r["_curve"], v) / r["observed_price_usd"]) for r in rows) / len(rows)
    lo, hi = 10.0, 60000.0
    if mean_log_err(lo) < 0:
        return lo
    if mean_log_err(hi) > 0:
        return hi
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        if mean_log_err(mid) > 0:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


def error_stats(pred_obs: list[tuple[float, float]]) -> dict[str, float]:
    errs = [(p - o) / o * 100.0 for p, o in pred_obs]
    logs = [math.log(p / o) for p, o in pred_obs]
    n = len(errs)
    return {
        "n": n,
        "mape_pct": round(sum(abs(e) for e in errs) / n, 2),
        "mean_signed_error_pct": round(sum(errs) / n, 2),
        "geo_mean_pred_to_obs": round(math.exp(sum(logs) / n), 3),
        "rms_log_error": round(math.sqrt(sum(x * x for x in logs) / n), 3),
        "rms_log_error_as_factor": round(math.exp(math.sqrt(sum(x * x for x in logs) / n)), 3),
        "n_negative_errors": sum(1 for e in errs if e < 0),
    }


def fitted_volume_analysis(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
    """Fit V_hat on a benchmark set and report in-sample and leave-one-out (LOO) errors."""
    v_hat = fit_catalog_volume(rows)
    in_sample = error_stats([(_pred_at(r["_curve"], v_hat), r["observed_price_usd"]) for r in rows])
    loo_pairs, loo_rows = [], []
    for i, r in enumerate(rows):
        others = rows[:i] + rows[i + 1:]
        v_i = fit_catalog_volume(others)
        p_i = _pred_at(r["_curve"], v_i)
        loo_pairs.append((p_i, r["observed_price_usd"]))
        loo_rows.append({"benchmark_id": r["benchmark_id"], "v_hat_without_item": round(v_i, 0),
                         "loo_pred_usd": round(p_i, 2), "observed_usd": r["observed_price_usd"],
                         "loo_signed_error_pct": round((p_i / r["observed_price_usd"] - 1.0) * 100.0, 2)})
    return {"set": label, "n": len(rows), "v_hat_yr": round(v_hat, 0), "in_sample": in_sample,
            "leave_one_out": error_stats(loo_pairs), "loo_items": loo_rows}


def shapley_multiplicative(factors: dict[str, tuple[float, float]], base_value: float) -> dict[str, float]:
    """Exact Shapley attribution of f = base_value * prod(x_k) when each x_k moves from start to end value.

    factors: {name: (start_multiplier, end_multiplier)} relative to base_value.
    Returns the contribution of each factor to f(end) - f(start); contributions sum exactly to the total.
    """
    import itertools
    names = list(factors)
    n = len(names)
    phi = {k: 0.0 for k in names}

    def f(subset_end: set[str]) -> float:
        out = base_value
        for k in names:
            out *= factors[k][1] if k in subset_end else factors[k][0]
        return out

    for perm in itertools.permutations(names):
        on: set[str] = set()
        for k in perm:
            before = f(on)
            on = on | {k}
            phi[k] += f(on) - before
    return {k: v / math.factorial(n) for k, v in phi.items()}


def compute_volume_penalty_decomposition(
    cost_summary: dict[str, Any],
    markup_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """Split the low-volume price-to-scale gap into volume and markup contributions.

    Model: P = M * C_mfg(V). Gap(OEM) = M_direct C(100) - C(1M); Gap(retail) = M_retail C(100) - C(1M),
    with M_retail = M_direct * f_dist. Because P is a product, a sequential split depends on the order
    in which factors are switched; we therefore report (i) the exact two-/three-factor Shapley values
    (order-independent, sum to the gap), (ii) log-ratio shares ln(factor)/ln(total ratio), and (iii)
    both sequential orders, which bound the attribution. These are decompositions of MODEL outputs;
    see compute_observed_gap_decomposition() for the version anchored on observed prices.
    """
    m_direct = val(markup_cfg["oem_direct_markup_on_pbcm"])
    m_retail = val(markup_cfg["retail_distributor_markup_on_pbcm"])
    f_dist = m_retail / m_direct
    rows = []
    for topo, vmap in cost_summary["results_by_topology_volume"].items():
        for brake_mode, key in [("excl_brake", "total_excl_brake_usd"), ("incl_brake", "total_incl_brake_usd")]:
            c_100 = float(vmap["100"][key])
            c_10k = float(vmap["10000"][key])
            c_1m = float(vmap["1000000"][key])
            vp = c_100 / c_1m
            gap_oem = m_direct * c_100 - c_1m
            gap_ret = m_retail * c_100 - c_1m
            sh_oem = shapley_multiplicative({"volume": (1.0, vp), "oem_markup": (1.0, m_direct)}, c_1m)
            sh_ret = shapley_multiplicative({"volume": (1.0, vp), "oem_markup": (1.0, m_direct), "dist_markup": (1.0, f_dist)}, c_1m)
            ln_oem = math.log(m_direct * vp)
            ln_ret = math.log(m_retail * vp)
            rows.append({
                "topology": topo,
                "brake_mode": brake_mode,
                "c_mfg_v100_usd": round(c_100, 2),
                "c_mfg_v10k_usd": round(c_10k, 2),
                "c_mfg_v1m_usd": round(c_1m, 2),
                "vp_mfg_ratio_v100_to_v1m": round(vp, 3),
                "p_oem_direct_v100_usd": round(m_direct * c_100, 2),
                "p_retail_dist_v100_usd": round(m_retail * c_100, 2),
                "gap_oem_usd": round(gap_oem, 2),
                "gap_retail_usd": round(gap_ret, 2),
                "oem_volume_share_shapley_pct": round(100.0 * sh_oem["volume"] / gap_oem, 2),
                "oem_volume_share_log_pct": round(100.0 * math.log(vp) / ln_oem, 2),
                "oem_volume_share_volume_first_pct": round(100.0 * (c_100 - c_1m) / gap_oem, 2),
                "oem_volume_share_markup_first_pct": round(100.0 * m_direct * (c_100 - c_1m) / gap_oem, 2),
                "retail_volume_share_shapley_pct": round(100.0 * sh_ret["volume"] / gap_ret, 2),
                "retail_oem_markup_share_shapley_pct": round(100.0 * sh_ret["oem_markup"] / gap_ret, 2),
                "retail_dist_markup_share_shapley_pct": round(100.0 * sh_ret["dist_markup"] / gap_ret, 2),
                "retail_volume_share_log_pct": round(100.0 * math.log(vp) / ln_ret, 2),
                "retail_volume_share_volume_first_pct": round(100.0 * (c_100 - c_1m) / gap_ret, 2),
                "retail_volume_share_markup_first_pct": round(100.0 * m_retail * (c_100 - c_1m) / gap_ret, 2),
                "total_retail_to_v1m_mfg_ratio": round(m_retail * vp, 2),
                "total_oem_to_v1m_mfg_ratio": round(m_direct * vp, 2),
            })
    return rows


def compute_observed_gap_decomposition(benchmark_rows: list[dict[str, Any]], markup_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Observed-price version: ln(P_obs / C_mfg(1M)) = ln(volume ratio at stated V) + ln(markup) + residual.

    The residual is the model's a-priori log error; reporting it makes clear how much of an observed
    low-volume price the model explains through scale and through margins.
    """
    out = []
    for r in benchmark_rows:
        c_1m = r["_c_mfg_1m"]
        total = math.log(r["observed_price_usd"] / c_1m)
        vol = math.log(r["pbcm_should_cost_usd"] / c_1m)
        mk = math.log(r["markup_multiplier"])
        res = total - vol - mk
        out.append({
            "benchmark_id": r["benchmark_id"],
            "evidence_tier": r["evidence_tier"],
            "observed_usd": r["observed_price_usd"],
            "c_mfg_at_stated_volume_usd": r["pbcm_should_cost_usd"],
            "c_mfg_v1m_usd": round(c_1m, 2),
            "observed_to_v1m_ratio": round(math.exp(total), 2),
            "log_share_volume_pct": round(100.0 * vol / total, 1),
            "log_share_markup_pct": round(100.0 * mk / total, 1),
            "log_share_unexplained_pct": round(100.0 * res / total, 1),
        })
    return out


def run_phase5_validation(write_outputs: bool = True) -> dict[str, Any]:
    """Run complete Phase 5 markup, calibration, independent validation, and volume penalty analysis."""
    mv_cfg = yaml.safe_load((CONFIG_DIR / "markup_and_validation.yaml").read_text(encoding="utf-8"))
    normalized_data = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    cost_summary = json.loads((RESULTS_DIR / "cost_model_summary.json").read_text(encoding="utf-8"))

    configs_by_region = {
        "US": load_configs("US"),
        "CN": load_configs("CN"),
    }

    # 1. Public filings markup ledger
    filing_rows = []
    for key, f in mv_cfg["public_financial_filings"].items():
        gm = val(f["gross_margin"])
        filing_rows.append(
            {
                "filing_key": key,
                "company": f["company"],
                "fiscal_year": f["fiscal_year"],
                "gross_margin_pct": round(gm * 100.0, 2),
                "gaap_cogs_to_revenue_mult": round(1.0 / (1.0 - gm), 3),
                "sga_pct": round(val(f["sga_ratio"]) * 100.0, 2) if "sga_ratio" in f else "",
                "rd_pct": round(val(f["rd_ratio"]) * 100.0, 2) if "rd_ratio" in f else "",
                "op_margin_pct": round(val(f["op_margin"]) * 100.0, 2) if "op_margin" in f else "",
                "source_id": f["gross_margin"]["source_id"],
            }
        )

    # 2. Calibration & Independent Validation (strictly separated, frozen Phase 4 engine)
    markup_cfg = mv_cfg["markup_model"]
    benchmark_rows = []
    for split in ("calibration", "validation"):
        for entry in mv_cfg["benchmarks"][split]:
            benchmark_rows.append(
                evaluate_benchmark_item(entry, split, markup_cfg, normalized_data, configs_by_region)
            )

    cal_rows = [r for r in benchmark_rows if r["split"] == "calibration"]
    val_rows = [r for r in benchmark_rows if r["split"] == "validation"]
    primary = [r for r in benchmark_rows if r["evidence_tier"] == "primary"]
    indep = [r for r in benchmark_rows if r["relation_to_model"] == "independent"]
    indep_primary = [r for r in indep if r["evidence_tier"] == "primary"]

    def stated(rows):
        return error_stats([(r["predicted_price_usd"], r["observed_price_usd"]) for r in rows])

    a_priori = {
        "all_benchmarks": stated(benchmark_rows),
        "primary_tier": stated(primary),
        "indicative_tier": stated([r for r in benchmark_rows if r["evidence_tier"] == "indicative"]),
        "independent": stated(indep),
        "independent_primary": stated(indep_primary),
        "bom_anchor": stated([r for r in benchmark_rows if r["relation_to_model"] == "bom_anchor"]),
    }
    envelope = {
        "all_benchmarks": f"{sum(1 for r in benchmark_rows if r['within_uncertainty_envelope'])}/{len(benchmark_rows)}",
        "primary_tier": f"{sum(1 for r in primary if r['within_uncertainty_envelope'])}/{len(primary)}",
        "independent": f"{sum(1 for r in indep if r['within_uncertainty_envelope'])}/{len(indep)}",
    }
    fitted = {
        "all_benchmarks": fitted_volume_analysis(benchmark_rows, "all"),
        "primary_tier": fitted_volume_analysis(primary, "primary"),
        "independent": fitted_volume_analysis(indep, "independent"),
    }

    topo_val_errors: dict[str, dict[str, Any]] = {}
    for topo in ("rotary_harmonic", "linear_ballscrew", "linear_roller_screw", "qdd_planetary"):
        sub = [r for r in benchmark_rows if r["topology"] == topo]
        if sub:
            topo_val_errors[topo] = {**stated(sub), "benchmarks": [r["benchmark_id"] for r in sub]}

    vp_rows = compute_volume_penalty_decomposition(cost_summary, markup_cfg)
    obs_gap_rows = compute_observed_gap_decomposition(benchmark_rows, markup_cfg)

    shop_rows = evaluate_shopfloor_benchmarks(
        mv_cfg.get("shopfloor_process_benchmarks", []), markup_cfg, normalized_data, configs_by_region
    )

    public_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in benchmark_rows]
    summary = {
        "markup_multipliers": {
            "factory_overhead_to_gaap_cogs": val(markup_cfg["factory_overhead_to_gaap_cogs"]),
            "oem_gaap_cogs_to_price_fy25_mean": val(markup_cfg["oem_gaap_cogs_to_price_fy25_mean"]),
            "oem_direct_markup_on_pbcm": val(markup_cfg["oem_direct_markup_on_pbcm"]),
            "distributor_channel_markup": val(markup_cfg["distributor_channel_markup"]),
            "retail_distributor_markup_on_pbcm": val(markup_cfg["retail_distributor_markup_on_pbcm"]),
        },
        "a_priori_errors_at_stated_volumes": a_priori,
        "envelope_coverage": envelope,
        "fitted_catalog_volume": fitted,
        "error_by_topology_a_priori": topo_val_errors,
        # Legacy keys (kept for continuity with v1 outputs)
        "calibration_mape_pct": round(sum(r["abs_error_pct"] for r in cal_rows) / len(cal_rows), 2),
        "validation_mape_pct": round(sum(r["abs_error_pct"] for r in val_rows) / len(val_rows), 2),
        "validation_envelope_hits": f"{sum(1 for r in val_rows if r['within_uncertainty_envelope'])}/{len(val_rows)}",
        "benchmarks": public_rows,
        "shopfloor_validation": shop_rows,
        "volume_penalty_decomposition": vp_rows,
        "observed_gap_decomposition": obs_gap_rows,
    }
    benchmark_rows = public_rows

    if write_outputs:
        _write_csv(RESULTS_DIR / "markup_summary.csv", filing_rows)
        _write_csv(RESULTS_DIR / "validation_results.csv", benchmark_rows)
        _write_csv(RESULTS_DIR / "shopfloor_validation.csv", shop_rows)
        _write_csv(RESULTS_DIR / "volume_penalty_decomposition.csv", vp_rows)
        _write_csv(RESULTS_DIR / "observed_gap_decomposition.csv", obs_gap_rows)
        loo = []
        for k, fv in fitted.items():
            for it in fv["loo_items"]:
                loo.append({"fit_set": k, "v_hat_all_items": fv["v_hat_yr"], **it})
        _write_csv(RESULTS_DIR / "validation_loo.csv", loo)
        (RESULTS_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary


def evaluate_shopfloor_benchmarks(
    shop_entries: list[dict[str, Any]],
    markup_cfg: dict[str, Any],
    normalized_data: dict[str, Any],
    configs_by_region: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Cross-validate individual PBCM custom/COTS buckets against direct Xometry/JLCPCB quotes."""
    m_direct = val(markup_cfg["oem_direct_markup_on_pbcm"])
    rows = []
    for item in shop_entries:
        cfg = configs_by_region[item["mfg_region"]]
        v_eval = float(item["eval_volume_yr"])
        quoted = val(item["quoted_unit_usd"])
        if item["route_force"] == "cots_direct":
            c_res = evaluate_cots_item(item["part_id"], v_eval, cfg, qty_mult=1.0)
            sc = c_res["total_usd"]
            mult = 1.0
            pred = sc
        else:
            topo = item["topology"]
            pid = item["part_id"]
            part_spec = cfg["bom_map"]["topologies"][topo]["parts"][pid]
            # Look up normalized mass
            mass_kg = next(
                float(p["normalized_mass_kg"])
                for p in normalized_data.get("reference_actuators", normalized_data["actuators"])[topo]["scaled_bom"][item["bucket"]]
                if p["part_id"] == pid
            )
            route_cfg = cfg["processes"]["route_templates"][part_spec["route_template"]][item["route_force"]]
            res = evaluate_custom_route(
                route_cfg,
                part_spec["material"],
                mass_kg,
                float(part_spec["ref_mass_kg"]),
                int(part_spec.get("subpart_count", 1)),
                v_eval,
                cfg,
            )
            sc = res["total_usd"]
            mult = m_direct if item["channel"] == "oem_direct" else 1.0
            pred = sc * mult

        err_pct = (pred - quoted) / quoted * 100.0
        rows.append(
            {
                "shop_id": item["id"],
                "bucket": item["bucket"],
                "part_id": item["part_id"],
                "mfg_region": item["mfg_region"],
                "eval_vol_yr": int(round(v_eval)),
                "pbcm_should_cost_usd": round(sc, 2),
                "markup_mult": round(mult, 3),
                "predicted_price_usd": round(pred, 2),
                "quoted_unit_usd": round(quoted, 2),
                "quoted_range_usd": f"${float(item['quoted_low_usd']):.2f}-${float(item['quoted_high_usd']):.2f}",
                "signed_error_pct": round(err_pct, 2),
                "quote_ref": item["quote_ref"],
                "source_id": item["quote_source_id"],
            }
        )
    return rows


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    s = run_phase5_validation(write_outputs=True)
    print(json.dumps(s["a_priori_errors_at_stated_volumes"], indent=1))
    print(s["envelope_coverage"])
    for k, fv in s["fitted_catalog_volume"].items():
        print(k, "V_hat", fv["v_hat_yr"], "in", fv["in_sample"]["mape_pct"], "LOO", fv["leave_one_out"]["mape_pct"], fv["leave_one_out"]["rms_log_error_as_factor"])
    for r in s["benchmarks"]:
        print(f"{r['benchmark_id']:28s} {r['evidence_tier']:10s} {r['relation_to_model']:11s} pred {r['predicted_price_usd']:8.0f} obs {r['observed_price_usd']:8.0f} {r['signed_error_pct']:+6.1f}% env={r['within_uncertainty_envelope']}")
    for v in s["volume_penalty_decomposition"]:
        if v["brake_mode"] == "incl_brake":
            print(v["topology"], "VP", v["vp_mfg_ratio_v100_to_v1m"], "OEM vol share Shapley", v["oem_volume_share_shapley_pct"], "log", v["oem_volume_share_log_pct"],
                  "retail vol Shapley", v["retail_volume_share_shapley_pct"], "orders", v["retail_volume_share_volume_first_pct"], v["retail_volume_share_markup_first_pct"])
    for o in s["observed_gap_decomposition"]:
        print(o)
