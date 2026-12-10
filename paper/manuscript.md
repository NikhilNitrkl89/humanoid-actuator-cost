# Should-cost of humanoid knee actuators across production volume: a constraint-based comparison of strain-wave, ball-screw and quasi-direct-drive designs

**Authors:** Nikhil Kumar (Sunnyvale, CA, USA) and Nilesh Kumar (San Jose, CA, USA)  
**Target journal:** *Mechatronics* (Elsevier, `elsarticle`)

## Abstract

Actuators dominate the hardware cost of humanoid robots, yet no open study compares the manufacturing cost of competing joint topologies at equal mechatronic requirements across production volume. We couple constraint-based design models of an adult knee joint (250 N$\cdot$m peak, 350 N$\cdot$m impact, 90 N$\cdot$m continuous, 12 rad/s, 48 V) with a process-based cost model, and select the cheapest feasible design of each topology from 64 enumerated designs: frameless motor with strain-wave reducer (RH), ball or roller screw with slider-crank linkage (BS, PRS) and quasi-direct drive (QDD). Reduction ratio, lubrication, brake rating, inverter current and gear size follow from thermal, voltage, speed, life and impact constraints. Unit cost falls 6.5–8.0-fold from 100 to $10^6$ actuators/yr, and 88–89% of that reduction is reached by 10{,}000/yr. The ball screw is cheapest below about 2{,}000/yr. Above that, RH and QDD cannot be separated under the assumed parameter priors, and which one wins depends on identifiable conditions: the holding brake, the output-bearing choice and the speed requirement. We report these conditions as break-even prices and requirement maps. Grouped Sobol indices show that assumed volume prices of purchased components dominate the high-volume uncertainty. Against seven independent observed prices the model under-predicts by about 30% at stated volumes; one fitted catalogue volume brings the leave-one-out error to 27%. About two-thirds of the gap between single-unit retail prices and mass-production cost is attributable to volume. Simplifying the output encoder is the largest single design lever. Model, data and code are openly available.

**Keywords:** Humanoid robot actuators ;  Design for manufacturing ;  Process-based cost modelling ;  Quasi-direct drive ;  Strain-wave gearing ;  Ball screw

% ==========================================================================

## Introduction

Full-size humanoid robots use 25–32 high-torque joint modules, and these modules dominate the hardware bill of materials (BOM). Qiao et al. [qiao2026prsm] report industry estimates that attribute roughly half of an adult humanoid's BOM to actuation, and Chi et al. [chi2025berkeley] find that 22 joint actuators account for over 80% of the BOM of an open-source humanoid. Three architectures compete for the high-load lower-limb joints [ficht2021humanoid,qiao2026prsm]: a frameless brushless motor with a high-ratio strain-wave (harmonic) reducer and crossed-roller output bearing (RH); a coaxial motor driving a ball screw or planetary roller screw (PRS) that moves the joint through a slider-crank linkage [lohmeier2009lola]; and a large-gap-radius motor with a single-stage low-ratio planetary gear, the quasi-direct drive (QDD) [seok2015design,wensing2017proprioceptive,katz2019mini].

Designers choosing among them face a question that performance studies do not answer: *which topology is cheapest to manufacture at a given production volume and requirement, and what must hold for that ranking to stay true?* A common claim is that current actuator prices mainly reflect a low-volume penalty rather than an intrinsic manufacturing cost. Answering either question needs a cost model that avoids five pitfalls of informal BOM comparisons:
- Comparing topologies at unequal requirements. In a mechatronic joint the reduction ratio sets the brake rating, the inverter current, the speed margin of the reducer and the reflected inertia, so equal peak torque alone is not an equal requirement.
- Mixing manufacturing cost with selling prices that include overhead, profit and distributor margin.
- Counting scale effects twice, by applying learning curves on top of process-based tooling amortization.
- Using assumptions that are neither documented nor validated.
- Reporting a single ranking without the conditions that decide it.

This paper contributes:
- **Constraint-based design-to-cost comparison.** One knee requirement is imposed on every topology. Discrete design variables are enumerated, and continuous sizes follow from the binding constraint. The constraints are peak, continuous and impact torque; a 48 V voltage limit; reducer, screw and motor speed limits including lubrication; a common 10{,}000 h life; and holding-brake sizing. The cheapest feasible design of each topology is then costed (Section [sec:design]).
- **An open process-based cost model (PBCM).** It costs custom parts by process route, with endogenous low/high-volume route switching. Purchased components are priced from published tiers, design-dependent where the design changes them (brake torque, inverter current), with no double counting of scale effects (Section [sec:pbcm]).
- **Condition-based results.** We report Monte Carlo ranking probabilities, grouped Sobol indices, a structural scenario tree, break-even prices and requirement maps, so that a reader can see *when* each topology is cheapest rather than a single ranking (Sections [sec:uncmethod] and [sec:conditions]).
- **Validation and price attribution.** Prediction errors are reported at a-priori volumes first, then with one fitted catalogue volume under leave-one-out cross-validation. The gap between single-unit price and mass-production cost is attributed to volume and markup with an order-independent (Shapley) decomposition (Sections [sec:valres] and [sec:markupres]).
- **Design and sourcing levers**, including a make-versus-buy analysis of the joint bearing (Section [sec:levers]).

% ==========================================================================

## Related work

**Actuator design for legged robots.** Seok et al. [seok2015design] derived design principles for energy-efficient legged locomotion: large-gap-diameter motors, a single-stage low-ratio transmission and regenerative drives. Wensing et al. [wensing2017proprioceptive] formalized proprioceptive actuation and the impact-mitigation benefit of backdrivability. Katz et al. [katz2019mini] showed that compact modular QDD actuators make a robust low-cost quadruped, and Kenneally et al. [kenneally2016design] quantified the trade-offs of direct drive. QDD actuation has since been used in manipulators [gealy2019qdd], open quadrupeds [kau2019doggo,grimminger2020open], exoskeletons [yu2020qdd], acrobatic humanoids [chignoli2021mit] and cycloidal variants [zhu2025cycloidal]. Gealy et al. [gealy2019qdd] motivate QDD explicitly as a low-cost alternative to strain-wave arms. On the strain-wave side, Wolf and Iskandar [wolf2018harmonic] model nonlinear and thermal friction, and Muttathil Gopanunni et al. [muttathil2025rmact] discuss flexspline manufacturing and fatigue limits. In this journal, Rico et al. [rico2026mechatronics] compared strain-wave and planetary actuation units experimentally and found the planetary units more transparent. Screw-driven knees go back at least to LOLA [lohmeier2009lola]; Qiao et al. [qiao2026prsm] review roller-screw linear joints for humanoids and name thread grinding and roller load sharing as manufacturing bottlenecks. Semasinghe et al. [semasinghe2025mithra] design adult-scale running-humanoid actuators, and Ficht and Behnke [ficht2021humanoid] and Kashiri et al. [kashiri2018energy] review humanoid hardware and locomotion efficiency. None of these studies models manufacturing cost.

**Manufacturing cost modelling.** Process-based cost modelling builds unit cost from process physics, equipment, labour, tooling and yield, and derives scale effects from them [field2007process]. Design for manufacture and assembly (DFMA) provides part- and assembly-level cost estimates for early design [boothroyd2010dfma]. Hemsen et al. [hemsen2023pmsm] published a transparent machine-hour-rate PBCM for automotive permanent-magnet machines, with equipment data and process switch-over volumes, extending earlier motor cost models [cuenca1995evmotor]. On cost trajectories, Nagy et al. [nagy2013wright] and Farmer and Lafond [farmer2016predictable] distinguish Wright's cumulative-production law from annual-rate economies of scale and quantify forecast error.

**Gap.** Motor PBCMs omit precision transmissions, linkages, crossed-roller bearings, encoders, brakes and drive electronics. Robotics actuator comparisons [qiao2026prsm,semasinghe2025mithra,chi2025berkeley] lack an equal-requirement, multi-topology cost model with validated assumptions and a statement of the conditions under which their rankings hold.

% ==========================================================================

## Methods

Every input carries a provenance tag: `SOURCED` (read from a datasheet, filing, distributor price or shop quote), `DERIVED` (computed from tagged inputs) or `ASSUMED` (engineering judgement with stated bounds). The 440 `ASSUMED` entries are listed with their bounds and rationale in Supplementary Section S9. All tables, figures and numbers in this paper are regenerated by code from the repository.

### Requirement and system boundary

All designs meet one adult sagittal knee requirement (1.70–1.75 m, 70–75 kg human scale [semasinghe2025mithra,qiao2026prsm]):
- **Torque:** 250 N$\cdot$m repeated peak, 350 N$\cdot$m momentary impact, and 90 N$\cdot$m continuous thermal torque at a winding rise $\Delta T_w \le 100^\circ$C above 25$^\circ$C ambient.
- **Speed and range:** 12 rad/s maximum joint speed and 130$^\circ$ range of motion, with full torque over the load-bearing window $[10^\circ, 120^\circ]$.
- **Electrical:** 48 V$_{\text{dc}}$ bus.
- **Life:** 10{,}000 h $L_{10}$ at a common duty (continuous torque at a mean joint speed of 2 rad/s).

The module includes:
- motor and transmission;
- output and support bearings, including a crossed-roller bearing at every joint pivot, the linear drive's knee pivot among them;
- housing;
- motor-side and output-side absolute encoders;
- the 48 V field-oriented-control inverter;
- fasteners and seals, and the linkage hardware of the linear drives;
- a spring-applied holding brake.

No topology is self-locking under the 90 N$\cdot$m static load, so the brake is part of the baseline requirement. Costs are also reported without it, and its rating follows from the design (Eq. [eq:brake]). Section [sec:conditions] varies each of these boundary choices.

### Constraint-based design models and optimizer

**Motor thermal and electrical model.** Each topology's motor is scaled from a catalogue baseline (Section [sec:data]). For frameless motors at fixed stack length and diameter scale $s_D$, the peak torque and the motor constant scale as $T_p, K_m \propto s_D^{2.5}$, the electromagnetic mass as $s_D^2$, the rotor inertia as $s_D^{3.5}$, and the winding-to-ambient thermal resistance as $R_{\text{th}} \propto s_D^{-1}$. Continuous torque follows from a two-node steady-state balance that includes the hot copper resistance, NdFeB flux derating ($\alpha_{\text{mag}}=0.00083 ^\circ$C$^{-1}$, from the baseline motor's hot/cold torque constants) and the transmission loss $P_{\text{gear}} = T_c\omega_{\text{rated}}(1-\eta_f)/\eta_f$ entering the housing node:
\begin{equation}
    T_{c,\text{motor}} = K_{m,\text{hot}} \sqrt{\frac{\Delta T_w - c_g P_{\text{gear}} R_{\text{th},w\text{-}a}}{R_{\text{th},w\text{-}a}}}, \qquad
    K_{m,\text{hot}} = K_{m,25} \frac{1-\alpha_{\text{mag}}\Delta T_w}{\sqrt{1 + \alpha_{\text{Cu}}\Delta T_w}},
    
\end{equation}
with $\alpha_{\text{Cu}}=0.00393 ^\circ$C$^{-1}$. The coupling $c_g$ is 0.175 for integrated rotary gearboxes (housing resistance $\approx 0.35R_{\text{th},w\text{-}a}$, half the loss to the housing) and 0.10 for linear drives, whose nut is remote from the winding. The motor is scaled to the smallest $s_D$ that meets both peak and continuous torque. The QDD scales under geometric similarity ($s=s_D=s_L$) with $T_p\propto s^{3.5}$, $K_m \propto s^{3.0}$, $R_{\text{th}}\propto s^{-1.5}$, mass $\propto s^3$ and rotor inertia $\propto s^5$.

The 48 V check is independent of the winding. The per-phase voltage amplitude $\tfrac{2}{3}K_t(\omega_m + T_m/K_{m,\text{hot}}^2)$ must not exceed $m_V V_{\text{bus}}/\sqrt{3}$ ($m_V = 0.90$ for modulation and inductive drop). It is checked at peak torque at half the maximum speed and at continuous torque at maximum speed. The largest torque constant that fits sets the peak phase current $I_{\text{pk}} = T_{m,\text{peak}}/K_t$. Relative to the 40 A$_{\text{rms}}$ reference inverter, the MOSFET quantity scales with $r_I = \max(1, I_{\text{pk}}/40 \text{A}_{\text{rms}})$ and the board cost with $r_I^{0.5}$.

**Holding brake.** A spring-applied brake on the motor shaft must hold the continuous torque backdriven through the transmission at the lowest ratio in the range of motion:
\begin{equation}
    T_{\text{brake}} = \max\!\left(1 \text{N$\cdot$m},\; f_s  \frac{T_c \eta_r}{N_{\min}}\right), \qquad f_s = 1.5,
    
\end{equation}
where $\eta_r$ is the reverse efficiency and $N_{\min}$ the minimum (equivalent) ratio. Brake price and mass are interpolated log-log between 3 N$\cdot$m and 10 N$\cdot$m catalogue anchors.

**Strain-wave reducer (RH).** The reducer is scaled from the SHG-25 ratings at each ratio $N \in \{50, 80, 100, 120, 160\}$, with ratings $\propto s^3$. It must carry the repeated peak and the momentary impact torque, and it must meet the catalogue life $L = 10{,}000 \text{h} (T_r/T_{\text{av}})^3(2000/n_{\text{av}})$ at the common duty. The maximum and average input speeds must stay within the size-dependent catalogue limits for grease or oil-bath lubrication. Oil lubrication adds a seal kit to the BOM.

**Linear screw drives (BS, PRS).** The slider-crank linkage (thigh attachment $a = 0.280$ m, crank radius $b$) has length and effective lever arm
\begin{equation}
    \ell(\phi) = \sqrt{a^2 + b^2 - 2ab\cos\phi}, \qquad
    d_{\text{eff}}(\phi) = \frac{ab\sin\phi}{\ell(\phi)},
    
\end{equation}
over knee angles $\phi \in [20^\circ, 150^\circ]$. The equivalent ratio is $N_{\text{eq}}(\phi) = 2\pi d_{\text{eff}}(\phi)/p$ for screw lead $p$, and the reflected inertia is $I_{\text{ref}} = (J_m + J_s)N_{\text{eq}}^2 + m_t d_{\text{eff}}^2$. Lead, crank radius and screw diameter are design variables. The ISO 3408 life $L_{10h} = (C_a/F_m)^3 10^6/(60 n_m)$ uses the cubic-mean axial load $F_m$ over the active range at the common 2 rad/s duty (the same duty as the other topologies). The static safety factor $C_{0a}/F_{\text{impact}}$ at the worst lever arm must be at least 2. Screw speed is limited to 5{,}000 rpm, and for the ball screw also to $d_p n \le 130{,}000$ (pitch diameter in mm, speed in rpm). Load ratings scale from the THK BNK2010 baseline with $C_a, C_{0a} \propto d^{2}$ and from the Rollvis RV18 baseline with $C_a \propto d^{2.2}$ and $C_{0a} \propto d^{2.5}$.

**Quasi-direct drive.** The planetary stage is scaled separately by $s_g$. Its repeated-peak capacity is $48 \text{N$\cdot$m}\cdot s_g^3$ (the AK10-9 baseline rating), and its momentary capacity is 1.6 times that. Both must cover the peak and impact torques. Following the usual definition, the QDD ratio is limited to $N \le 10$ [wensing2017proprioceptive].

**Optimizer.** For each topology all combinations of the discrete variables are enumerated (64 designs). For each one, the continuous sizes are set by the binding constraint, the design is costed at every volume, and the design with the lowest unit cost including the brake at $V=10,000$/yr is selected among those that meet every constraint. Selecting at each volume instead changes cost by at most 0.7%.

### Process-based cost model

Following Hemsen et al. [hemsen2023pmsm] and Field et al. [field2007process], the annual fixed cost of equipment $e$ with investment $I_e$, life $L_e$, interest rate $r$, maintenance rate $m_e$ and floor area $A_e$ is
\begin{equation}
    C_{\text{fix},e} = \frac{I_e}{L_e} + \frac{I_e}{2}r + I_e m_e + A_e c_{\text{space}}.
    
\end{equation}
The required machine hours account for subpart multiplicity, yield, mass-scaled cycle times and set-ups per batch. General-purpose equipment is shared (utilization 0.70) and charged pro rata while demand is below one machine. Above that, and for dedicated cells, integer machine counts apply. Labour uses loaded wages (US BLS base wage $\times 1.48$ [bls_eia_2026]). Material cost includes buy-to-fly ratios, volume-dependent bulk prices and a scrap credit. Dedicated tooling is amortized over the program quantity $N_{\text{cum}} = YV$ ($Y = 5$ yr), with die replacement:
\begin{equation}
    C_{\text{tool}} = \frac{\lceil N_{\text{cum}} k / (y N_{\text{die}}) \rceil \cdot I_{\text{tool}}}{N_{\text{cum}}}.
    
\end{equation}
Every custom part and the assembly have a low-volume and a high-volume route. Both are costed at every $V$, the cheaper is used, and the switch-over volume $V^*$ is solved by bisection. Yield and end-of-line rejects are booked as an explicit scrap bucket. The replication details (batch and shift schedules, cycle-time scaling limits and reject cost) are listed in [app:replication].

**Purchased components.** Commercial off-the-shelf (COTS) prices are interpolated log-log between published distributor tiers at the program quantity $N_{\text{cum}}$. Beyond the highest published tier $Q_{\max}$ they follow a contract-price curve with an assumed floor:
\begin{equation}
    C(N_{\text{cum}}) = \max\!\left[C(Q_{\max})\left(\frac{N_{\text{cum}}}{Q_{\max}}\right)^{\log_2 b},\; f_{\text{floor}}  C(Q_{\max})\right], \qquad b = 0.85.
    
\end{equation}
We read Eq. ([eq:cots]) as the buyer's volume-discount curve, through which supplier learning is passed on [nagy2013wright,farmer2016predictable], not as the buyer's own learning. Both $b$ and the floors are `ASSUMED` contract terms. We test them directly, and we also test pricing at the annual instead of the cumulative quantity (Section [sec:conditions]). Scale effects of custom parts come only from the PBCM (tooling, utilization, batches, bulk material and route switching); no learning curve is added on top.

### Cost-to-price bridge and attribution of the price gap

To compare with market prices, the manufacturing cost $C$ is raised by factory overhead ($1.12\times$) to GAAP cost of sales and by the mean FY2025 revenue/COGS ratio of four precision-motion manufacturers (Table [tab:markups]) to an OEM direct price $P_{\text{OEM}} = M_{\text{direct}}C$. A distributor margin ($1.35\times$) gives a single-unit retail price $P_{\text{retail}} = M_{\text{retail}}C$.

The gap between the retail price at low volume and the mass-production cost, $P_{\text{retail}}(100) - C(10^6) = C(10^6) (v m - 1)$ with volume factor $v = C(100)/C(10^6)$ and markup factor $m = M_{\text{retail}}$, is multiplicative. A sequential split therefore depends on which factor is applied first. We report the Shapley attribution [shapley1953value], which averages over both orders:
\begin{equation}
    \phi_{\text{vol}} = \tfrac{1}{2}\big[(v - 1) + (v m - m)\big] C(10^6), \qquad \phi_{\text{mkp}} = \tfrac{1}{2}\big[(m - 1) + (v m - v)\big] C(10^6).
    
\end{equation}
OEM and distributor markups are split the same way over all six orders of the three factors. We also report the log-ratio shares $\ln v/\ln(vm)$, and both sequential orders as bounds. For each observed product price $P_{\text{obs}}$ we decompose $\ln[P_{\text{obs}}/C(10^6)]$ into a volume term $\ln[C(V_{\text{stated}})/C(10^6)]$, a markup term $\ln M$ and an unexplained residual, which is the model error.

### Validation protocol

Nine observed prices of commercial actuators and transmissions span all topologies. Each benchmark's BOM is built from its own datasheet and costed by the unchanged engine. Benchmarks are labelled by evidence tier: *primary* for an exact list price, *indicative* for a published range. They are also labelled by their relation to the model: two are *anchors* because a topology's reference BOM was built from that product, and seven are *independent*. We report errors first at the a-priori stated SKU volumes. Because catalogue SKU volumes are unknown, we then fit one common catalogue volume $\hat V$ (minimizing the squared log error) and report leave-one-out (LOO) errors, refitting $\hat V$ without each item. Four third-party quotes for single parts (machining, laser sintering and PCB assembly) test the process models directly.

### Uncertainty, sensitivity and conditions

**Monte Carlo.** 2,000 Latin-hypercube draws from triangular priors cover 319 parameters: the 315 `ASSUMED` cost-model entries plus 4 sourced wage and electricity rates varied by $\pm$10%. The remaining logged assumptions describe component specifications, the requirement and the design space; these act through the optimizer and the scenarios below. Draws use common random numbers across topologies, so pairwise probabilities reflect structural differences. 83% of the priors have their mode below the midpoint of their range, so the point estimate with all parameters at their modes is optimistic. We therefore use the Monte Carlo median as the central estimate and report the point value with its percentile.

**Grouped Sobol indices.** The parameters are grouped into 13 physically meaningful groups (e.g.\ process cycle times, equipment, COTS list prices, COTS floors, the volume-discount exponent $b$). First- and total-order indices are estimated with Jansen's estimators [jansen1999analysis,saltelli2010variance] from Latin-hypercube $A$/$B$ matrices with $N=1,024$ base samples (15,360 model runs) and bootstrap confidence intervals. We compute them for each topology's cost and for the cost differences that decide the ranking.

**Structural scenario tree.** Parametric priors cannot represent choices of system boundary or design. We therefore cross five structural factors: the joint-bearing type (crossed-roller, thin-section, or no bearing at the linear knee pivot); the QDD output-bearing size; whether a brake is required; the COTS quantity basis (cumulative or annual); and the requirement (baseline, 350 N$\cdot$m peak, 15 or 8 rad/s, continuous/peak 0.5). Requirement variants re-run the optimizer. Combinations in which every joint uses thin-section bearings make the QDD output-bearing choice redundant and are counted once, leaving 100 combinations. Where a ranking hinges on one purchased item, we solve for its *break-even price*. *Requirement maps* re-optimize all topologies over 7 peak torques and 6 speeds, scaling impact and continuous torque in proportion to peak torque.

### Cost levers and make-versus-buy

We evaluate five design and sourcing levers on the optimized designs:
- a chip-on-board output encoder;
- a motor encoder with a multi-turn counter and no output encoder;
- a solenoid pawl lock instead of a friction brake;
- an in-house joint bearing;
- a China Tier-1 plant.

For the make-versus-buy decision the crossed-roller bearing is costed as follows: rings by a dedicated PBCM route (turning, heat treatment and raceway grinding), purchased rolling elements, and assembly. We also compute a *supplier should-price*: the make cost at a pooled supplier volume of 250{,}000/yr times $M_{\text{direct}}$. This tests whether the assumed purchase floors are plausible.

% ==========================================================================

## Data and baselines

Each topology is scaled from one documented product family (39 sources in Supplementary Section S1):
- **RH:** Harmonic Drive SHG-25 component sets [hd_shg_catalog] with a Kollmorgen TBM2G-08526D frameless motor [kollmorgen_tbm2g].
- **BS:** THK BNK2010 and SBN ball screws [thk_bnk_sbn] with the same motor family, a 7075-T6 housing, an angular-contact thrust pair and the knee linkage.
- **PRS:** the PRS variant uses Rollvis RV planetary roller screws [rollvis_rv].
- **QDD:** the CubeMars AK10-9 V2.0 integrated 9:1 actuator [cubemars_ak10]. Its passive thermal resistance, taken from Gealy et al. [gealy2019qdd], reproduces the printed continuous rating within 2%.

Each scaling law was used to predict a catalogue sibling of its baseline. Across 48 checks the absolute error has mean 6.7%, median 6.5% and maximum 19%, and 73% of checks are within $\pm$10% (Supplementary Section S2).

The inverter BOM follows the printed AK10-9 schematic BOM (MOSFETs, gate driver, microcontroller), priced at DigiKey/Mouser tiers up to 5{,}000 units. Crossed-roller bearings (MISUMI), angular-contact pairs (McMaster-Carr) and the 19-bit off-axis output encoder (RLS) were priced on US industrial web shops at quantities of 1–25. Wages (BLS OEWS, burden from ECEC) and industrial electricity (EIA) [bls_eia_2026] anchor the US region. The machinist base wage is set at the lower end of the published OEWS range. A $\pm$10% change in all production wages, with the test-technician rate across its range, changes unit cost by at most $\pm$1.3%. Equipment investment, life, power and floor area are taken from Hemsen et al. [hemsen2023pmsm].

The cost-to-price bridge uses audited FY2024–FY2025 statements of Harmonic Drive Systems, THK, HIWIN and Leaderdrive [filings_2025] (Table [tab:markups]).

> *[Table: `paper/tables/tab4_markups.tex`]*

% ==========================================================================

## Results

### Optimized designs

Table [tab:designs] and Fig. [fig:design] show the selected designs. 34 of the 64 enumerated designs meet every constraint. The constraints decide several choices that catalogue-based comparisons fix by hand:
- **RH.** Only a 50:1 reducer can reach 12 rad/s, and only with oil-bath lubrication. The input speed of 5,730 rpm exceeds the grease limit of the scaled reducer (4,864 rpm), so a grease-lubricated version, as assumed in earlier comparisons, is infeasible. Peak torque and heat set its size.
- **BS.** The 21 mm $\times$ 10 mm ball screw is sized by the 10{,}000 h life at the common duty. It runs at 4,896 rpm against a 5{,}000 rpm limit.
- **QDD.** The QDD needs the maximum 10:1 ratio and a gear stage enlarged for the 250 N$\cdot$m peak, giving a $\varnothing$170 mm module. A 9:1 stage scaled only with the motor, as in a catalogue-based design, would carry 197 N$\cdot$m and have an impact margin of 0.90.
- **PRS.** The roller screw meets every constraint at its minimum catalogue size (15 mm). Its life (130,000 h) and impact margin (4.48) are far above requirement, so it buys durability the requirement does not ask for.

> *[Table: `paper/tables/tab1_designs.tex`]*

![(a) Cost at $V=10,000$/yr against mass of all enumerated designs (filled: all constraints met; hollow: at least one violated; star: selected). (b) Quantities of the selected designs that drive electronics, brake and dynamic cost.](../figures/fig1_design_space.png)

The reduction ratio couples the mechatronic subsystems. The low QDD ratio gives a reflected inertia 4.2 times lower than RH and a backdrive torque of 1.9 N$\cdot$m (RH 62 N$\cdot$m). The same low ratio requires a brake rating about 7 times higher (12 vs.\ 1.8 N$\cdot$m). The linear drives need the highest phase current (121 A$_{\text{rms}}$, 1.9 times the QDD) because the motor must deliver peak torque at the small lever arm and high screw speed within 48 V. That current raises the inverter cost.

### Cost across production volume

Fig. [fig:cost] and Table [tab:cost] give the unit cost of the optimized designs. The cost falls 6.5–8.0-fold from 100 to $10^6$/yr (median), and 88–89% of the absolute reduction is reached by 10{,}000/yr. Most route switch-overs (Table [tab:switchovers]) happen below that volume: forged and rolled transmission blanks, die-cast housings, molded parts, automated winding, stamped laminations and semi-automated assembly. At $10^6$/yr the median costs including the brake are $224 (RH), $226 (QDD), $239 (BS) and $302 (PRS). The medians lie 1.06–1.13 times above the all-modes point values, which fall at or below the 3 rd percentile at high volume.

![(a) Unit manufacturing cost including the holding brake: Monte Carlo median (lines), 5–95% band (shaded) and all-modes point value (dotted). (b) Probability that each topology is the cheapest ($N=2,000$, common random numbers). In the grey band no topology is cheapest in more than 65% of draws.](../figures/fig2_cost_vs_volume.png)

> *[Table: `paper/tables/tab2_cost.tex`]*

The ranking changes with volume:
- **Low volume.** The ball screw is cheapest at 100/yr in 100% of draws and at 1{,}000/yr in 89%. In the deterministic model it loses first place between 1,543 and 3,094/yr.
- **High volume.** From 10{,}000/yr, RH and QDD cannot be separated under the assumed priors. RH is cheapest in 58% of draws at 10{,}000/yr and 53% at $10^6$/yr; QDD in 32% and 46%. The median QDD–RH difference at $10^6$/yr is +0.5% (5–95%: -9 to +11%). Their deterministic costs cross 10 times between 1{,}000 and $10^6$/yr.
- **The brake decides between them.** Without it, QDD is cheapest in 92% of draws at 10{,}000/yr and 90% at $10^6$/yr. The torque-sized brake adds $24 to the QDD at $10^6$/yr but only $10 to RH.
- **PRS** is the most expensive topology in all draws but one, at every volume.

> *[Table: `paper/tables/tab3_switchovers.tex`]*

### Cost structure

Fig. [fig:breakdown] shows the cost buckets. At 100/yr precision-machined parts take 36–53% of cost (excluding the brake) and purchased components 28–37%. At $10^6$/yr machining drops to 24–34% for RH, BS and QDD, and purchased components become the largest bucket (45–52%): bearings, encoders, inverter parts and the brake. PRS stays machining-heavy (37%), with a scrap share of 3.8% from thread grinding of nut and rollers. At high volume the cost of all three main topologies therefore depends mostly on purchased-component prices, which is why the uncertainty analysis below focuses on them.

![Cost breakdown by bucket (precision-machined, laminations and magnets, molded and additive, purchased components, assembly and end-of-line test, scrap) and the holding brake (hatched) at (a) $V=100$/yr and (b) $V=10^6$/yr.](../figures/fig3_cost_breakdown.png)

### Validation

Table [tab:validation] and Fig. [fig:validation]a compare predictions with observed prices.
- **A-priori volumes.** At the stated volumes the model under-predicts all 9 prices: the mean absolute error is 34% over all items, 30% over the 7 independent items and 23% over the 3 independent items with exact list prices. The errors on the two anchors are -35% and -61%.
- **Cause of the bias.** The stated SKU volumes (250–2{,}000/yr) are optimistic for single catalogue configurations. At those volumes the model has already switched to high-volume routes such as forging and thread rolling.
- **Fitted catalogue volume.** One common catalogue volume fitted to the independent items, $\hat V = 248$/yr, removes the bias. The in-sample error is 23%, and the leave-one-out error is 27% (mean bias +4%; RMS log error equivalent to a factor of 1.37). The largest leave-one-out error is 45%.
- **Envelopes.** All 7/7 independent prices lie inside the model's volume-and-markup envelope (7/9 including the anchors).
- **Shop quotes.** Four single-part quotes test the process models directly. For the 7075-T6 housing at 100 units, the PBCM cost with OEM markup differs from a US CNC quote by +0.2% and from a China quote by +13%. The inverter board model differs from a published PCB-assembly price by +29%. A selective-laser-sintering quote is +112% off, because service bureaus nest many parts per build; additive parts are under 3% of actuator cost.

We read the validation as follows: absolute costs carry an uncertainty of roughly $\pm$30–40%. Rankings are more robust, because common inputs cancel in the differences; Section [sec:conditions] examines them.

> *[Table: `paper/tables/tab5_validation.tex`]*

![(a) Predicted vs.\ observed prices at the stated volumes (markers; filled: exact list price) and leave-one-out predictions with the fitted catalogue volume (arrow heads). (b) Volume share of the model gap $P_{\text{retail}}(100)-C(10^6)$ by attribution method. (c) Log decomposition of each observed price relative to the model's mass-production cost.](../figures/fig4_validation.png)

### Volume penalty versus markup

How much of the single-unit price premium is volume? Within the model, where the low-volume prices are the model's own cost times the filed markups, the answer depends on the attribution method (Fig. [fig:validation]b):
- **Shapley.** The order-independent attribution (Eq. [eq:shapley]) assigns 65–66% of the gap between single-unit retail price and mass-production cost to volume, 20–21% to OEM markup and 13–14% to the distributor. At the OEM factory gate the volume share is 76–77%.
- **Log ratio.** The log-ratio attribution gives 71–73%.
- **Sequential orders.** Volume first gives 42–43%; markup first gives 92–93%.

An earlier version of this analysis used the volume-first order alone and concluded that markups outweigh scale at retail. That conclusion is an artefact of the ordering. The order-independent methods show that volume accounts for about two-thirds of the gap.

The observed prices give an independent check (Fig. [fig:validation]c). The volume term explains 44–68% of $\ln[P_{\text{obs}}/C(10^6)]$ (median 58%), the markup term 18–34%, and the unexplained model error 4–31%. The volume-penalty hypothesis is supported at the factory gate and at retail, with the caveat that absolute costs are uncertain (Section [sec:valres]).

### What decides the ranking

**Sensitivity.** The grouped total-order Sobol indices (Fig. [fig:sobol]) separate what drives the *level* of cost from what drives the *ranking*:
- **Cost level.** At 10{,}000/yr the volume-discount exponent $b$ alone has $S_T = 0.85$–$0.90$ for RH, BS and QDD (0.76 for the more machining-intensive PRS). At $10^6$/yr the assumed purchase floors add $S_T = 0.26$–$0.34$ for the same three topologies.
- **RH vs.\ QDD ranking.** The QDD–RH difference is governed by COTS list prices at 10{,}000/yr ($S_T = 0.41$, cycle times 0.24) and by the purchase floors at $10^6$/yr (0.53).
- **BS vs.\ RH ranking.** The BS–RH difference depends on $b$ (0.41) and process cycle times (0.30) at 10{,}000/yr.

Process-model parameters matter mainly at low volume, where equipment reaches $S_T = 0.32$ at 1{,}000/yr. In the one-at-a-time scenarios (Supplementary Section S6), $b=0.90$ raises the $10^6$/yr cost by $55–$64, whereas $b=0.80$ lowers it by less than $1 because the floors bind. High-volume cost is therefore mostly a statement about purchase contracts, which a firm can verify with quotes. That makes those contract prices the most valuable data to collect.

![Total-order Sobol indices of 13 parameter groups for unit cost (left of the vertical line) and for the cost differences that decide the ranking (right), at 1{,}000, 10{,}000 and $10^6$/yr. Values below 0.05 are not printed.](../figures/fig5_sobol.png)

**Structural choices.** Across the 100 combinations of the structural scenario tree (Fig. [fig:structural]a), BS wins every combination at 100/yr. At 10{,}000/yr the wins split BS 40%, QDD 39% and RH 21%; at $10^6$/yr QDD 58%, BS 28% and RH 14%. Changing one choice at a time (Table [tab:conditions], Fig. [fig:structural]b) gives the following:
- **QDD becomes cheapest** at 10{,}000 and $10^6$/yr if no brake is required, if the QDD can use a compact output bearing, or if all joints use thin-section bearings.
- **BS becomes cheapest** at every volume if the linear knee pivot needs no crossed-roller bearing.
- **Requirement changes.** At 15 rad/s no RH design is feasible, and QDD wins from 10{,}000/yr. A higher peak torque, a lower speed or a higher continuous-to-peak torque ratio moves the 100{,}000/yr result from QDD to RH.

The break-even prices make these conditions testable with a supplier quote. At 10{,}000/yr, BS is cheapest if its knee-pivot bearing costs less than $29 (baseline $40). QDD beats RH if its output bearing costs less than $43 (baseline $51) or if brake prices are 0.63 times the assumed values or lower.

> *[Table: `paper/tables/tab6_conditions.tex`]*

![(a) Share of the 100 structural combinations won by each topology. (b) Cheapest topology when one structural choice changes (asterisk: winner changes). (c) Break-even prices of the knee-pivot bearing (BS cheapest) and the QDD output bearing (QDD cheaper than RH) against their baseline prices.](../figures/fig6_structural_scenarios.png)

**Requirement maps.** Fig. [fig:reqmap] re-optimizes every topology over peak torque and speed. At 1{,}000/yr BS is cheapest in 31 of 42 cells, but 32 cells are within 3% of the runner-up. At 10{,}000/yr the map splits evenly: RH wins 21 cells, at speeds up to 12 rad/s, and QDD wins 21 cells, at 15 rad/s and above and at low torque. At $10^6$/yr QDD wins 24 cells and RH 18. Speed is the main divider, and the boundary passes through the baseline knee requirement. This is why the two topologies are indistinguishable there, and why a modest change of requirement settles the choice.

![Cheapest feasible re-optimized topology over peak joint torque (impact and continuous torque scaled in proportion) and maximum speed at three volumes. Cell text: cost margin to the runner-up; hatched: margin below 3%; box: baseline knee requirement.](../figures/fig7_requirement_map.png)

### Cost levers and make-versus-buy

Fig. [fig:levers] ranks the levers:
- **Encoders.** Replacing the stand-alone 19-bit off-axis output encoder with a chip-on-board encoder saves 15–16% at 10{,}000/yr and 7–7% at $10^6$/yr. Dropping the output encoder in favour of a multi-turn motor encoder saves 18–18% and 10–11%.
- **Pawl lock.** A pawl lock instead of the brake saves 9% for QDD but only 3% for RH, and so moves the ranking towards QDD.
- **In-house bearing.** Making the joint bearing in-house saves 5–7% at 10{,}000/yr.
- **Combined.** Encoder, pawl lock and bearing together save 24–32% at 10{,}000/yr, most for QDD.
- **Region.** A China Tier-1 plant saves 25–28% at 10{,}000/yr.

The make-versus-buy analysis (Fig. [fig:levers]b) favours making the RB8016-class crossed-roller bearing from 1,000/yr: $23 against a purchase price of $40 at 10{,}000/yr. At $10^6$/yr the assumed purchase floor ($27) is 1.2 times the supplier should-price, which supports that floor. For the larger RB11015 class used by the QDD, the assumed floor is 1.5 times the should-price, which suggests the QDD's output-bearing cost, and with it part of its disadvantage against RH, is overstated.

![(a) Unit-cost saving of design and sourcing levers for RH, BS and QDD at 10{,}000/yr (solid) and $10^6$/yr (light). (b) Make vs.\ buy of the RB8016-class crossed-roller joint bearing: purchase price model, in-house cost (PBCM rings, purchased rolling elements, assembly) and supplier should-price.](../figures/fig8_levers_make_vs_buy.png)

% ==========================================================================

## Discussion

**Design guidance.** The results replace a single ranking with conditions a designer can check:
- **Low volume.** Below about 2{,}000 actuators/yr a ball-screw knee is the cheapest way to meet the requirement. It needs a 10{,}000 h-rated screw, the highest phase current and a linkage.
- **Above 10{,**000/yr.} The choice between strain-wave and QDD depends on the brake, the bearings and the speed requirement more than on the transmission itself. If the joint must hold its load unpowered with a friction brake, RH and QDD cost the same within the model's resolution. If a pawl lock or a control strategy can replace the brake, or if a compact output bearing suffices, QDD is cheaper. Above about 15 rad/s no strain-wave design reaches the speed at this torque.
- **Roller screws** buy durability and impact margin that the requirement does not ask for. They are justified only when life or shock loads exceed it.

**Control and mechatronic implications.** The cost comparison cannot be separated from control:
- **QDD.** Its low reflected inertia and backdrive torque (0.16 kg$\cdot$m$^2$, 1.9 N$\cdot$m) support proprioceptive force control and impact mitigation without a torque sensor [wensing2017proprioceptive]. The price is a larger brake and a larger, heavier module.
- **RH.** Its high ratio needs joint-torque sensing or friction compensation for compliant control [wolf2018harmonic,rico2026mechatronics], which is outside the costed boundary.
- **Encoder levers.** The cheapest encoder lever (multi-turn motor encoder only) removes direct output measurement. Transmission compliance and backlash then have to be estimated, which suits a stiff, zero-backlash strain-wave drive better than a QDD with 1.9 N$\cdot$m backdrive torque and planetary backlash.
- **Pawl lock.** A pawl lock changes the safe-stop behaviour from continuous to discrete holding positions.

These interactions argue for treating cost as one objective in a mechatronic co-design rather than as a post-hoc BOM total.

**What is robust and what is not.** Robust conclusions:
- the about 6.5–8.0-fold volume effect, most of which is reached by 10{,}000/yr;
- the volume share of about two-thirds of the price gap;
- the low-volume advantage of the ball screw;
- the cost premium of PRS.

Not robust are the order of RH and QDD at high volume and the absolute high-volume cost. Both depend on purchase prices of bearings, encoders and brakes that are assumed beyond published tiers. The Sobol indices and break-even prices say which quotes would settle them.

% ==========================================================================

## Limitations
- **Modelled, not measured, performance.** Torque, heat, life and inertia come from catalogue scaling laws (validated to a median of 6.5% on catalogue siblings), not from prototypes.
- **One baseline family per topology.** Inverted roller screws, compound planetary or cycloidal drives [zhu2025cycloidal] and axial-flux motors are not modelled.
- **Assumed high-volume purchase prices.** Volume-discount exponents and price floors beyond published tiers are assumptions. They dominate high-volume uncertainty and are the first inputs a user should replace with quotes.
- **Validation scope.** Validation uses nine prices, four of them indicative ranges, and requires a fitted catalogue volume to remove a bias of about $-$30%. No teardown or contract price is available.
- **QDD life.** The QDD gear stage is sized by tooth capacity, without a fatigue-life calculation.
- **One joint class.** The requirement maps cover 100–400 N$\cdot$m knee-class joints. QDD gains ground towards lower torque (Fig. [fig:reqmap]), so upper-body joints (20–80 N$\cdot$m) merit their own study.

% ==========================================================================

## Conclusion

We compared the manufacturing cost of constraint-optimized strain-wave, ball-screw, roller-screw and quasi-direct-drive knee actuators that meet one mechatronic requirement, from 100 to $10^6$ units/yr:
- Cost falls 6.5–8.0-fold with volume, mostly by 10{,}000/yr.
- Volume, not markup, accounts for about two-thirds of the gap between single-unit prices and mass-production cost.
- The ball screw is cheapest at low volume.
- Above about 10{,}000/yr, strain-wave and QDD designs cannot be separated under the assumed priors. Which one wins is decided by the holding brake, the output bearing and the speed requirement, for which we give break-even prices and requirement maps.
- High-volume cost is governed by assumed purchase contracts rather than by process parameters.

Simplifying the output encoder is the largest design lever (15–18% at 10{,}000/yr), followed by a pawl lock and an in-house joint bearing. Model, data and code are released so that users can replace assumptions with their own quotes and re-derive the conditions for their requirement.

% ==========================================================================
\appendix

## Replication details

The following settings are needed to reproduce the numbers; all are in `config/`.
- **Batch size** $B$ is interpolated log-linearly between 25, 100, 500, 2{,}500 and 10{,}000 units at $V = 10^2, \dots, 10^6$/yr.
- **Shifts** are 1, 1, 2, 3 and 3 at the same anchors. The shift count changes at the geometric midpoint between anchors.
- **Available hours** are 1{,}820 h per shift-year at maximum utilization 0.85.
- **Shared equipment.** Equipment flagged as shared is charged $C_{\text{fix},e} T_{\text{req}}/(n_s 1820 u_{\text{shared}})$ with $u_{\text{shared}} = 0.70$ while $T_{\text{req}}$ is below the hours of one machine.
- **Cycle times** scale as $t_c(m/m_{\text{ref}})^{0.35}$, with the scale factor clamped to $[0.60, 1.80]$.
- **Material prices** are multiplied by a volume factor from 1.15 at 100/yr to 0.84 at $10^6$/yr [hemsen2023pmsm].
- **Scrap credit** on metal chips and rejects is 25%.
- **End-of-line rejects** scrap 35% of the BOM value of each rejected unit; the rest is reworked.
- **Purchased-component prices** are read at $N_{\text{cum}} = 5V$ (Eq. [eq:cots]).
- **Brakes** are priced log-log in holding torque between the 3 and 10 N$\cdot$m anchors, extrapolated with the same slope.
- **Inverter** MOSFET quantity scales with $r_I = \max(1, I_{\text{pk}}/40 \text{A}_{\text{rms}})$ and the board with $r_I^{0.5}$.
- **Motor scaling exponents** are given in Section [sec:design].
- **Monte Carlo** uses seed 42; the Sobol analysis uses seed 7.

% ==========================================================================

## CRediT authorship contribution statement

**Nikhil Kumar:** Conceptualization, Methodology, Investigation, Data curation, Validation, Writing – original draft, Writing – review & editing. **Nilesh Kumar:** Methodology, Formal analysis, Software, Visualization, Writing – review & editing.

## Declaration of competing interest

The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper. All data used are from public sources.

## Declaration of generative AI and AI-assisted technologies in the writing process

During the preparation of this work the authors used AI coding and writing assistants (Google Antigravity with the Gemini 4 Neon model, and Claude Code, Anthropic, with the Claude Opus 5.5 model) for Python code generation and review of the cost, design and uncertainty pipeline, LaTeX table and figure formatting, an independent re-implementation check of the model, and language editing. After using these tools, the authors reviewed and verified the source data, derivations, simulation outputs and text, and take full responsibility for the content of the publication.

## Data and code availability

All specifications, the source ledger, configuration files, Python source code, automated tests, benchmark CAD models, result tables and figure scripts are archived at Zenodo (\url{https://doi.org/10.5281/zenodo.25072089}; this DOI covers all versions and resolves to the latest) and mirrored at \url{https://github.com/NikhilNitrkl89/humanoid-actuator-cost}. A single script (`run_all.sh`) regenerates every number, table and figure from a clean copy.

## References

See `paper/references.bib`.
