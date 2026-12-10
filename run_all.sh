#!/usr/bin/env bash
# One-command reproduction of every result, table, figure and PDF of the study.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export PATH="/Library/TeX/texbin:/opt/anaconda3/bin:/opt/homebrew/bin:$PATH"
UV_BIN="$(command -v uv)"
PY=(env PYTHONPATH=. "$UV_BIN" run --with pyyaml python)

echo "[1/12] Scaling-law validation and catalogue-anchored reference designs..."
"${PY[@]}" src/normalization.py

echo "[2/12] Constraint-based design optimization and requirement maps..."
"${PY[@]}" src/design_optimizer.py

echo "[3/12] Process-based cost model of the optimized designs..."
"${PY[@]}" src/cost_model.py

echo "[4/12] Validation (a-priori errors, fitted catalogue volume, leave-one-out, shop quotes, price attribution)..."
"${PY[@]}" src/validation.py

echo "[5/12] Durability check at the common duty..."
"${PY[@]}" src/durability_check.py

echo "[6/12] Monte Carlo (N=2,000), grouped Sobol indices, tornado and parametric scenarios..."
"${PY[@]}" src/uncertainty.py

echo "[7/12] Structural scenario tree, volume crossovers and break-even prices..."
"${PY[@]}" src/structural_scenarios.py

echo "[8/12] Cost levers and make-versus-buy..."
"${PY[@]}" src/cost_levers.py

echo "[9/12] Assumptions log..."
"${PY[@]}" src/build_assumptions_log.py

echo "[10/12] Figures (PDF, SVG, PNG)..."
PYTHONPATH=. "$UV_BIN" run --isolated --with matplotlib --with numpy python src/generate_all_figures.py

echo "[11/12] Macros, tables, supplement and Markdown mirror; compile PDFs; submission packages; audit..."
"${PY[@]}" src/build_paper_tables.py
if command -v pdflatex >/dev/null 2>&1 && command -v bibtex >/dev/null 2>&1; then
  (
    cd paper
    pdflatex -interaction=nonstopmode manuscript.tex >/dev/null
    bibtex manuscript >/dev/null
    pdflatex -interaction=nonstopmode manuscript.tex >/dev/null
    pdflatex -interaction=nonstopmode manuscript.tex >/dev/null
    pdflatex -interaction=nonstopmode supplementary_material.tex >/dev/null
    pdflatex -interaction=nonstopmode supplementary_material.tex >/dev/null
  )
  "${PY[@]}" src/build_submission_package.py
  "${PY[@]}" src/build_latexdiff.py
  # Journal of Engineering Design version (anonymised; needs ghostscript for the TIFF figures)
  env PYTHONPATH=. "$UV_BIN" run --with pyyaml --with pillow python src/build_jed_package.py
  "${PY[@]}" src/audit_presubmission.py
else
  echo "        pdflatex/bibtex not found: skipping PDF compile, audit and submission package."
fi

echo "[12/12] Test suite..."
PYTHONPATH=. "$UV_BIN" run --with pyyaml --with pytest pytest -q tests/

echo "=== Pipeline complete ==="
