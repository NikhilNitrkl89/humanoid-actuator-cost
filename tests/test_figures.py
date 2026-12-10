"""Smoke test verifying all Phase 7 publication figures exist as non-empty vector PDF/SVG + PNG."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIGURES_DIR = REPO_ROOT / "figures"

EXPECTED_STEMS = [
    "fig1_design_space",
    "fig2_cost_vs_volume",
    "fig3_cost_breakdown",
    "fig4_validation",
    "fig5_sobol",
    "fig6_structural_scenarios",
    "fig7_requirement_map",
    "fig8_levers_make_vs_buy",
    "figS1_tornado_v1m",
    "figS1b_tornado_v100",
    "figS2_scenarios",
]


def test_all_publication_figures_generated_as_vectors():
    for stem in EXPECTED_STEMS:
        for ext in ("pdf", "svg", "png"):
            p = FIGURES_DIR / f"{stem}.{ext}"
            assert p.exists(), f"Missing figure artifact: {p}"
            assert p.stat().st_size > 10_000, f"Suspiciously small figure file: {p} ({p.stat().st_size} bytes)"
