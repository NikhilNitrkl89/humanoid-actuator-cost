# Independent Pre-Submission Review

**Manuscript:** *Bottom-Up Should-Cost and Manufacturing Volume Scaling of Humanoid Robot Actuators: Rotary Strain-Wave, Linear Screw, and Quasi-Direct Drive Topologies*
**Target:** *Mechatronics* (Elsevier / IFAC)
**Review date:** 2026-12-10
**Reviewer stance:** independent researcher. I re-ran the authors' pipeline, wrote my own implementation of the cost model, and ran stress tests the paper doesn't include.

---

## 1. Verdict

**Not ready to submit. It needs a major revision first.**

The software side is excellent and is the paper's strongest asset: the pipeline reproduces byte-for-byte, and my own implementation matches every cost point. The problems are in how the results are **interpreted and validated**. Three of the five highlights rest on claims that did not hold up when I re-analysed them:

1. **"Markups drive 57% of the retail gap."** This depends on the order in which the decomposition is done. Any order-neutral method says the volume penalty dominates at both the OEM and retail levels.
2. **"Frozen model hits 7/7 unseen prices."** The validation volume V = 250/yr is exactly the value that zeroes bias on the validation set. At the volumes the authors set beforehand, every prediction is too low (mean −29.7%).
3. **"Ball screw is cheapest at 97–100%."** This holds against parameter uncertainty only. It flips if the linear design has to carry the same class of knee-joint bearing that the rotary designs include.

A careful reviewer at a Q1/Q2 journal is likely to find points 1–3. Fix them before submission rather than in revision.

---

## 2. What I verified independently (all passed)

| Check | Method | Result |
|---|---|---|
| End-to-end reproducibility | Ran `run_all.sh` in a clean scratch copy | All 21 results files, macros and 6 tables are **byte-identical**; 28/28 tests pass |
| PBCM engine | **Wrote my own engine** (`independent_checks/indep_pbcm.py`) from the Methods text plus the config schema, without importing `src/` | All 20 cost points (4 topologies × 5 volumes, with and without brake) match within **0.002%** |
| Monte Carlo | Wrote my own LHS triangular MC over the same 315 parameters (n = 600, different seed) | 1M/yr medians within $1 (BS $178, QDD $196, RH $204, PRS $255). Ranking probabilities within ~1.5 pp (97.7%, 76.5%, 41.5% vs paper 97.2%, 76.7%, 42.8%) |
| Linkage kinematics | Numerical derivative, separate code | d_eff 36.5–68.0 mm, stroke 123.2 mm, F_peak 6,982 N, 4,896 rpm: all correct |
| Motor thermal sizing (harmonic) | Re-derived the bisection | s_thermal = 1.0425 (exact match) |
| L10 arithmetic | Re-computed | Matches (3,847 / 15,807 / 163,439 / 53,462 h) |
| Rollvis RV 18×10 ratings | Read archived catalog p. 3 | Ca 42.7 kN, C0a 69.1 kN, η 0.88/0.86: **correct** |
| Markup arithmetic | Re-computed | 1.437 / 1.61 / 2.17: correct (filing values not re-checked against the original reports) |
| References | OpenAlex DOI resolution | **17/17 DOIs resolve**; no fabricated papers (but see the author-name errors in §5) |
| Prose numbers | Spot-checked ~25 claims against CSVs | All correct except one (§5, item b) |

**Bottom line:** the arithmetic is correct and reproducible. The issues below concern the model's assumptions and how the results are framed, not coding errors.

---

## 3. Where I reach a different conclusion

| Paper's conclusion | My independent finding | Reproduced? |
|---|---|---|
| Should-cost falls 7.7–8.6× from 100 to 10⁶/yr | Reproduced. Moves to 8.1–9.1× if COTS tiers are read at annual rather than 5-year cumulative quantity | ✅ Yes (convention-sensitive) |
| Ball screw cheapest (97–100%) | Holds within the authors' system boundary and across all 36 requirement combinations I tested (T_peak 200–350, T_cont 70–120, ω 8–15). **Does not hold** at ≥100k/yr if the linear knee needs a crossed-roller-class pivot bearing (QDD < RH < BS at 1M) | ⚠️ Boundary-dependent |
| PRS most expensive (100%) | Holds in every test | ✅ Yes |
| QDD and harmonic statistically tied | Agree they're close. But the ordering is driven by a few assumptions: brake size, the $440 crossed-roller output bearing on QDD, and peak torque (flips at 350 N·m). With the thin-section output bearing the authors themselves use in their AK10-9 validation BOM, **QDD is the cheapest topology at ≥10k/yr** | ⚠️ Assumption-driven |
| Volume penalty = 59% of OEM gap; markups = 57% of retail gap | **Not reproduced under any order-neutral decomposition.** Shapley gives 77% (OEM) and 68% (retail) to volume; reverse order gives 95% / 93% | ❌ No |
| 7/7 out-of-sample envelope hits; 23.4% MAPE, +3.2% bias | At a-priori volumes: MAPE 29.7%, **every error negative**. V = 250 is the fitted bias-zeroing value (I get 251). Leave-one-out MAPE is 26.9% (RMS log error 0.31, about ±37%). Including the two "calibration" products, envelope coverage is 7/9 | ⚠️ Overstated |
| PRS premium "explained" by L10 (163k h vs 3.8k h) | The ball-screw L10 uses worst-lever-arm load at 500 rpm, while the harmonic uses mean torque at a speed derived from 2 rad/s. With consistent duty, the Ø21 ball screw gives ~14.8k h and clears 10k h | ❌ Not under consistent assumptions |

---

## 4. Major issues (fix before submission)

### M1. The price-gap decomposition depends on ordering, so the "nuanced verdict" doesn't hold
Eq. (6) attributes the volume penalty first (at markup 1.0), then applies the markup to C(100). With a multiplicative model P = M·C(V) there is an interaction term, so the split depends on the order:

| (RH shown; others within 0.5 pp) | Paper order | Reverse order | Shapley (symmetric) | Log share |
|---|---|---|---|---|
| OEM gap: volume share | 59.1% | 95.1% | **77.1%** | 81.7% |
| Retail gap: volume share | 42.9% | 93.2% | **68.0%** | 73.2% |

The claim that markups outweigh scale at retail only appears under one of several equally valid orderings. In addition, P_OEM(100) and P_retail(100) are **model outputs** (M × C_mfg(100)), not observed prices. The "hypothesis test" therefore restates the assumed markup and the modelled volume penalty rather than testing anything.

**Fix:** use a Shapley or log-ratio decomposition. Replace "tested (not assumed)" with "quantified within the model". If you want a real test, compare **observed** low-volume prices against C_mfg(10⁶), which you already have for seven products.

### M2. Validation is weaker than presented
- All seven a-priori errors are negative (−11.8% to −53.4%); the geometric-mean pred/obs ratio is 0.69.
- V = 250/yr was effectively fitted to the validation set (bias-zeroing V = 251). That is one-parameter calibration, so "zero per-item tuning" and "frozen" mislead.
- The two "calibration" products (AK10-9 −35%, BNK2010 −61%) fall outside their own envelopes and receive no calibration. They are in-sample failures, and the abstract doesn't mention them.
- Envelopes are 2.3–4.2× wide (volume range × markup range × wide observed ranges). 7/7 coverage is a low bar, and Unitree A1 only touches its band ($500 vs $500).
- 3 of 7 "observed prices" are midpoints of vague secondary ranges: S24 "industrial distributors / **surplus** channels $600–$1,000+", S26 "Tolomatic/Festo **class** $2,000–4,500", S27 "Fast Company" press article. Surplus prices aren't valid price observations.
- There are scope mismatches. The industrial electric cylinder is compared to a knee module that includes FOC electronics, a 19-bit output encoder and a linkage. eRob110I is compared to a 250 N·m design without confirming eRob110I's torque class, and the archived `zeroerr_erob110i.txt` holds only website navigation text, no specs or price.
- The implied volumes (89–593/yr) are *derived from* the model and then used as evidence *for* it. That is circular. Unitree's motor volumes are very likely far above 562/yr.
- Xometry +0.2% is one quote on one geometry. The other three shop quotes are off by +12.7%, +112% and +29%. Present the 0.2% as fortunate agreement, not accuracy.

**Fix:** report a-priori errors as the primary result, treat V as a fitted parameter with leave-one-out error (~27%), drop the surplus and press-article benchmarks or move them to a supplementary "indicative" tier, and state the expected accuracy honestly (about ±30–40% at price level).

### M3. Headline costs sit at the optimistic tail of the paper's own uncertainty
79% of the 315 triangular priors have their mode below the midpoint of their range. As a result, the deterministic 1M/yr values quoted in the abstract ($156/$174/$180/$225) sit at the **1st–2nd percentile** of the MC distribution. Table 2 shows the deterministic value *outside* its own 5–95% band (e.g., "$156 (162–200)"). Figure 1 labels MC medians ($178/$196/$204/$256) while the text and abstract quote the deterministic values, which confuses readers.

**Fix:** quote MC medians with 90% intervals as the central estimates everywhere, or re-centre the priors. Explain the asymmetry.

### M4. Structural (model-form) assumptions drive the rankings; the MC only covers parameters
The "97–100%" probabilities describe parameter uncertainty under fixed design and boundary choices. My structural tests (all with the authors' data):

| Structural change | Ranking at 1M/yr (excl. brake) |
|---|---|
| Baseline | BS < QDD < RH < PRS |
| Linear also carries a knee pivot bearing equal to the RH output CRB (rotary designs' output CRB *is* the joint bearing; linear has none) | **QDD < RH < BS** < PRS (from 100k/yr up) |
| Linear knee pivot = thin-section bearing pair | BS < QDD < RH < PRS (unchanged) |
| QDD output bearing = thin-section pair (as in the authors' own AK10-9 validation BOM) | **QDD < BS** < RH < PRS (from 10k/yr up) |
| Peak torque 350 N·m | BS < **RH < QDD** < PRS |

**Fix:** justify the knee-pivot boundary explicitly (who supplies the joint bearing in each topology) and justify the $440 CRB on QDD versus the thin-section bearing used in validation. Add a "structural scenarios" table, and qualify the ranking claims accordingly.

### M5. Durability comparison uses inconsistent duty assumptions
- **Ball screw:** mean load = 90 N·m at the *worst* lever arm (2,513 N) and 500 rpm.
- **Harmonic:** mean torque 90 N·m at the input speed implied by 2 rad/s (955 rpm).
- At the same 2 rad/s and mid-ROM lever arm, the Ø21 screw runs at 806 rpm and 1,367 N, giving **L10 ≈ 14,800 h**, which already clears 10k h. Under the paper's worst-lever load and a consistent speed it is 2,386 h. The 3,847 h figure mixes the two.
- The harmonic impact FoS (1.54×) uses SHG-32 catalog torque, but the costed reducer is SHG-25 scaled by s = 1.253, which gives **1.36×**.
- The F_impact in Methods (9,579 N) omits η_link; the normalization uses 9,774 N.
- QDD gets no durability check ("> 3.0×*" is asserted). Under the paper's own s³ gear-capacity law, the scaled 9:1 stage carries ~198 N·m against a 250 N·m requirement, so QDD gear cost is likely understated.
- PRS uses single-nut ratings (with 0.05 mm backlash). A preloaded split nut is Ca 23.5 kN (L10 ~27k h).

**Fix:** use one duty-cycle definition for all topologies, compute durability for the costed design, add a QDD gear rating check, and soften "reveals why industrial humanoids accept the PRS premium".

### M6. "Equal requirement" is torque-equal only
Changing ω from 8 to 15 rad/s changes **nothing** in sizing or cost (all 36 sweep cases). There is no 48 V back-EMF or voltage check on any motor (e.g., the scaled QDD's KV at s = 1.6). At 12 rad/s the harmonic exceeds the standard grease speed limit (4,800 rpm), so it does not meet the requirement without oil-bath lubrication, which isn't costed. The ball screw runs at 98% of its rpm limit. At 15 rad/s both rotary and linear violate their limits without any redesign.

**Fix:** add speed and voltage constraints to the normalization (or remove the speed claim). Treat the harmonic speed issue as a requirement violation, not a limitation.

### M7. High-volume COTS costs are assumed, not derived
At 1M/yr, **19–32% of total should-cost** (RH 30%, BS 26%, PRS 19%, QDD 32%) is set directly by ASSUMED floor fractions. Their rationales state the target 1M price outright (e.g., "nominal ~$26.70 at 1M/yr"). Wright's law is mostly decorative here: b = 0.80 changes costs by < $1 because nearly everything hits the floor.

Applying Wright's law to the **buyer's** cumulative purchases of mature commodities (bearings, MOSFETs) is also conceptually weak. Wright's law describes the producer's learning. The Nagy/Farmer–Lafond papers the authors cite are the reason to separate this from volume-discount (Goddard-type) effects.

**Fix:** call these "assumed OEM contract-price floors", source a few anchors (automotive bearing and encoder-IC volume prices), and make COTS-floor sensitivity a headline scenario.

### M8. The paper alone isn't enough to replicate the model
To reproduce the numbers I needed five things that aren't in the manuscript:
- batch-size schedule
- shift schedule and its geometric-midpoint switching
- shared-utilization cost rule
- cycle-time mass clamps [0.6, 1.8]
- EOL BOM-loss fraction (0.35)

Eq. (1) also omits the NdFeB derating factor (1 − α_mag·ΔT) that the code uses. The QDD scaling exponents (s^3.5, s^3.0, s^−1.5) appear nowhere in the paper. The statement that the scaling laws reproduce "Kollmorgen thermal ratings within ±0.3%" refers to the anchor motor's self-check; sibling motors are off by −6.9% to +10.2%, and the 48 checks overall range up to ±19%.

**Fix:** add a methods appendix (or supplement section), correct Eq. (1), and report the scaling-validation error distribution honestly.

### M9. Literature review is thin for a Q1/Q2 venue
There are 19 peer-reviewed references. Key works are missing, e.g.:
- Wensing et al. 2017 (proprioceptive actuator design, IEEE T-RO). The QDD paper reviewers will expect.
- Seok et al. 2015 (IEEE/ASME TMECH). Your own code cites it, but the bibliography doesn't.
- Katz et al. 2019 (Mini Cheetah).
- Kenneally et al. 2016 (direct-drive legs).
- Lohmeier et al. (LOLA, roller-screw knee). The closest academic precedent for PRS knees.
- PBCM foundations: Kirchain & Field; Field, Kirchain & Roth 2007 (mentioned in your gap statement but never cited).
- Boothroyd–Dewhurst DFMA.

Few papers from *Mechatronics* itself are cited, and the one that is (Rico et al.) is marked "(abstract only)" in the text and ". [Abstract only]" in the bibliography. Read it or drop it.

### M10. Data and code availability
"Openly available in the project repository (`humanoid-actuator-cost/`)" isn't a resolvable location. Reproducibility is a core selling point, so **deposit on GitHub with a Zenodo DOI before submission**, not "at revision".

---

## 5. Minor and editorial issues

- **a. Bibliography author names are wrong** (verified via OpenAlex):
  - Hemsen → **Jonas** Hemsen, **Nikita** Nowak
  - Semasinghe co-author → **Drake** Taylor
  - RM-Act → **Ramesh Krishnan** Muttathil Gopanunni, **Alok** Ranjan
  - Qiao co-authors → Zhonghui Lv, HaiBing Fu, Haibo Xie, …

  `SUBMISSION_CHECKLIST.md` also suggests "Dr. **Jan** Hemsen" as a reviewer. That's the wrong name.
- **b. Factual error (§5.2):** "rotary harmonic becomes slightly cheaper than QDD **across the entire volume range** when … brake [is] enforced." At V = 100k, QDD $224.92 < RH $226.01 (and MC 52.5% QDD wins).
- **c. Abstract** is ~340 words and packed with numbers. Check the journal limit (I could not retrieve the *Mechatronics* Guide for Authors; ScienceDirect blocks automated access), and aim for ≤ 250 words either way.
- **d. False precision:** $156.37, +0.20%, 59.1%, 97.2% given a ±30–40% validated accuracy. Round to 2 significant figures in prose.
- **e. Internal jargon:** "Phase 2/4", "frozen Phase 4 PBCM", "Cal." rows that weren't calibrated, a "Ground Rule 6" comment in the source.
- **f. "Statistically tied / statistical separation"** wording. These are probabilities under assumed priors, not hypothesis tests. Say "indistinguishable under the assumed parameter priors".
- **g. Figure 4b** is titled "Frozen Model Predicted Price" but plots the post-hoc V = 250 predictions. Some labels overlap the error bars ("SHG-25-2A", "BSS2010-250", "Rollvis PRS").
- **h. Parameter counts:** 399 "assumptions" vs 315 "perturbed parameters". Explain the difference.
- **i. Wages:** BLS machinist rate set at $26.25, while the ledger itself notes a latest median of $28.24. Use the latest or justify.
- **j. Cover letter and highlights** repeat the claims flagged in M1–M2 and M4. Update them after the fixes.
- **k. Scope framing for *Mechatronics*:** the journal is IFAC/mechatronic-systems oriented. Lead with the mechatronic design-for-manufacture insight (brake/ratio/thermal coupling and how they drive cost) rather than market-price economics, and consider a short discussion of control and backdrivability implications. Without hardware, desk-rejection risk is real. Have fallback venues ready, e.g., *Journal of Manufacturing Systems*, *IEEE T-ASE*, or *Robotics and Computer-Integrated Manufacturing*.

---

## 6. Ratings (1–10)

| Criterion | Score | Rationale |
|---|---|---|
| **Novelty & Timeliness** | **7 / 10** | Very timely (humanoid commercialization 2025–26). As far as I can tell, the first open, equal-requirement, multi-topology PBCM for humanoid actuators. Methods are adaptations of known tools (Hemsen PBCM, catalog scaling, Wright's law); the novelty is the integration and openness. |
| **How "interesting" (non-obvious) are the results?** | **5 / 10** | Several headline results match engineering intuition: ~8× volume penalty, ball screw cheapest, PRS dearest, COTS dominate at scale. The non-obvious ones are good: QDD not inherently cheaper at adult-knee torque; brake requirement flips QDD/RH; ~88% of the cost reduction is captured by 10k/yr. But they turn out to depend on assumptions, and the most surprising claim (markups dominate retail) is a decomposition artifact. |
| **Usefulness to practitioners & researchers** | **7 / 10** | The open, tagged, fully regenerable model and parameter ledger is genuinely valuable as a framework: anyone can swap their own quotes in. Absolute numbers carry about ±30–40% uncertainty and rankings depend on boundary choices, so it's a decision-support tool, not a price oracle. |
| **Empirical rigor & validation** | **4 / 10** | Computational rigor is excellent (reproducible, tested, independently re-implemented to 0.002%). Empirical validation is weak: n = 7 with several soft price sources, systematic −30% bias at stated volumes, one fitted volume parameter, very wide envelopes, no physical prototype, inconsistent durability assumptions, and parametric-only uncertainty. |

**Overall:** a solid, reproducible modelling contribution whose conclusions are over-claimed. With M1–M10 addressed it would be a credible *Mechatronics* (or manufacturing-systems venue) submission. As written, I'd expect "major revision" at best and a real risk of desk rejection on scope or over-claiming.

---

## 7. Priority fix list

1. Re-do the gap decomposition (Shapley or log) and rewrite the hypothesis framing (M1).
2. Re-frame the validation: a-priori errors first, V as a fitted parameter with LOO, prune soft benchmarks (M2).
3. Report MC medians as central estimates; fix Table 2 and Figure 1 consistency (M3).
4. Add a structural-scenario table (knee pivot bearing, QDD output bearing, brake, peak torque) and qualify the ranking claims (M4).
5. Harmonize the durability duty cycle; add the QDD gear check; fix the HD FoS (M5).
6. Add speed and voltage constraints, or drop the speed claim; handle the harmonic grease limit as a violation (M6).
7. Re-label COTS floors as assumed contract prices and add anchors (M7).
8. Write the methods appendix and correct Eq. (1) and the scaling-validation claim (M8).
9. Expand the literature; fix bib author names; drop "abstract only" (M9, 5a).
10. Deposit on Zenodo with a DOI; update the data statement (M10).
11. Editorial items 5b–5k; regenerate highlights and cover letter.

---

## 8. How to re-run my checks

The scripts are in `review/independent_checks/` and take the repo path as an argument. They read only `config/`, `specs/` and `results/normalized_actuators.json`. `req_sens.py` calls the authors' normalization functions in memory and writes nothing.

```bash
cd review/independent_checks
python3 indep_pbcm.py ../..      # independent PBCM vs paper (20 points)
python3 checks.py ../..          # kinematics, durability, decomposition, COTS floors, structural scenarios
python3 req_sens.py ../..        # 36-case joint-requirement sweep
python3 mc.py ../.. 600          # independent Monte Carlo (~2 min) + prior-shape audit
```
