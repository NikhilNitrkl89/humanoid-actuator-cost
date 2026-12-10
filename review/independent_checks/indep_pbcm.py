"""Independent re-implementation of the paper's PBCM, written from the manuscript's
Methods text + config schema (NOT importing the authors' src/ code).

Where the manuscript is silent, choices are flagged with  # [INTERP]  so we can
tell whether the paper alone is sufficient for replication.
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import yaml

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
CFG = REPO / "config"
Y = lambda f: yaml.safe_load((CFG / f).read_text())

def v(x):
    return float(x["value"]) if isinstance(x, dict) else float(x)

class Model:
    def __init__(self, region="US", overrides=None):
        self.vol = Y("volumes.yaml")["volumes"]
        self.rates = Y("rates_us.yaml" if region == "US" else "rates_china.yaml")
        self.mat = Y("materials.yaml")
        self.proc = Y("processes.yaml")
        self.cots = Y("cots_pricing.yaml")["cots_items"]
        self.bmap = Y("bom_cost_map.yaml")
        self.Yh = v(self.vol["program_horizon_years"])
        self.b = v(self.vol["cots_wright_learning_rate_b"])
        if overrides:
            for fn in overrides:
                fn(self)

    # ---------- schedules (paper: batch & shift schedules not stated) ----------
    def loginterp(self, sched, V):  # [INTERP] log-linear between anchors, clamp outside
        pts = sorted((float(k), float(x)) for k, x in sched.items())
        if V <= pts[0][0]: return pts[0][1]
        if V >= pts[-1][0]: return pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= V <= x1:
                t = math.log(V / x0) / math.log(x1 / x0)
                return y0 + t * (y1 - y0)

    def shifts(self, V):  # [INTERP] step at geometric midpoint
        pts = sorted((float(k), int(x)) for k, x in self.vol["shifts_by_volume"].items())
        best = pts[0][1]
        for (x0, s0), (x1, s1) in zip(pts, pts[1:]):
            if V >= math.sqrt(x0 * x1): best = s1
        return best if V > pts[0][0] else pts[0][1]

    # ---------- Eq. (cfix) ----------
    def cfix(self, e):
        f = self.rates["facility_and_capital"]
        I = v(e["capex_usd"]) * v(f["equipment_capex_regional_factor"])
        return I / v(e["life_years"]) + 0.5 * I * v(f["imputed_interest_rate"]) + I * v(e["maint_rate_yr"]) + v(e["area_m2"]) * v(f["floor_space_usd_m2_yr"])

    def step_cost(self, step, V, k, y, mscale):
        f = self.rates["facility_and_capital"]; lab = self.rates["labor"]
        e = self.proc["equipment"][step["equip"]]
        n_start = V * k / y
        B = self.loginterp(self.vol["batch_size_schedule"], V)
        nb = max(1.0, n_start / B)
        run_h = n_start * v(step["cycle_min"]) * mscale / 60
        set_h = nb * float(step["setup_min"]) / 60
        T = run_h + set_h
        sh = self.shifts(V)
        Tav = sh * v(f["hours_per_shift_year"]) * v(f["max_equipment_utilization"])
        if e.get("shared_at_low_vol", True) and T < Tav:
            mach = self.cfix(e) * T / (sh * v(f["hours_per_shift_year"]) * v(f["shared_jobshop_utilization"]))
        else:
            mach = math.ceil(T / Tav) * self.cfix(e)
        energy = T * v(e["power_kw"]) * v(f["electricity_usd_kwh"])
        wage = v(lab[f"{e['labor_role']}_base_usd_hr"]) * v(lab["burden_multiplier"])
        labor = (run_h * v(e["operator_ratio"]) + set_h) * wage
        return (mach + energy + labor) / V

    def route(self, r, mat_key, m, mref, k, V):
        P = self.bmap["pbcm_model_params"]
        mk = r.get("material_override") or mat_key
        md = self.mat["materials"][mk]
        price = v(md["price_usd_kg"]) * self.loginterp(self.mat["material_volume_discount"], V)
        sc = v(self.mat["scrap_recovery_credit_fraction"]) if md.get("scrap_credit") else 0.0
        btf, y = v(r["btf"]), v(r["yield_rate"])
        ms = min(v(P["max_cycle_mass_scale"]), max(v(P["min_cycle_mass_scale"]), ((m / k) / mref) ** v(P["cycle_time_mass_exponent"])))
        Ncum = self.Yh * V
        It = v(r["tooling_usd"]) * v(self.rates["facility_and_capital"]["tooling_cost_regional_factor"])
        def total(yy):
            matc = m * price * (btf - sc * max(0, btf - 1))
            if yy < 1: matc = matc / yy - sc * m * price * (1 / yy - 1)
            tool = (max(1, math.ceil(Ncum * k / yy / float(r["die_life_units"]))) * It / Ncum) if It > 0 else 0
            conv = sum(self.step_cost(s, V, k, yy, ms) for s in r["steps"])
            return matc + tool + conv
        good = total(1.0); act = total(y)
        return good, act - good

    def cots_price(self, key, V, q=1.0):
        it = self.cots[key]
        N = self.Yh * V  # paper: tiers looked up at N_cum
        tiers = sorted((float(t["qty"]), float(t["unit_usd"])) for t in it["tiers"])
        Qmax, Pmax = tiers[-1]
        if N <= tiers[0][0]:
            p = tiers[0][1]
        elif N <= Qmax:
            for (q0, p0), (q1, p1) in zip(tiers, tiers[1:]):
                if q0 <= N <= q1:
                    p = p0 if q1 == q0 else math.exp(math.log(p0) + math.log(N / q0) / math.log(q1 / q0) * math.log(p1 / p0)); break
        else:
            p = max(Pmax * (N / Qmax) ** math.log2(self.b), v(it["floor_fraction_of_max_tier"]) * Pmax)
        return p * v(self.rates["facility_and_capital"]["cots_regional_factor"]) * q

    def actuator(self, topo, bom, V, extra_cots=None):
        tm = self.bmap["topologies"][topo]
        buckets = {}; scrap = 0.0; cots_items = {}
        for bucket, parts in bom.items():
            for p in parts:
                s = tm["parts"][p["part_id"]]
                m = float(p["normalized_mass_kg"])
                if s["kind"] == "custom":
                    t = self.proc["route_templates"][s["route_template"]]
                    k = int(s.get("subpart_count", 1))
                    lo = self.route(t["low_vol"], s["material"], m, float(s["ref_mass_kg"]), k, V)
                    hi = self.route(t["high_vol"], s["material"], m, float(s["ref_mass_kg"]), k, V)
                    g, sc = hi if sum(hi) < sum(lo) else lo
                    buckets[bucket] = buckets.get(bucket, 0) + g; scrap += sc
                else:
                    c = sum(self.cots_price(e["cots_key"], V, float(e.get("qty_mult", 1))) for e in s["items"])
                    buckets[bucket] = buckets.get(bucket, 0) + c; cots_items[p["part_id"]] = c
        if extra_cots:
            for key, q in extra_cots:
                c = self.cots_price(key, V, q); buckets["cots"] += c; cots_items["EXTRA_" + key] = c
        bom_base = sum(buckets.values()) + scrap
        # assembly/EOL: both routes, pick min (paper: "every ... assembly stage has competing routes")
        best = None
        for rk in ("low_vol", "high_vol"):
            r = self.proc["assembly_and_test"][topo][rk]
            y = v(r["yield_rate"]); Ncum = self.Yh * V
            It = v(r["tooling_usd"]) * v(self.rates["facility_and_capital"]["tooling_cost_regional_factor"])
            def asm(yy):
                tool = max(1, math.ceil(Ncum / yy / float(r["die_life_units"]))) * It / Ncum
                return tool + sum(self.step_cost(s, V, 1, yy, 1.0) for s in r["steps"])
            g = asm(1.0); a = asm(y)
            eol = (1 / y - 1) * v(self.bmap["pbcm_model_params"]["eol_reject_bom_loss_fraction"]) * bom_base  # [INTERP] not in paper
            tot = g + (a - g) + eol
            if best is None or tot < best[0]: best = (tot, g, (a - g) + eol)
        total = sum(buckets.values()) + scrap + best[1] + best[2]
        brake = self.cots_price(tm["brake_cots_key"], V)
        return dict(total=total, brake=brake, total_brk=total + brake, buckets=buckets, scrap=scrap + best[2], asm=best[1], cots_items=cots_items)

def load_norm(repo):
    return json.loads((repo / "results" / "normalized_actuators.json").read_text())

if __name__ == "__main__":
    norm = load_norm(REPO)
    M = Model("US")
    ref = {}
    import csv
    for r in csv.DictReader(open(REPO / "results" / "cost_vs_volume.csv")):
        ref[(r["topology"], int(r["annual_volume"]))] = (float(r["total_excl_brake_usd"]), float(r["total_incl_brake_usd"]))
    print(f"{'topology':22s} {'V':>8s} {'mine':>10s} {'paper':>10s} {'diff%':>7s} | {'mine+brk':>9s} {'paper+brk':>9s}")
    worst = 0
    for topo, a in norm["actuators"].items():
        for V in [100, 1000, 10000, 100000, 1000000]:
            r = M.actuator(topo, a["scaled_bom"], float(V))
            p = ref[(topo, V)]
            d = 100 * (r["total"] - p[0]) / p[0]; worst = max(worst, abs(d))
            print(f"{topo:22s} {V:8d} {r['total']:10.2f} {p[0]:10.2f} {d:7.3f} | {r['total_brk']:9.2f} {p[1]:9.2f}")
    print("max |diff| % =", round(worst, 4))
