"""Independent Monte Carlo replication with my PBCM engine + distribution-shape audit."""
import sys, math, random, json, csv, copy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from indep_pbcm import Model, load_norm, v
import numpy as np

REPO = Path(sys.argv[1]); NDRAW = int(sys.argv[2]) if len(sys.argv) > 2 else 600
norm = load_norm(REPO); A = norm["actuators"]
base = Model("US")
macro = ("machinist_base_usd_hr", "cnc_operator_base_usd_hr", "assembler_base_usd_hr", "electricity_usd_kwh")

def collect(m):
    T = []
    def walk(o, path):
        if isinstance(o, dict):
            if o.get("tag") == "ASSUMED" and "low" in o and "high" in o:
                if "value" in o: T.append(("s", o, path))
                elif "tiers" in o: T.append(("t", o, path))
            elif o.get("tag") == "SOURCED" and "value" in o and any(path.endswith(k) for k in macro):
                T.append(("m", o, path))
            for k, x in o.items():
                if k != "tiers": walk(x, f"{path}.{k}")
        elif isinstance(o, list):
            for i, x in enumerate(o): walk(x, f"{path}[{i}]")
    walk({"volumes": m.vol}, "volumes"); walk(m.rates, "rates"); walk(m.mat, "materials"); walk(m.proc, "processes")
    walk(m.cots, "cots"); walk(m.bmap, "bom_map")
    return T

T = collect(base)
print("uncertain parameters found:", len(T))
# --- skew audit
pos = []
for k, o, p in T:
    if k == "s":
        lo, md, hi = float(o["low"]), float(o["value"]), float(o["high"])
        if hi > lo: pos.append((md - lo) / (hi - lo))
    elif k == "t":
        lo, hi = float(o["low"]), float(o["high"]); pos.append((1 - lo) / (hi - lo))
pos = np.array(pos)
print(f"mode position (0=at low bound,0.5=centred,1=at high): median {np.median(pos):.2f}; share <0.45: {np.mean(pos<0.45)*100:.0f}%; share >0.55: {np.mean(pos>0.55)*100:.0f}%")

def tri_inv(u, lo, md, hi):
    if hi <= lo: return md
    fc = (md - lo) / (hi - lo)
    return lo + math.sqrt(u*(hi-lo)*(md-lo)) if u < fc else hi - math.sqrt((1-u)*(hi-lo)*(hi-md))

def run_mc(shape="tri", n=NDRAW, seed=7):
    rng = np.random.default_rng(seed)
    U = np.array([(rng.permutation(n) + rng.random(n)) / n for _ in T])  # LHS
    out = {t: {V: [] for V in (100, 10000, 1000000)} for t in A}
    outb = {t: {V: [] for V in (100, 10000, 1000000)} for t in A}
    for d in range(n):
        m = Model("US"); Tm = collect(m)
        for (k, o, p), u in zip(Tm, U[:, d]):
            if k == "s":
                lo, md, hi = float(o["low"]), float(o["value"]), float(o["high"])
                if shape == "centred": md = 0.5*(lo+hi)   # alternative: same bounds, symmetric
                o["value"] = tri_inv(u, lo, md, hi)
            elif k == "t":
                lo, hi = float(o["low"]), float(o["high"]); md = 1.0 if shape == "tri" else 0.5*(lo+hi)
                f = tri_inv(u, lo, md, hi)
                for t_ in o["tiers"]: t_["unit_usd"] = float(t_["unit_usd"]) * f
            else:
                v0 = float(o["value"]); o["value"] = tri_inv(u, 0.9*v0, v0, 1.1*v0)
        m.Yh = v(m.vol["program_horizon_years"]); m.b = v(m.vol["cots_wright_learning_rate_b"])
        for t, a in A.items():
            for V in (100, 10000, 1000000):
                r = m.actuator(t, a["scaled_bom"], float(V)); out[t][V].append(r["total"]); outb[t][V].append(r["total_brk"])
    return out, outb

ref = {(r["topology"], int(r["annual_volume"])): float(r["total_excl_brake_usd"]) for r in csv.DictReader(open(REPO/"results/cost_vs_volume.csv"))}
pap = {}
for r in csv.DictReader(open(REPO/"results/mc_cost_bands.csv")):
    pap[(r.get("topology"), r.get("annual_volume"), r.get("brake_mode", ""))] = r
for shape in ("tri", "centred"):
    out, outb = run_mc(shape)
    print(f"\n--- my MC (n={NDRAW}, shape={shape}) excl brake ---")
    for t in A:
        for V in (100, 10000, 1000000):
            x = np.array(out[t][V]); p5, p50, p95 = np.percentile(x, [5, 50, 95])
            det = ref[(t, V)]; q = (x < det).mean()*100
            print(f"  {t:20s} V={V:>7d} det={det:8.2f}  P5={p5:8.2f} P50={p50:8.2f} P95={p95:8.2f}  det at {q:4.1f}th pct")
    for V in (100, 10000, 1000000):
        bs, q, rh, prs = [np.array(out[t][V]) for t in ("linear_ballscrew","qdd_planetary","rotary_harmonic","linear_roller_screw")]
        bsb, qb, rhb = [np.array(outb[t][V]) for t in ("linear_ballscrew","qdd_planetary","rotary_harmonic")]
        print(f"  V={V:>7d} P(BS#1 excl)={100*np.mean((bs<q)&(bs<rh)&(bs<prs)):5.1f}%  P(QDD<RH excl)={100*np.mean(q<rh):5.1f}%  P(QDD<RH incl)={100*np.mean(qb<rhb):5.1f}%  P(RH<PRS)={100*np.mean(rh<prs):5.1f}%")
