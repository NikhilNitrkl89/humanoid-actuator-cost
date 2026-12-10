# Revision response to the independent review of 2026-12-10

Each item of `review/independent_review_2026-12-10.md` and of the improvement suggestions, with what changed and where. Section, table and figure numbers refer to the revised `paper/manuscript.pdf`. All numbers below come from `paper/generated_macros.tex`. The changes against the first version are marked in `paper/manuscript_diff.pdf`.

## How the conclusions changed

| Topic | First version | Revised version |
|---|---|---|
| Designs | Catalogue-anchored; the 50:1 grease strain-wave exceeded its input-speed limit at 12 rad/s; the 9:1 QDD stage carried 197 N·m against 250 N·m | Cheapest feasible design per topology from 64 enumerated designs (34 feasible): RH 50:1 oil-lubricated, BS Ø21×10 mm, QDD 10:1 with enlarged gear stage, PRS Ø15 mm |
| Central cost estimate | All-modes point value (at the 1st–2nd percentile) | Monte Carlo median; point value 1.06–1.13× lower, still reported |
| Ranking | "Ball screw cheapest at 97–100%" | BS cheapest below about 2,000/yr (crossover 1,543–3,094/yr); RH and QDD indistinguishable under the assumed priors above that (P(cheapest) at 10,000/yr: RH 58%, QDD 32%, BS 10%) |
| What decides RH vs. QDD | Not stated | Brake (without it QDD wins 92% of draws at 10,000/yr), output bearing (break-even $43 vs $51 assumed), speed (RH infeasible at 15 rad/s) |
| Volume vs. markup | "Markups drive 57% of the retail gap" | Shapley: volume 65–66% of the retail gap, 76–77% at the OEM gate; observed prices: volume 44–68% of the log gap |
| Validation | "Frozen model hits 7/7" at V = 250/yr | A priori: −30% mean error on 7 independent prices (all under-predicted); fitted V̂ = 248/yr; leave-one-out 27% |
| High-volume uncertainty | Tornado only | Sobol: volume-discount exponent S_T 0.85–0.90 at 10,000/yr; floors 0.26–0.34 at 10⁶/yr |

## Major issues

- **M1 Ordering-dependent decomposition.** Shapley and log-ratio attribution with both sequential orders as bounds (Eq. 7, Section 5.5, Fig. 4b). The v1 claim is withdrawn and the text says so. Model-only shares are described as "within the model"; the observed-price log decomposition (Fig. 4c) is the independent check.
- **M2 Validation.** A-priori errors reported first (Table 5, Section 5.4). V is a fitted parameter with leave-one-out error. Benchmarks are labelled by evidence tier (primary / indicative) and by relation to the model (anchor / independent). Shop quotes are reported with all four errors (+0.2%, +13%, +29%, +112%). Expected accuracy is stated as roughly ±30–40%.
- **M3 Optimistic headline.** MC medians with 5–95% intervals are the central estimates (Table 2, Fig. 2a). The prior asymmetry (83% of modes below midpoint) is explained in Section 3.6.
- **M4 Structural assumptions.** 100-combination structural tree (joint bearing incl. linear knee pivot, QDD output bearing, brake, COTS basis, requirement), single-factor flips and break-even prices (Table 6, Fig. 6). The knee-pivot boundary is stated in Section 3.1.
- **M5 Durability duty.** One duty for all topologies (continuous torque at 2 rad/s, cubic-mean load over the active range); durability computed for the costed designs; QDD gear capacity and impact checked; PRS claim softened (it "buys durability the requirement does not ask for").
- **M6 Torque-only equality.** 48 V voltage check, speed limits incl. lubrication, brake sized from the design, inverter current scaled; the optimizer handles the strain-wave speed issue as a constraint (oil lubrication required). Requirement maps vary speed (Fig. 7).
- **M7 Assumed COTS floors.** Eq. (6) is described as a contract-price volume-discount curve with assumed floors; Sobol, scenarios and an annual-quantity basis test it; make-vs-buy compares the floors with a supplier should-price (RB8016 floor 1.2× should-price; RB11015 1.5×).
- **M8 Replication.** Appendix A (batch and shift schedules, shared utilization, cycle-time clamps, EOL reject cost, COTS quantity basis, brake and inverter scaling, seeds); Eq. (1) includes NdFeB derating; all QDD exponents in Section 3.2; scaling-validation error distribution reported (mean 6.7%, max 19%).
- **M9 Literature.** Added Wensing 2017, Seok 2015, Katz 2019, Kenneally 2016, Lohmeier 2009, Field 2007, Boothroyd 2010, plus Saltelli 2010, Jansen 1999 and Shapley 1953 for the new methods. Rico et al. is cited without the "abstract only" tag. **Action for the authors:** these ten were checked against OpenAlex metadata only; read each before submission.
- **M10 Availability.** Statement names Zenodo and GitHub with placeholders (`10.5281/zenodo.XXXXXXX`). **Action for the authors:** deposit, then replace the placeholders. Nothing has been deposited.

## Improvement suggestions implemented

- **§1 Condition-based results:** ranking probabilities incl./excl. brake, break-even prices, single-factor tree, requirement maps (Sections 5.2, 5.6).
- **§2 Optimized designs:** Sections 3.2 and 5.1, Table 1, Fig. 1.
- **§5 Sobol and scenario tree:** Sections 3.6 and 5.6, Figs. 5–6, Supplementary S5 and S7.
- **§6 Cost levers and make-vs-buy:** Sections 3.7 and 5.7, Fig. 8, Supplementary S8.

## Minor items

- **5a** Author names corrected (Jonas Hemsen, Nikita Nowak; Drake Taylor; Ramesh Krishnan Muttathil Gopanunni, Alok Ranjan; Qiao co-authors; Rico et al. full names). Checklist reviewer name corrected to Jonas Hemsen.
- **5b** "Cheaper across the entire volume range" removed; deterministic RH/QDD costs cross 10 times between 1,000 and 10⁶/yr.
- **5c** Abstract ≤ 250 words (checked by a test).
- **5d** Prose numbers from macros at two significant figures.
- **5e** Phase N, frozen, Cal. and Ground Rule removed from manuscript and supplement (checked by a test).
- **5f** "Indistinguishable under the assumed parameter priors".
- **5g** Validation figure rebuilt; title states a-priori markers and leave-one-out arrows.
- **5h** 440 logged assumptions vs. 319 MC parameters explained (315 cost-model entries + 4 sourced rates; the rest act through the optimizer and scenarios).
- **5i** Machinist wage kept; ±10% on all wages changes unit cost by ≤ ±1.3% (Section 4).
- **5j** Highlights, cover letter and checklist regenerated from the macros (`src/build_submission_package.py`).
- **5k** Mechatronics framing: ratio–brake–current–thermal coupling in the introduction and Section 5.1; control and backdrivability implications in Section 6.
- **AI declaration** names Google Antigravity and Claude Code (Anthropic).

## Not done or left to the authors

- Zenodo/GitHub deposit and DOI (placeholders in the manuscript, README and checklist).
- Full-text reading of the ten newly added references and of Rico et al.
- No new price observations, teardown or contract quotes were added; the validation set is unchanged apart from labelling.
- No hardware or prototype validation (stated in Limitations).
