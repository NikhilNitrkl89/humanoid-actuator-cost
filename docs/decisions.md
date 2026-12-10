# Decisions Log

All project scope, modeling, and publication decisions are logged chronologically with dates and rationales.

---

## 2026-12-09 — Phase 0 Lock (Scope, Journal, Region, Normalization, Authorship)

1. **Target Journal:**
   - **Primary:** *Robotics and Computer-Integrated Manufacturing* (RCIM, Elsevier) — Q1 robotics + manufacturing venue, high citation visibility, $0 publication/page charges under the traditional subscription track.
   - **Backup 1:** *Mechanism and Machine Theory* (MMT, Elsevier) — Q1 gears/screws/linkages venue, $0 publication/page charges under the subscription track.
   - **Backup 2:** *ASME Journal of Mechanical Design* (ASME/Wiley) — $0 subscription track within its 12-typeset-page limit (excess page charges apply above 12 pages).
   - **Exclusion:** Avoid gold-OA-only journals requiring mandatory APCs.
   - *Rationale:* User requires a reputable, widely recognized journal with strong odds of acceptance and high citation potential, with zero publication fees.

2. **Target Joint Class for Normalization:**
   - **Primary:** Full-size adult humanoid **knee pitch** joint.
   - Exact peak torque, continuous torque, maximum angular velocity, and range of motion (ROM) targets will be sourced from peer-reviewed biomechanical and humanoid locomotion literature in Phases 1–3 (Section 6's 353 N·m figure is treated as unverified until replaced or verified).
   - Optional secondary upper-body joint (e.g., shoulder/elbow) may be added as a Phase 6 sensitivity check.

3. **Manufacturing Region:**
   - **Primary Baseline:** **United States** (using public BLS OEWS occupational wages and US machine/facility cost rates).
   - **Regional Sensitivity (Phase 6):** **China** (Tier-1/coastal precision manufacturing hub) modeled via a swapped `config/` rate file to test whether topology rankings and crossover volumes survive regional wage/capex shifts without complicating the primary US baseline.

4. **Production Volume Grid & Learning Definition:**
   - Annual actuator production rates: `{100, 1_000, 10_000, 100_000, 1_000_000}` actuators/year (explicitly mapped to equivalent humanoid robot annual volumes at typical actuator counts per robot).
   - Equipment and tooling amortization horizon: **5 years** (configurable in `config/`).
   - **Anti-double-counting policy:** Custom manufactured parts use process-based cost modeling (PBCM) with explicit tooling amortization and computed process switch-over volumes (no superimposed Wright's law). COTS parts use published distributor price breaks where available, with Wright's law applied *only* beyond the published tier range using cumulative volume $N_{\text{cum}} = 5 \times V_{\text{annual}}$.

5. **Validation & Sourcing Boundary:**
   - **100% public sources** (manufacturer catalogs/datasheets, DigiKey/Mouser/Misumi/McMaster public price tiers, public teardowns, peer-reviewed papers, and public annual financial filings such as Harmonic Drive Systems, THK, HIWIN, and Leaderdrive for the cost-to-price markup model).
   - User is available to verify specific gated distributor/account prices if needed in Phases 2 or 5 (non-confidential public channels only).

6. **Authorship & AI-Use Disclosure:**
   - **Authors:**
     1. Nikhil Kumar — Independent Researcher, Sunnyvale, CA, USA
     2. Nilesh Kumar — Independent Researcher, San Jose, CA, USA
   - **AI Disclosure:** Comply with Elsevier's AI-assisted writing/coding disclosure policy in Phase 8; human authors review and take responsibility for all data, code, derivations, and references.

7. **Actuator Module System Boundary:**
   - Complete integrated joint module: frameless BLDC motor + transmission + output bearing(s) + housing + motor-side and joint-side encoders + integrated FOC motor driver PCB + holding brake (if required by topology/joint) + linear linkage/clevis/pins (for the linear topology).
   - Excludes robot-level battery, central compute, and inter-joint wiring harness.

8. **Data & Literature Access Policy:**
   - Prioritize open-access peer-reviewed papers, arXiv preprints, and public government/national-lab reports (DOE/OSTI/ORNL/Argonne) whose full texts can be downloaded and verified directly.
   - Any paywalled reference whose full text cannot be opened is explicitly tagged `ABSTRACT ONLY` in `docs/literature_matrix.csv` and flagged for user review.

---

## 2026-12-09 — Phase 1 Gate Approval & Phase 2 Authorization

- User approved Phase 1 deliverables (`docs/literature_matrix.csv`, `docs/gap_statement.md`) and authorized proceeding to **Phase 2 (Spec lock)**.
- Confirmed **US primary baseline + China regional sensitivity in Phase 6**.
- Confirmed no institutional access to optional paywalled full texts; study proceeds strictly with verified open-access full texts, manufacturer datasheets/catalogs, public distributor pricing, and public company filings.

---

## 2026-12-09 — Phase 2A Baseline Selections Locked

User approved all three recommended commercial baselines:
1. **Topology 1 (Rotary Harmonic):** **Harmonic Drive SHG-25-100** (component set 2A / housed unit 2UH reference) + **Kollmorgen TBM2G-08526** frameless BLDC (reserving ZeroErr eRob110I/90I for independent Phase 5 market-price validation).
2. **Topology 2 (Linear Ball Screw + Roller Screw Sensitivity):** **THK BNK2010-2.5 / SBN 2010** ball screw + **Kollmorgen TBM2G-08526** frameless BLDC, with **Rollvis Type RV (RV 18×5 / RV 20×5)** as the planetary roller screw sensitivity case (reserving HIWIN ball screws and Ewellix roller screws for cross-check / Phase 5 validation).
3. **Topology 3 (QDD):** **CubeMars AK10-9 V2.0 KV60** integrated planetary QDD module (reserving Unitree GO-M8010-6 / A1 for independent Phase 5 market-price validation).

---

## 2026-12-09 — Phase 2 Gate Approval & Phase 3 Normalization Parameters

- User approved Phase 2 specs (`specs/*.yaml`, `specs/sources.csv`) and authorized **Phase 3 (Normalization Model)**.
- Locked common adult humanoid knee-pitch requirement in `config/joint_requirements.yaml`: **250 N·m repeated peak torque**, **350 N·m momentary impact**, **90 N·m continuous thermal torque** (at $\Delta T_w \le 100\text{ °C}$ above $25\text{ °C}$ ambient), **12 rad/s max angular velocity**, **130° ROM** (full torque maintained across `[10°, 120°]` active flexion window).
- **Rotary Harmonic ratio selection:** Scaled baseline shifted from 100:1 to **50:1** (`SHG-25-50` catalog baseline from `S01` p. 8) because 100:1 at 12 rad/s requires 11,460 rpm input (exceeding Harmonic Drive speed limits), whereas 50:1 requires 5,730 rpm (within TBM2G 8,000 rpm and SHG-32 oil 7,000 rpm limit; standard grease limit 4,800 rpm = 10.1 rad/s noted explicitly).
- **Linear Planetary Roller Screw sensitivity:** Selected **Rollvis `RV 18×10`** (`S07` pp. 3–4, matched 10 mm lead) so the ball-screw vs. roller-screw comparison operates at identical speed (<5,000 rpm) and linkage kinematics.
- **QDD thermal calibration:** Updated `qdd_planetary.yaml` baseline $R_{th}$ to `3.33 °C/W` (`[1.5, 4.0]`) anchored directly to Gealy et al. (2019, `L07` p. 7) measured passive QDD thermal conductance (`0.30 W/°C`), which reproduces CubeMars `AK10-9` printed `18.0 N·m` continuous rating within 2%.

---

## 2026-12-09 — Phase 3 Gate Approval & Phase 4 Authorization

- User approved Phase 3 Normalization Model (`src/normalization.py`, `results/scaling_validation.csv`, `results/normalized_metrics.csv`) and authorized **Phase 4 (Cost Model)**.
- Confirmed recommendation to model the **electromagnetic holding brake as an explicit, itemized COTS add-on line item**, reporting total module should-cost both **excluding** and **including** the safety holding brake for transparent cross-topology and commercial benchmarking.

---

## 2026-12-09 — Phase 4 Gate Approval & Phase 5 Authorization

- User approved Phase 4 Process-Based Cost Model (`src/cost_model.py`, `config/*.yaml`, `results/cost_vs_volume.csv`, `results/cost_breakdown.csv`, `results/process_switchovers.csv`) without manual parameter tuning, locking the tight QDD–Harmonic convergence and brake-included crossover as authentic physics/PBCM outputs.
- Approved **Phase 5 (Calibration and Validation)** using 100% public financial filings (Harmonic Drive Systems Inc., THK Co., Ltd., HIWIN Technologies Corp., Leaderdrive) for the COGS-to-price markup boundary, keeping calibration anchors strictly separate from out-of-sample validation benchmarks across all four topologies.

---

## 2026-12-09 — Direct Account-Verified Distributor COTS Ingestion (`S17`, `S30`–`S32`)

- User pulled direct logged-in public distributor quotes from **MISUMI USA**, **McMaster-Carr**, and **RLS Webshop**, upgrading 4 critical COTS pricing curves from `ASSUMED` to `SOURCED` (removing all invented intermediate `qty 100 / 1,000` tiers so Wright's law extrapolates strictly beyond verified flat-tier endpoints):
  - `THK RB8016UUC0` (Size-32 crossed-roller bearing): `$296.29` flat Qty 1–11+ (`S17`; Size-25 `RB7013UUC0` = `$241.20`).
  - `THK RB11015UUC0` (Ø110 mm QDD crossed-roller bearing anchor): `$439.59` flat Qty 1–6+ (`S17`).
  - `McMaster-Carr 6680K36` (2× 7202-2RS sealed 40° angular-contact thrust bearing pair): `$289.18/pair` Qty 1 (`S30`).
  - `RLS AksIM-2` 19-bit hollow-shaft encoder complete set (`MB049DCC19BDNT00` `$218.58` + `MRA049AF025EMH00` `$171.74`): `$390.32/set` flat Qty 1–25 (`S31`).
  - Added account-verified `MISUMI BSS2010-250` C5 precision ground ball screw (`$765.79` Qty 1–37 → `$536.05` Qty 38+, `S32`) as a 7th out-of-sample Phase 5 validation benchmark.

---

## 2026-12-09 — Third-Party Shop-Floor Instant Quote Cross-Validation (`S33`–`S35`)

- User pulled instant third-party manufacturing quotes on mass-matched generic benchmark STEP files (`cad_benchmarks/`) and JLCPCB:
  - **Xometry Quote `Q06-1812-1879` (`S34`, CNC 7075-T6 Housing, `0.455 kg`):** USA Standard Qty 100 = `$123.68` (matches frozen US PBCM × OEM markup `$123.95` within `+0.2%`); Global Standard Qty 100 = `$70.02` (matches China PBCM × OEM markup); `±0.001"` precision bump = `+10.2%`; Die Casting A380 MOQ = `500` (matches endogenous `V* = 518/yr`).
  - **Xometry Quote `Q32-0609-5435` (`S33`, SLS PA12 Endcap, `25.8 g`):** Standard `$23.09` / Global `$7.82` at Qty 100 (documents conservative PBCM single-part SLS estimate vs. densely nested bureau powder beds; reported transparently without post-hoc tuning).
  - **JLCPCB Instant Bare PCB + Published Standard PCBA (`S35`, 6L 100×100 mm 2 oz ENIG):** Bare PCB `$10.56` (10), `$3.18` (100), `$2.24` (1,000) + published PCBA formula `$0.99/bd` @ 100, cross-checking our integrated FOC PCBA + passives + harness COTS tier.

---

## 2026-12-09 — Phase 5 Gate Approval & Phase 6 Authorization

- User approved Phase 5 Calibration, Out-of-Sample Validation (`29.73%` raw / `23.38%` uniform-`V=250` MAPE, `7/7` envelope hits), Shop-Floor Cross-Validation (`+0.20%` US CNC match vs. Xometry `Q06-1812-1879`), and Volume Penalty Decomposition.
- Authorized an **ISO 3408 / ISO 281 $L_{10}$ fatigue-life & 350 N·m landing-impact check** across topologies (using archived catalogs `S01`/`S05`/`S06`/`S07`) alongside **Phase 6: Uncertainty and Sensitivity Analysis** (`N = 2,000` Monte Carlo with triangular distributions over all `ASSUMED` + uncertain inputs, Tornado charts, 4 required scenario suites, and pairwise ranking-survival tests).

---

## 2026-12-09 — Phase 6 Gate Approval & Phase 7 Authorization

- User approved Phase 6 Uncertainty, Sensitivity & $L_{10}$ Durability Analysis (`N = 2,000` draws across 315 parameters, `23/23` tests passing; Linear Ball Screw #1 at `97.2%–100%`, PRS #4 at `100%`, QDD vs. Rotary Harmonic statistically tied mid-tier).
- Authorized **Phase 7: Publication-Grade Vector Figures** (`6` standalone scripts producing colorblind-safe Okabe-Ito PDF/SVG vector figures + 300-DPI PNG previews in `figures/`).

---

## 2026-12-09 — Phase 7 Gate Approval & Target Journal Lock (`Mechatronics`, Elsevier)

- User approved Phase 7 publication figures (`7` colorblind-safe vector figures, visually QA'd, `24/24` tests passing).
- Updated primary target journal from *RCIM* (`IF ~ 12.3`, high desk-reject risk for modeling-only papers) to ***Mechatronics* (Elsevier, Q1/Q2, `IF ~ 3.2`, `$0` subscription track, `elsarticle` template)** for stronger scope fit and higher first-round acceptance probability, keeping *CIRP JMST* and *MMT* as zero-reformat `elsarticle` backups.
- Authorized **Phase 8: Manuscript** with programmatic LaTeX tables/macros (`src/build_paper_tables.py`), full supplementary assumptions table & source ledger, and Elsevier AI-assistance disclosure.

---

## 2026-12-09 — Phase 8 Gate Approval & Phase 9 Pre-Submission Audit

- User approved Phase 8 *Mechatronics* (Elsevier) manuscript (`paper/manuscript.tex`, `paper/references.bib`, `paper/supplementary_material.tex`, `paper/manuscript.md`, `28/28` tests passing) and confirmed local **MacTeX** availability for full PDF compilation.
- Authorized **Phase 9: Pre-Submission Audit** (clean-clone regeneration test, full MacTeX PDF build & visual inspection, number-to-script traceability audit, sentence-by-sentence citation verification, and final `docs/presubmission_audit.md` report).












## 2026-12-09 — Phase 9 Pre-Submission Audit Completed & Passed
- Verified MacTeX (`TeX Live 2026`) compilation of both `paper/manuscript.pdf` (21 pages, 0 errors, 0 undefined refs/citations) and `paper/supplementary_material.pdf` (16 pages, 0 errors, 0 table alignment overflows).
- Executed sterile clean-clone end-to-end reproducibility test (`bash run_all.sh`): all 28/28 tests passed and all generated `results/`, `paper/tables/`, `paper/generated_macros.tex`, `paper/supplementary_material.tex`, and `paper/manuscript.md` matched byte-for-byte.
- Ran automated number-to-script traceability and citation audit (`src/audit_presubmission.py`): caught and fixed 5 real prose numeric drift/clarification issues, 1 small-float rounding display bug in `scaling_validation.csv`, and 5 LaTeX visual polish items; post-fix verification passed 64/64 numeric checks, 25/25 citation/archive checks, and 399/399 assumptions reconciliation. Full report logged in `docs/presubmission_audit.md`.

## 2026-12-10 — Corresponding Author Email & *Mechatronics* Submission Bundle Finalized
- Added corresponding author email (`nikhil.shahi58@gmail.com`) to `paper/manuscript.tex` and recompiled `paper/manuscript.pdf` cleanly.
- Built complete Elsevier Editorial Manager submission package in `submission_mechatronics/` and `submission_mechatronics.zip` (`manuscript.pdf`, `supplementary_material.pdf`, `latex_source_bundle.zip` flat-compiled and verified, `cover_letter.pdf`/`cover_letter.md`, `highlights.txt` all <= 85 chars, standalone PDF+PNG `figures/`, and `SUBMISSION_CHECKLIST.md`).

---

## 2026-12-10 — Revision after the independent review (`review/independent_review_2026-12-10.md`)

The first version is preserved in `review/baseline_v1/` (manuscript, supplement, PDF, full project snapshot). Changes, each motivated by a review item (M = major, m = minor):

1. **Designs selected by constraint-based optimization (M5, M6).** The catalogue-anchored reference designs violated the requirement (grease-lubricated 50:1 strain-wave above its input-speed limit; motor-scaled 9:1 QDD stage below the 250 N·m peak and 350 N·m impact). `src/design_optimizer.py` now enumerates discrete design variables, sizes continuous variables from the binding constraint, and selects the cheapest feasible design at 10,000/yr. Choosing per volume changes cost by less than 1%.
2. **Equal duty and life for every topology (M5).** One 10,000 h L10 at continuous torque and 2 rad/s mean joint speed; the ball screw is sized by it. QDD ratio capped at 10:1 by definition.
3. **Speed, voltage and design-dependent purchased parts (M6).** Brake rating from the backdriven continuous torque at the lowest ratio (safety factor 1.5); inverter MOSFET and board cost scale with the phase current required within 48 V; oil lubrication adds a seal kit.
4. **Central estimate = Monte Carlo median (M3).** 83% of priors are skewed low, so the all-modes point value sits at or below the 3rd percentile at high volume; it is still reported.
5. **Validation reported a priori first (M2).** Errors at stated SKU volumes first; then one common fitted catalogue volume with leave-one-out errors. Benchmarks labelled by evidence tier and by relation to the model (anchor or independent).
6. **Order-independent price-gap attribution (M1).** Shapley and log-ratio shares replace the volume-first sequential split. The v1 statement that markups outweigh scale at retail is withdrawn as an ordering artefact.
7. **Purchased-part curve reinterpreted (M7).** The extension beyond published tiers is a buyer's volume-discount curve with assumed floors, tested by Sobol indices, scenarios and an annual-quantity basis; the make-versus-buy analysis checks the bearing floors against a supplier should-price.
8. **Condition-based results (M4).** Grouped Sobol indices (13 groups, Jansen estimators), a 100-combination structural scenario tree, break-even prices and requirement maps replace a single ranking.
9. **Cost levers and make-versus-buy (improvement suggestions §5–6).** Encoder, brake, bearing and region levers evaluated on the optimized designs.
10. **Replication, literature and availability (M8, M9, M10).** Appendix A lists batch and shift schedules, shared-utilization rule, cycle-time clamps, end-of-line reject cost and all scaling exponents; Eq. (1) includes NdFeB derating; ten references added (Wensing, Seok, Katz, Kenneally, Lohmeier, Field, Boothroyd, Saltelli, Jansen, Shapley); availability statement points to a Zenodo DOI placeholder to be replaced on deposit.
11. **Minor items (5a–5k).** Abstract within 250 words; prose numbers from macros at two significant figures; internal labels (Phase N, frozen, Cal., Ground Rule) removed from manuscript and supplement; "indistinguishable under the assumed parameter priors" instead of "statistically tied"; machinist wage kept at the lower OEWS value because ±10% on all wages moves unit cost by at most ±1.3%; parameter counts explained; reference metadata checked against OpenAlex; Hemsen reviewer name corrected to Jonas Hemsen; AI declaration names Claude Code (Anthropic) as well as Google Antigravity; Mechatronics framing (ratio–brake–current–thermal coupling, control implications).
12. **Figures renumbered** in order of appearance (design space, cost vs. volume, breakdown, validation, Sobol, structural scenarios, requirement maps, levers). Superseded v1 figures and plotting scripts moved to `review/superseded_v1_figures/` and `review/superseded_v1_scripts/`.

---

## 2026-12-10 — *Journal of Engineering Design* package (`submission_jed/`)

Built for the Taylor & Francis *Journal of Engineering Design* as a Research Letter, following its Instructions for authors (updated 7 December 2026). Not submitted.

1. **One source for both versions.** `src/build_jed_package.py` copies Methods, Data and baselines, Results and the Appendix from `paper/manuscript.tex` into the generated `paper/manuscript_jed.tex`, converting numeric citations to author-date (natbib, `chicago.bst`; the journal applies Chicago author-date after acceptance). A test checks that these sections differ only in citations.
2. **Rewritten for an engineering-design audience** (`paper/jed/`). New title, abstract (≤200 words), keywords, Introduction and Related work framed as design-to-cost, and a Discussion with four lessons for design-to-cost practice. Eleven design and cost-estimation references were added, five of them from the journal; metadata checked on OpenAlex, full texts not read.
3. **Double-anonymous review.** Names, affiliations, e-mail, CRediT roles and the repository link are only on `title_page.pdf`. The manuscript, supplement, LaTeX source and code archive are scanned for identifying strings by the build script and the tests. The code archive for reviewers leaves out the third-party datasheets and literature, the typesetting scripts and the decisions log.
4. **Statements** required by the journal (funding, disclosure, generative AI with tool names, data availability) are in the manuscript and on the title page. The funding statement ("No funding was obtained for this work.") was confirmed by the authors on 2026-12-10; the AI tool versions are still to be filled in.
5. **Limits checked at build time:** 10,000 words including tables, references and captions (texcount); abstract 200 words; 2–5 keywords. Figures also delivered as 600-dpi TIFF.
6. **Submit to one journal at a time.** This package and `submission_mechatronics/` must not be submitted simultaneously.

---

## 2026-12-10 — Public repository and Zenodo archive

- Code, data and manuscript sources are public at https://github.com/NikhilNitrkl89/humanoid-actuator-cost (the authors' choice, made knowing that it weakens double-anonymous review at the *Journal of Engineering Design*). Third-party datasheets, literature PDFs and the generated submission packages are git-ignored.
- Licences: MIT for code and tests; CC BY 4.0 for configuration, specifications, results, figures and CAD benchmarks; manuscript sources and review notes shared but not licensed for redistribution (`LICENSE-DATA.md`).
- Release v1.0.0 is archived on Zenodo: version DOI 10.5281/zenodo.25072090, concept DOI 10.5281/zenodo.25072089 (all versions). The v1.0.0 archive still contains the placeholder DOI text, because a DOI is only issued after its release. The manuscripts therefore cite the concept DOI, which was known after v1.0.0, and release v1.0.1 archives that text, so the archived copy carries a DOI that resolves to itself. Later releases keep the same concept DOI.

