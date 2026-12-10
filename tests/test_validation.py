"""Unit tests for Phase 5 Markup Model, Out-of-Sample Validation, and Volume Penalty Decomposition."""
import yaml

from src.cost_model import CONFIG_DIR
from src.validation import run_phase5_validation


def test_markup_model_reconciles_to_public_filings():
    """Verify FY2025 mean GAAP COGS-to-revenue multiplier matches exact audited gross margins."""
    mv = yaml.safe_load((CONFIG_DIR / "markup_and_validation.yaml").read_text(encoding="utf-8"))
    filings = mv["public_financial_filings"]
    gms_25 = [
        filings["harmonic_drive_systems_fy25"]["gross_margin"]["value"],
        filings["thk_fy25"]["gross_margin"]["value"],
        filings["hiwin_fy25"]["gross_margin"]["value"],
        filings["leaderdrive_fy25"]["gross_margin"]["value"],
    ]
    mean_gm = sum(gms_25) / len(gms_25)
    expected_m_gaap = 1.0 / (1.0 - mean_gm)
    mk = mv["markup_model"]
    assert abs(mk["oem_gaap_cogs_to_price_fy25_mean"]["value"] - expected_m_gaap) < 1e-4

    expected_direct = mk["factory_overhead_to_gaap_cogs"]["value"] * mk["oem_gaap_cogs_to_price_fy25_mean"]["value"]
    assert abs(mk["oem_direct_markup_on_pbcm"]["value"] - expected_direct) < 1e-4

    expected_retail = expected_direct * mk["distributor_channel_markup"]["value"]
    assert abs(mk["retail_distributor_markup_on_pbcm"]["value"] - expected_retail) < 1e-4


def test_calibration_and_validation_are_strictly_disjoint():
    """Verify zero product overlap between calibration and independent validation benchmarks."""
    s = run_phase5_validation(write_outputs=False)
    cal_ids = {r["benchmark_id"] for r in s["benchmarks"] if r["split"] == "calibration"}
    val_ids = {r["benchmark_id"] for r in s["benchmarks"] if r["split"] == "validation"}
    assert len(cal_ids) >= 2
    assert len(val_ids) >= 6
    assert cal_ids.isdisjoint(val_ids), "Calibration and validation sets must be strictly disjoint!"

    # All 4 topologies must be represented in the independent out-of-sample validation set
    val_topos = {r["topology"] for r in s["benchmarks"] if r["split"] == "validation"}
    assert val_topos == {"rotary_harmonic", "linear_ballscrew", "linear_roller_screw", "qdd_planetary"}

    # Every out-of-sample validation benchmark should land inside its predicted volume+markup uncertainty envelope
    hits = sum(1 for r in s["benchmarks"] if r["split"] == "validation" and r["within_uncertainty_envelope"])
    assert hits == len(val_ids), f"Expected all {len(val_ids)} validation benchmarks in envelope, got {hits}"


def test_volume_penalty_attribution_is_order_independent_and_bounded():
    """Shapley shares sum to 100%, lie between the two sequential orders, and the log share is in [0, 100]."""
    s = run_phase5_validation(write_outputs=False)
    for row in s["volume_penalty_decomposition"]:
        ret_sum = (
            row["retail_volume_share_shapley_pct"]
            + row["retail_oem_markup_share_shapley_pct"]
            + row["retail_dist_markup_share_shapley_pct"]
        )
        assert abs(ret_sum - 100.0) < 0.1, f"Retail Shapley shares != 100%: {ret_sum}"
        for gate in ("oem", "retail"):
            lo = min(row[f"{gate}_volume_share_volume_first_pct"], row[f"{gate}_volume_share_markup_first_pct"])
            hi = max(row[f"{gate}_volume_share_volume_first_pct"], row[f"{gate}_volume_share_markup_first_pct"])
            assert lo - 0.1 <= row[f"{gate}_volume_share_shapley_pct"] <= hi + 0.1, row
            assert 0.0 <= row[f"{gate}_volume_share_log_pct"] <= 100.0
        assert abs(row["gap_retail_usd"] - (row["p_retail_dist_v100_usd"] - row["c_mfg_v1m_usd"])) < 0.05


def test_fitted_catalogue_volume_reduces_error_and_loo_is_reported():
    """A-priori errors are reported first; the fitted common volume lowers in-sample error; LOO error is reported."""
    s = run_phase5_validation(write_outputs=False)
    ap = s["a_priori_errors_at_stated_volumes"]
    assert ap["all_benchmarks"]["n"] == 9 and ap["independent"]["n"] == 7
    fv = s["fitted_catalog_volume"]["independent"]
    assert fv["in_sample"]["mape_pct"] < ap["independent"]["mape_pct"]
    assert fv["leave_one_out"]["mape_pct"] >= fv["in_sample"]["mape_pct"] - 1e-6
    assert 50 <= fv["v_hat_yr"] <= 5_000


def test_shopfloor_xometry_cnc_matches_within_5_percent():
    """Verify frozen PBCM CNC 7075-T6 housing matches direct Xometry USA quote Q06-1812-1879 within 5%."""
    s = run_phase5_validation(write_outputs=False)
    shop = {r["shop_id"]: r for r in s["shopfloor_validation"]}
    assert len(shop) == 4
    assert abs(shop["SHOP_CNC_HOUSING_US_Q100"]["signed_error_pct"]) < 5.0

