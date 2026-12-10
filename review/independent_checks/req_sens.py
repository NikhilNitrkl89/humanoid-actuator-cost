"""Joint-requirement sensitivity: re-normalize with the authors' physics functions
(called in-memory, nothing written) and cost with my independent engine."""
import sys, copy, math, itertools
from pathlib import Path
REPO = Path(sys.argv[1]); sys.path.insert(0, str(REPO)); sys.path.insert(0, str(Path(__file__).parent))
import yaml
from src import normalization as N
from indep_pbcm import Model

req0 = yaml.safe_load((REPO/"config/joint_requirements.yaml").read_text())
specs = {k: yaml.safe_load((REPO/f"specs/{k}.yaml").read_text()) for k in ("rotary_harmonic","linear_ballscrew","qdd_planetary")}
M = Model("US")
ab = {'linear_ballscrew':'BS','qdd_planetary':'QDD','rotary_harmonic':'RH','linear_roller_screw':'PRS'}

def run(tp, tc, w):
    req = copy.deepcopy(req0); jr = req["joint_requirement"]
    jr["peak_torque_nm"]["value"] = tp; jr["continuous_torque_nm"]["value"] = tc; jr["max_angular_velocity_rad_s"]["value"] = w
    jr["momentary_impact_torque_nm"]["value"] = 1.4*tp
    acts = {
        "rotary_harmonic": N.normalize_rotary_harmonic(req, specs["rotary_harmonic"]),
        "linear_ballscrew": N.normalize_linear(req, specs["linear_ballscrew"], False)[0],
        "linear_roller_screw": N.normalize_linear(req, specs["linear_ballscrew"], True)[0],
        "qdd_planetary": N.normalize_qdd_planetary(req, specs["qdd_planetary"]),
    }
    out = {}
    for t, a in acts.items():
        out[t] = {V: M.actuator(t, a["scaled_bom"], float(V)) for V in (100, 10000, 1000000)}
        out[t]["mass"] = a["normalized_mass_no_brake_kg"]
    return out

print(f"{'Tpk':>4s} {'Tc':>4s} {'w':>4s} | {'V=1M excl brake (BS/QDD/RH/PRS)':40s} | rank excl | rank incl | QDD-RH excl")
flips = 0; n = 0
for tp, tc, w in itertools.product([200, 250, 300, 350], [70, 90, 120], [8, 12, 15]):
    o = run(tp, tc, w); n += 1
    c = {t: o[t][1000000]["total"] for t in o}; cb = {t: o[t][1000000]["total_brk"] for t in o}
    r1 = "<".join(ab[t] for t in sorted(c, key=c.get)); r2 = "<".join(ab[t] for t in sorted(cb, key=cb.get))
    note = "" if r1.startswith("BS") else "  <-- BS not cheapest"
    if (c["qdd_planetary"] < c["rotary_harmonic"]) != True: note += " RH<QDD(excl)"
    spd = "  (speed limits exceeded: screw>5000rpm, HD>7000rpm)" if w >= 15 else ""
    print(f"{tp:4d} {tc:4d} {w:4.0f} | {c['linear_ballscrew']:7.1f} {c['qdd_planetary']:7.1f} {c['rotary_harmonic']:7.1f} {c['linear_roller_screw']:7.1f}{'':8s} | {r1:16s} | {r2:16s} | {c['qdd_planetary']-c['rotary_harmonic']:+6.1f}{note}{spd}")
