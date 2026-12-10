# Phase 9 Pre-Submission Audit Report

**Date:** 2026-12-09  
**Target Journal:** *Mechatronics* (Elsevier, Q1/Q2, `elsarticle` preprint format, `$0` subscription track)  
**Repository:** `humanoid-actuator-cost/`  
**Overall Audit Verdict:** **PASS** (100% of defects discovered during audit resolved and re-verified)

---

## 1. Clean-Clone End-to-End Reproducibility Audit

- **Procedure:** Copied only tracked source inputs (`specs/`, `config/`, `src/`, `tests/`, `docs/`, `datasheets/`, `literature_pdfs/`, `cad_benchmarks/`, `paper/manuscript.tex`, `paper/references.bib`, `run_all.sh`, `README.md`) into a sterile directory with **no** pre-existing `results/`, `figures/`, `paper/tables/`, `paper/generated_macros.tex`, `paper/supplementary_material.tex`, `paper/manuscript.md`, or `paper/*.pdf`. Executed `bash run_all.sh`.
- **Result:** **PASS**
  - All 7 pipeline stages completed with exit code `0`.
  - Byte-for-byte `diff -rq` confirmed **100% identical** outputs across `results/` (all CSV/JSON tables), `paper/tables/` (`tab1`–`tab6`), `paper/generated_macros.tex`, `paper/supplementary_material.tex`, and `paper/manuscript.md`.
  - All **28/28** automated `pytest` assertions passed in both the working repo and sterile clean clone.
  - All **21** figure outputs (7 figures × PDF/SVG/300-DPI PNG) regenerated cleanly.

---

## 2. MacTeX (`elsarticle`) PDF Compilation & Visual Layout Audit

- **Toolchain:** MacTeX / TeX Live 2026 (`/Library/TeX/texbin/pdflatex`, `bibtex`).
- **Outputs:**
  - `paper/manuscript.pdf`: **21 pages**, 774 KB, exit code `0`, **0 LaTeX errors**, **0 undefined references**, **0 undefined citations**.
  - `paper/supplementary_material.pdf`: **16 pages**, 320 KB, exit code `0`, **0 LaTeX errors**, **0 table alignment overflows** across S1 (39 sources), S2 (48 scaling checks), S3 (Fig. S1), and S4 (399 assumptions).
- **Defects Caught & Fixed During Visual PDF Inspection:**
  1. Missing `\usepackage{amssymb}` and `≈` escape in `supplementary_material.tex` caused pass-1 failure on `\varnothing` and Unicode `≈` → fixed in `src/build_paper_tables.py` (`amsmath,amssymb`, extended `tex_esc`).
  2. Wide tables (`tab1`–`tab6`) and Eq. (6) overflowed Elsevier text width (`42–109 pt`) and bibliography URLs overflowed (`175 pt`) → fixed via `\resizebox{\textwidth}{!}{...}`, two-line `aligned` Eq. (6), `\usepackage{xurl,microtype}`, and `\allowbreak` wrapping in Table S4.
  3. Unescaped LaTeX non-breaking tildes `~` in prose (`(~1.70--1.75 m` and `~$120--$170`) rendered as blank spaces → replaced with `$\approx$`.
  4. Table 5 channel abbreviation `oem_direct[:4]` printed `oem_` → mapped cleanly to `OEM` / `dist` / `shop`.
  5. Table S2 (`results/scaling_validation.csv`) rounded `THK SBN` `shaft_inertia_kg_m2_mm` (`~5e-8 kg·m²/mm`) to `0.0` via `round(val, 6)` → fixed in `src/normalization.py` to preserve 4 significant digits for small values (`< 1e-3`).
  6. Minor typography/grammar fixes: `"an 7.70x"` → `"a 7.70x"`, straight quotes → LaTeX `` ``...'' ``, `Muttathil Gopanunni` → official MDPI citation surname `Gopanunni` (`muttathil2025rmact`), BibTeX title braces `{Berkeley Humanoid Lite}` / `{3D}-printed`, and spacing before `[Abstract only]` in `rico2026mechatronics`.

---

## 3. Number-to-Script Traceability Audit (Ground Rule 6)

- **Script:** `src/audit_presubmission.py`
- **Coverage:**
  - **88** quantitative prose values generated programmatically via `paper/generated_macros.tex` (`\input{generated_macros.tex}`).
  - **6** full results/validation/scenario tables generated programmatically (`paper/tables/tab1..tab6.tex`).
  - **64** additional inline numeric ranges, ratios, deltas, and physical checks in `paper/manuscript.tex` verified directly against `results/*.csv`, `results/*.json`, and `specs/*.yaml`.
- **Defects Caught & Fixed by Automated Audit (5 real discrepancies):**
  1. **Sec. 5.2 & Sec. 8 (`V = 10,000` reduction share):** Prose originally stated "78–79% of total reduction" (actually the drop relative to $C(100)$: `76.8–78.5%`); corrected to state both precisely: costs fall **77%–79%** relative to $V=100$, capturing **88%–89%** (`88.2%–89.0%`) of the total $V=100 \to 10^6$ dollar reduction, with **$123–$173/unit** remaining from $10^4 \to 10^6$/yr.
  2. **Sec. 5.2 & Sec. 8 (Assembly/EOL & Stator switch-overs):** Stale pre-COTS-upgrade values `2,786–7,921/yr` and `2,977/yr` updated to exact script outputs **`2,758–7,857/yr`** and **`2,976/yr`** (matching Table 3 verbatim).
  3. **Sec. 5.3 & Sec. 6 (Bucket share bounds):** Updated low-volume laminations/EM share `12%–17%` → **`11%–17%`** (`11.12%–16.77%`), PRS 1M scrap `4.6%` → **`4.7%`** (`4.67%`), and low-volume molded/additive cap `<2.3%` → **`<2.6%`** (`2.52%` max for ball screw).
  4. **Sec. 6 (`V_implied` validation range):** Stale pre-upgrade `73–579/yr` updated to exact **`89–593/yr`** (matching Table 5 verbatim).
  5. **Sec. 7.2 (NdFeB supply shock delta):** Prose originally attributed the full `$85→$230/kg` tornado swing (`+$26.16` QDD / `+$10.94` harmonic) to the `$230/kg` shock alone; corrected to distinguish the **`+$15.34` QDD / `+$6.41` harmonic** delta above the `$145/kg` baseline from the full `$85–$230/kg` swing (`$26.16` / `$10.94`), reconciling identically with Table 6 (`$173.83 + $15.34 = $189.17`; `$179.89 + $6.41 = $186.30`).
- **Post-Fix Result:** **64/64 PASS (0 failures)**.

---

## 4. Reference & Citation Integrity Audit (Ground Rule 3)

- **Scope:** All **25** BibTeX entries in `paper/references.bib` audited across every `\cite{...}` line in `paper/manuscript.tex`.
- **Archive & Textual Support Verification:**
  - **17/17** cited peer-reviewed full-text papers exist in `literature_pdfs/*.pdf` and were text-verified against every citing claim (including Qiao et al. 2026 53–55% BOM & 44 pp; Chi et al. 2025 Table III verbatim `$1,880+$1,632 = $3,512/$4,312 = 81.4%` US, `$1,563+$1,130 = $2,693/$3,236 = 83.2%` China, `0.75×` ratio; Semasinghe et al. 2025 1.75 m / 75 kg / 7075-T6; Gealy et al. 2019 0.30 W/°C passive; Hemsen et al. 2023 Table 12 & 150k/yr hairpin crossover; Nagy et al. 2013 & Farmer & Lafond 2016 Wright vs. Goddard; Wolf & Iskandar 2018; Gopanunni et al. 2025; Ficht & Behnke 2021; Kashiri et al. 2018; Kau et al. 2019; Grimminger et al. 2020; Yu et al. 2020; Chignoli et al. 2021; Zhu et al. 2025; Cuenca 1995).
  - **1/1** paywalled abstract-only citation (`rico2026mechatronics`, *Mechatronics* 2026) is explicitly tagged `(abstract only)` in prose AND `[Abstract only]` in `paper/references.bib`.
  - **5/5** commercial catalog families exist as local archived PDFs in `datasheets/` (`hd_shg_shf_component_catalog.pdf`, `kollmorgen_tbm2g_guide.pdf`, `thk_bnk.pdf`, `thk_sbn.pdf`, `rollvis_rv.pdf`, `cubemars_ak_manual.pdf`).
  - **2/2** government/financial filing bundles (`bls_eia_2026`, `filings_2025`) trace directly to verified `specs/sources.csv` entries `S14–S15` and `S19–S22`.
  - **Result:** **25/25 PASS (0 unverified or unsupported citations)**.

---

## 5. ASSUMED Parameter Coverage Reconciliation (Ground Rule 2)

- **Logged `ASSUMED` entries (`docs/assumptions_log.md`):** **399** total:
  - Phase 2 (baseline internal sub-part mass splits & efficiency/inertia bounds): **54**
  - Phase 3 (common knee requirement specifications): **9**
  - Phase 4 (PBCM equipment, material, route, tooling, COTS, and learning parameters): **325**
  - Phase 5 (markup boundary & commercial benchmark SKU volumes): **11**
- **Supplementary Material Table S4 (`paper/supplementary_material.tex`):** **399/399** entries present (**0 missing**).
- **Phase 6 Monte Carlo (`src/uncertainty.py`):** Perturbs **315** PBCM/COTS/regional parameters (all active US PBCM + COTS + sourced US BLS/EIA uncertainty parameters); the remaining logged entries correspond to locked Phase 3 joint requirements (9), Phase 5 validation-only SKU assumptions (11, propagated via validation envelopes), China-only regional rates (14, evaluated via China scenario), and Phase 2 baseline mass splits (54, bounded by verified catalog total masses).

---

## 6. Minor Non-Blocking Items for User Before Journal Portal Upload

1. **Corresponding author email & ORCID:** Add corresponding author email (`\ead{...}`) and optional ORCIDs to `paper/manuscript.tex` frontmatter prior to uploading to Elsevier Editorial Manager.
2. **Public repository URL / Zenodo DOI:** Replace the repository path placeholder in *Data and Code Availability* (`humanoid-actuator-cost/`) with your public GitHub URL and Zenodo archive DOI once published.
3. **Two harmless BibTeX `empty pages` notices:** `chi2025berkeley` (RSS 2025 online proceedings, DOI `10.15607/RSS.2025.XXI.062`) and `zhu2025cycloidal` (ICRA 2025, DOI `10.1109/ICRA55743.2025.11127436`) lack printed page ranges on the archived PDFs; left blank intentionally per Ground Rule 1 (never invent page numbers).
4. **Elsevier Editorial Manager file split:** Upload `paper/manuscript.pdf` (or LaTeX source bundle + `figures/*.pdf`), separate `Highlights` file (all 5 bullets verified ≤ 85 characters), `paper/supplementary_material.pdf` as e-component, and a brief cover letter to *Mechatronics*.
