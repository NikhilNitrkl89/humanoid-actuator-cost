"""Independent physics, durability, decomposition and fairness checks."""
import json, math, sys, csv, copy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from indep_pbcm import Model, load_norm, v

REPO = Path(sys.argv[1])
norm = load_norm(REPO)
A = norm["actuators"]
VOLS = [100, 1000, 10000, 100000, 1000000]

print("=== 1. Linkage kinematics (independent, numerical derivative) ===")
a, b, phi0 = 0.280, 0.068, 20.0
L = lambda th: math.sqrt(a*a + b*b - 2*a*b*math.cos(math.radians(phi0 + th)))
deff = lambda th: abs((L(th + 1e-4) - L(th - 1e-4)) / math.radians(2e-4))
act = [i * 0.01 for i in range(1000, 12001)]
dmin = min(deff(t) for t in act); dmax = max(deff(t) for t in [i*0.01 for i in range(0, 13001)])
print(f"d_eff active [{dmin*1e3:.1f}, {dmax*1e3:.1f}] mm; stroke {1e3*(L(130)-L(0)):.1f} mm")
print(f"F_peak = {250/(0.98*dmin):.0f} N, F_cont = {90/(0.98*dmin):.0f} N, F_impact = {350/(0.98*dmin):.0f} N (paper text says 9,579 N = no eta)")
print(f"screw rpm at 12 rad/s = {12*dmax/0.010*60:.0f}; at 15 rad/s = {15*dmax/0.010*60:.0f} (THK limit 5000)")
print(f"N_eq range {2*math.pi*dmin/0.01:.1f}-{2*math.pi*dmax/0.01:.1f}")
print(f"HD input rpm at 12 rad/s x50 = {12*50*60/(2*math.pi):.0f}; at 15 rad/s = {15*50*60/(2*math.pi):.0f} (oil limit 7000, grease 4800)")

print("\n=== 2. Motor sizing re-derivation (rotary harmonic, TBM2G-08526D base) ===")
km0, rth0, tp0, dT, acu, amag = 0.419, 1.67, 7.01, 100.0, 0.00393, 0.00083
eta = A["rotary_harmonic"]["forward_efficiency"]
Pg = 90*6*(1-eta)/eta*0.175
def tc(s, extra):
    km = km0*s**2.5*(1-amag*dT)/math.sqrt(1+acu*dT); return km*math.sqrt(max(dT/(rth0/s) - extra, 0))
lo, hi = 0.5, 3
for _ in range(80):
    m = (lo+hi)/2
    lo, hi = (m, hi) if tc(m, Pg) < 90/(50*eta) else (lo, m)
s_th = (lo+hi)/2; s_pk = (250/(50*eta)/tp0)**0.4
print(f"s_peak={s_pk:.4f} s_thermal={s_th:.4f} -> paper {A['rotary_harmonic']['motor_diameter_scale']}; NOTE paper eq. omits NdFeB derating (1-alpha_mag dT) used in code")

print("\n=== 3. Durability under CONSISTENT duty assumptions ===")
d_mid = norm["linear_linkage_summary"]["d_eff_mid_rom_mm"]/1e3
d_min = norm["linear_linkage_summary"]["d_eff_min_active_rom_mm"]/1e3
omega_mean = 2.0  # rad/s, same as paper uses for HD
for name, Ca in [("BS d21", 11100*(21/20)**2), ("BS d25 SBN2510", 19600), ("PRS RV18x10", 42700)]:
    for label, d, rpm in [("paper (F@worst lever, 500rpm)", d_min, 500),
                          ("F@mid lever, rpm from 2 rad/s", d_mid, omega_mean*d_mid/0.01*60),
                          ("F@worst lever, rpm from 2 rad/s", d_min, omega_mean*d_mid/0.01*60)]:
        F = 90/(0.98*d) if "worst" not in label or "paper" not in label else 90/(0.98*d)
        Lh = (Ca/F)**3*1e6/(60*rpm)
        print(f"  {name:15s} {label:34s} F={F:6.0f} N rpm={rpm:5.0f} L10h={Lh:9.0f}")
tr, n_in = 123.0, 2.0*50*60/(2*math.pi)
print(f"  HD SHG-32-50 (paper method, Tr=123 @2000rpm, 10kh) L10h = {10000*(2000/n_in)*(tr/90)**3:.0f}")
print(f"  HD momentary FoS: SHG-32 538/350={538/350:.2f}; but costed reducer is SHG-25 scaled s=1.253 -> {242*1.2533**3/350:.2f}")

print("\n=== 4. Volume-penalty vs markup decomposition: order dependence ===")
Md, Mr = 1.6097, 2.1731
for topo in A:
    c100 = float([r for r in csv.DictReader(open(REPO/'results/cost_vs_volume.csv')) if r['topology']==topo and r['annual_volume']=='100'][0]['total_excl_brake_usd'])
    c1m = float([r for r in csv.DictReader(open(REPO/'results/cost_vs_volume.csv')) if r['topology']==topo and r['annual_volume']=='1000000'][0]['total_excl_brake_usd'])
    for M, nm in [(Md, "OEM"), (Mr, "Retail")]:
        gap = M*c100 - c1m
        volA = (c100-c1m)/gap                # paper: volume first, markup at V=100
        volB = M*(c100-c1m)/gap              # markup first (at 1M), then volume
        shap = (volA+volB)/2
        print(f"  {topo:20s} {nm:6s} vol share: paper-order {100*volA:5.1f}% | reverse-order {100*volB:5.1f}% | Shapley {100*shap:5.1f}% | log-share {100*math.log(c100/c1m)/math.log(M*c100/c1m):5.1f}%")

print("\n=== 5. COTS floor dominance at V=1M ===")
M0 = Model("US")
for topo, act_ in A.items():
    r = M0.actuator(topo, act_["scaled_bom"], 1e6)
    floor_bound = 0.0; tot_cots = 0.0
    for part in act_["scaled_bom"]["cots"]:
        s = M0.bmap["topologies"][topo]["parts"][part["part_id"]]
        for e in s["items"]:
            it = M0.cots[e["cots_key"]]; tiers = sorted((float(t["qty"]), float(t["unit_usd"])) for t in it["tiers"])
            Q, P = tiers[-1]; raw = P*(5e6/Q)**math.log2(0.85); fl = v(it["floor_fraction_of_max_tier"])*P
            c = max(raw, fl)*float(e.get("qty_mult", 1)); tot_cots += c
            if fl >= raw: floor_bound += c
    print(f"  {topo:20s} total ${r['total']:.2f}; COTS ${tot_cots:.2f} ({100*tot_cots/r['total']:.0f}%); of which set by ASSUMED floor ${floor_bound:.2f} ({100*floor_bound/r['total']:.0f}% of total)")

print("\n=== 6. System-boundary fairness experiments (my engine) ===")
def run(M, topo, extra=None, bom=None):
    return [M.actuator(topo, bom or A[topo]["scaled_bom"], float(V), extra_cots=extra) for V in VOLS]
base = {t: run(M0, t) for t in A}
def show(label, res):
    print(f"  {label}")
    for V_i, V in enumerate(VOLS):
        row = {t: res[t][V_i] for t in res}
        order_nb = sorted(row, key=lambda t: row[t]['total']); order_wb = sorted(row, key=lambda t: row[t]['total_brk'])
        ab = lambda t: {'linear_ballscrew':'BS','qdd_planetary':'QDD','rotary_harmonic':'RH','linear_roller_screw':'PRS'}[t]
        print(f"    V={V:>7d}  " + "  ".join(f"{ab(t)}=${row[t]['total']:7.1f}/{row[t]['total_brk']:7.1f}" for t in ['linear_ballscrew','qdd_planetary','rotary_harmonic','linear_roller_screw'])
              + f"  | rank excl: {'<'.join(ab(t) for t in order_nb)}  incl: {'<'.join(ab(t) for t in order_wb)}")
show("BASELINE (excl/incl brake)", base)
# (a) linear topologies get a knee-pivot bearing equal to the RH output CRB
res = dict(base)
for t in ("linear_ballscrew", "linear_roller_screw"):
    res[t] = run(M0, t, extra=[("bearing_crossed_roller_output", 1.0)])
show("(a) + knee pivot CRB for linear (same part RH uses as output/joint bearing)", res)
res = dict(base)
for t in ("linear_ballscrew", "linear_roller_screw"):
    res[t] = run(M0, t, extra=[("bearing_thin_section_pair", 1.0)])
show("(a') + cheaper knee pivot (thin-section bearing pair) for linear", res)
# (b) QDD with thin-section output bearing pair instead of $440 CRB (as authors use in their own QDD validation)
def qdd_ts(M):
    M.bmap["topologies"]["qdd_planetary"]["parts"]["qdd_output_bearing"]["items"] = [{"cots_key": "bearing_thin_section_pair", "qty_mult": 1.0}]
Mq = Model("US", [qdd_ts]); res = dict(base); res["qdd_planetary"] = run(Mq, "qdd_planetary")
show("(b) QDD output bearing = thin-section pair (as in authors' AK10-9 validation BOM)", res)
# (c) COTS priced at ANNUAL purchase quantity (not 5-yr cumulative)
class MA(Model):
    def cots_price(self, key, V, q=1.0):
        Yh = self.Yh; self.Yh = 1.0
        try: return super().cots_price(key, V, q)
        finally: self.Yh = Yh
Ma = MA("US"); res = {t: run(Ma, t) for t in A}
show("(c) COTS tier lookup at annual qty V (not N_cum = 5V)", res)
for t in A:
    print(f"    VP_mfg {t:20s}: base {base[t][0]['total']/base[t][-1]['total']:.2f}x -> {res[t][0]['total']/res[t][-1]['total']:.2f}x")
