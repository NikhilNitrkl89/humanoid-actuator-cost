"""Pre-submission audit of the manuscript against the pipeline outputs.

Five checks, written to docs/presubmission_audit.md:
  1. Macro integrity: every macro used in manuscript.tex / supplementary_material.tex (and the Journal of
     Engineering Design version) is defined exactly once,
     and the compiled logs contain no undefined references or citations.
  2. Independent recomputation: key result macros are recomputed here directly from results/*.csv|json
     (a code path separate from src/build_paper_tables.py) and compared with paper/generated_macros.tex.
  3. Hand-typed numbers: every numeral left in the manuscript prose (outside macros) must be either an input
     value present in config/ or specs/, or a documented literal (literature figure, plotting threshold, ...).
  4. Citations: every BibTeX key is cited, and is mapped to a local archive or to a stated verification route.
  5. Assumptions: docs/assumptions_log.md, the supplement table and the macro counts agree.

Exit code is non-zero if any check fails.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parent.parent
PAPER = REPO / "paper"
RES = REPO / "results"
# Journal of Engineering Design version (src/build_jed_package.py)
JED_PROSE = ("jed/front.tex", "jed/introduction.tex", "jed/discussion.tex", "jed/declarations.tex")
JED_FILES = ("manuscript_jed.tex", "manuscript_jed_named.tex", "jed/title_page.tex")


def load_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def load_csv(p: Path) -> list[dict[str, str]]:
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def macros() -> dict[str, str]:
    txt = (PAPER / "generated_macros.tex").read_text(encoding="utf-8")
    return dict(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}\{([^}]*)\}", txt))


def as_number(s: str) -> float | None:
    s = s.replace(",", "").replace("{", "").replace("}", "").replace("$", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------------------------------------- 1
def audit_macro_integrity() -> list[dict[str, Any]]:
    txt = (PAPER / "generated_macros.tex").read_text(encoding="utf-8")
    names = re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", txt)
    dup = sorted({n for n in names if names.count(n) > 1})
    defined = set(names)
    for extra in ("jed/front.tex", "jed/declarations.tex", "jed/authors.tex", "jed_counts.tex"):  # JED-only text macros
        if (PAPER / extra).exists():
            defined |= set(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", (PAPER / extra).read_text(encoding="utf-8")))
    rows = [{"check": "no duplicate macro definitions", "pass": not dup, "detail": ", ".join(dup) or "-"}]
    builtin = {"Delta", "LaTeX", "TeX", "Omega", "Sigma", "Theta", "Phi", "Large", "LARGE", "Huge"}
    for fname in ("manuscript.tex", "supplementary_material.tex") + JED_FILES:
        if not (PAPER / fname).exists():
            rows.append({"check": f"{fname} present", "pass": False, "detail": "run src/build_jed_package.py"})
            continue
        tex = (PAPER / fname).read_text(encoding="utf-8")
        used = set(re.findall(r"\\([A-Z][A-Za-z]+)(?![A-Za-z])", tex)) - builtin
        missing = sorted(used - defined)
        rows.append({"check": f"all macros in {fname} defined", "pass": not missing, "detail": ", ".join(missing) or f"{len(used)} used"})
    for log in ("manuscript.log", "supplementary_material.log", "manuscript_jed.log", "manuscript_jed_named.log",
                "title_page_jed.log", "supplementary_material_anonymised.log"):
        p = PAPER / log
        if not p.exists():
            rows.append({"check": f"{log} present", "pass": False, "detail": "compile first"})
            continue
        lt = p.read_text(encoding="latin-1")
        bad = re.findall(r"(Undefined control sequence|Citation `[^']+' .*undefined|Reference `[^']+' .*undefined)", lt)
        rows.append({"check": f"{log}: no undefined control sequences / refs / citations", "pass": not bad,
                     "detail": "; ".join(sorted(set(bad))[:5]) or "clean"})
    return rows


# ---------------------------------------------------------------------------------------------- 2
def audit_recomputed_values() -> list[dict[str, Any]]:
    m = macros()
    rows: list[dict[str, Any]] = []

    def chk(name: str, value: float, tol: float) -> None:
        got = as_number(m.get(name, "nan"))
        ok = got is not None and abs(got - value) <= tol
        rows.append({"macro": name, "macro_value": m.get(name), "recomputed": round(value, 3), "pass": ok})

    bands = {(r["brake_mode"], r["topology"], int(r["annual_volume"])): r for r in load_csv(RES / "mc_cost_bands.csv")}
    chk("MedRHOneM", float(bands[("incl_brake", "rotary_harmonic", 1_000_000)]["p50_median_usd"]), 0.51)
    chk("MedQDDTenK", float(bands[("incl_brake", "qdd_planetary", 10_000)]["p50_median_usd"]), 0.51)
    chk("MedBSHundred", float(bands[("incl_brake", "linear_ballscrew", 100)]["p50_median_usd"]), 0.51)

    rank = {(r["brake_mode"], int(r["annual_volume"])): r for r in load_csv(RES / "mc_ranking_survival.csv")}
    chk("PCheapRHTenK", float(rank[("incl_brake", 10_000)]["p_cheapest_RH_pct"]), 0.51)
    chk("PCheapQDDOneMNoBrk", float(rank[("excl_brake", 1_000_000)]["p_cheapest_QDD_pct"]), 0.51)
    chk("PCheapBSOneK", float(rank[("incl_brake", 1_000)]["p_cheapest_BS_pct"]), 0.51)

    vs = load_json(RES / "validation_summary.json")
    ap = vs["a_priori_errors_at_stated_volumes"]
    chk("ValAPrioriMAPEIndep", ap["independent"]["mape_pct"], 0.51)
    chk("ValAPrioriMAPEAll", ap["all_benchmarks"]["mape_pct"], 0.51)
    fit = vs["fitted_catalog_volume"]["independent"]
    chk("VhatIndep", fit["v_hat_yr"], 0.51)
    chk("ValLOOMAPEIndep", fit["leave_one_out"]["mape_pct"], 0.51)
    vals = load_csv(RES / "validation_results.csv")
    indep = [abs(float(r["signed_error_pct"])) for r in vals if r["relation_to_model"] == "independent"]
    chk("ValAPrioriMAPEIndep", sum(indep) / len(indep), 0.51)  # second, row-level path

    vp = [r for r in load_csv(RES / "volume_penalty_decomposition.csv") if r["brake_mode"] == "incl_brake"]
    shap = [float(r["retail_volume_share_shapley_pct"]) for r in vp]
    chk("RetShapMin", min(shap), 0.51)
    chk("RetShapMax", max(shap), 0.51)

    opt = load_json(RES / "optimized_designs.json")
    chk("NumDesignsEval", sum(opt["n_designs_evaluated"].values()), 0)
    chk("NumDesignsFeasible", sum(opt["n_feasible"].values()), 0)

    st = load_json(RES / "structural_scenarios_summary.json")
    chk("WinQDDOneM", st["tree_summary"]["winner_share_pct"]["1000000"]["QDD"], 0.51)
    chk("NumStructCombos", st["tree_summary"]["n_combinations"], 0)

    sob = [r for r in load_csv(RES / "sobol_indices.csv")
           if r["group"] == "cots_learning" and r["output"] in ("cost_RH_V10000", "cost_BS_V10000", "cost_QDD_V10000")]
    if sob:
        chk("STLearnTenKMin", min(float(r["total_order_ST"]) for r in sob), 0.006)
        chk("STLearnTenKMax", max(float(r["total_order_ST"]) for r in sob), 0.006)
    prs = [r for r in load_csv(RES / "sobol_indices.csv") if r["group"] == "cots_learning" and r["output"] == "cost_PRS_V10000"]
    if prs:
        chk("STLearnPRSTenK", float(prs[0]["total_order_ST"]), 0.006)
    else:
        rows.append({"macro": "STLearnTenK*", "macro_value": "-", "recomputed": "no matching Sobol rows", "pass": False})

    lev = [r for r in load_csv(RES / "cost_levers.csv") if r["lever"] == "integrated_output_encoder" and int(r["annual_volume"]) == 10_000]
    s = [float(lev[0][f"saving_{t}_pct"]) for t in ("RH", "BS", "QDD")]
    chk("LevEncTenKMin", min(s), 0.51)
    chk("LevEncTenKMax", max(s), 0.51)

    unc = load_json(RES / "uncertainty_summary.json")
    chk("NumMCPerturbed", unc["monte_carlo_meta"]["n_perturbed_parameters"], 0)
    return rows


# ---------------------------------------------------------------------------------------------- 3
# Literal numbers allowed in the prose that are not config/spec inputs, each with its justification.
DOCUMENTED_LITERALS = {
    "25": "joint-module count (Qiao et al.) / 25 C ambient", "32": "joint-module count (Qiao et al.)",
    "22": "joint actuators (Chi et al.)", "80": "BOM share (Chi et al.)",
    "1.70": "human scale (m)", "1.75": "human scale (m)", "70": "human scale (kg)", "75": "human scale (kg)",
    "2": "within 2% (thermal calibration) / factor-of-2 static safety", "3": "3% close-call threshold (Fig. 7)",
    "65": "65% band in Fig. 2b", "0.05": "Sobol print threshold (Fig. 5)", "1": "unit quantity / exponent",
    "30": "rounded validation error (macro ValAPrioriMAPEIndep)", "40": "rounded error band / 40 A_rms reference inverter",
    "2024": "fiscal year", "2025": "fiscal year", "19": "19-bit encoder", "6": "six orders of three factors",
    "2,000": "rounded BS cut-over (macros BSCrossMin/Max)", "15": "speed level of the structural tree (rad/s)",
    "8": "speed level of the structural tree (rad/s)", "0.5": "cont./peak ratio level / exponent",
    "20": "upper-body torque range (N m)", "10": "QDD ratio cap / percent", "5": "program horizon (yr)",
    "4": "number of manufacturers / quotes / AI model name (Gemini 4 Neon)", "5.5": "AI model name (Claude Opus 5.5)", "7075": "aluminium alloy designation",
    "0.00083": "NdFeB derating from baseline motor hot/cold Kt (S04)", "0.00393": "copper resistivity coefficient",
    "0.90": "voltage margin m_V (config/design_space.yaml)", "400": "requirement-map torque range (src/design_optimizer.py)",
    "3408": "ISO 3408 standard number", "08526": "Kollmorgen TBM2G-08526D model number", "1.5": "brake safety factor (config/design_space.yaml)",
}


def _config_numbers() -> set[float]:
    nums: set[float] = set()

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(k, (int, float)) and not isinstance(k, bool):
                    nums.add(float(k))
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, (int, float)) and not isinstance(o, bool):
            nums.add(float(o))

    for p in list((REPO / "config").glob("*.yaml")) + list((REPO / "specs").glob("*.yaml")):
        walk(yaml.safe_load(p.read_text(encoding="utf-8")))
    return nums


def audit_hand_typed_numbers() -> list[dict[str, Any]]:
    tex = (PAPER / "manuscript.tex").read_text(encoding="utf-8")
    body = tex[tex.index(r"\begin{document}"): tex.index(r"\bibliographystyle")]
    # JED-specific prose (Introduction, Related work, Discussion, front matter, statements); title_page.tex
    # holds only names, roles and macros.
    for fname in JED_PROSE:
        p = PAPER / fname
        if p.exists():
            body += "\n" + p.read_text(encoding="utf-8")
    body = re.sub(r"(?m)(?<!\\)%.*$", "", body)
    body = re.sub(r"\\(label|ref|cite|input|includegraphics|url|eqref|section|subsection)\*?(\[[^\]]*\])?\{[^}]*\}", " ", body)
    body = re.sub(r"\\(begin|end)\{[^}]*\}", " ", body)
    body = re.sub(r"\\[A-Za-z]+", " ", body)  # macros and commands
    body = body.replace("{,}", ",")
    cfg = _config_numbers()
    found: dict[str, int] = {}
    for tok in re.findall(r"(?<![A-Za-z_\d.])\d[\d,]*(?:\.\d+)?", body):
        tok = tok.rstrip(",")
        found[tok] = found.get(tok, 0) + 1
    rows = []
    for tok, n in sorted(found.items(), key=lambda kv: as_number(kv[0]) or 0):
        val = as_number(tok)
        if tok in DOCUMENTED_LITERALS:
            kind, ok = DOCUMENTED_LITERALS[tok], True
        elif val is not None and val in cfg:
            kind, ok = "input value present in config/ or specs/", True
        else:
            kind, ok = "UNEXPLAINED literal: replace with a macro or document it", False
        rows.append({"token": tok, "count": n, "classification": kind, "pass": ok})
    return rows


# ---------------------------------------------------------------------------------------------- 4
ARCHIVES = {
    "ficht2021humanoid": "literature_pdfs/ficht2021_humanoid_review.pdf",
    "chignoli2021mit": "literature_pdfs/chignoli2021_mit_humanoid.pdf",
    "semasinghe2025mithra": "literature_pdfs/semasinghe2025_mithra_actuators.pdf",
    "kashiri2018energy": "literature_pdfs/kashiri2018_energy_locomotion.pdf",
    "gealy2019qdd": "literature_pdfs/gealy2019_qdd_lowcost.pdf",
    "kau2019doggo": "literature_pdfs/kau2019_stanford_doggo.pdf",
    "yu2020qdd": "literature_pdfs/yu2020_qdd_exoskeleton.pdf",
    "grimminger2020open": "literature_pdfs/grimminger2020_open_actuator.pdf",
    "zhu2025cycloidal": "literature_pdfs/zhu2025_cycloidal_qdd.pdf",
    "qiao2026prsm": "literature_pdfs/qiao2026_prsm_humanoid.pdf",
    "muttathil2025rmact": "literature_pdfs/muttathil2025_harmonic_actuator.pdf",
    "wolf2018harmonic": "literature_pdfs/wolf2018_harmonic_friction.pdf",
    "hemsen2023pmsm": "literature_pdfs/hemsen2023_pmsm_cost.pdf",
    "cuenca1995evmotor": "literature_pdfs/cuenca1995_ev_motor_cost.pdf",
    "nagy2013wright": "literature_pdfs/nagy2013_wrights_law.pdf",
    "farmer2016predictable": "literature_pdfs/farmer2016_predictable_progress.pdf",
    "chi2025berkeley": "literature_pdfs/chi2025_berkeley_humanoid_lite.pdf",
    "hd_shg_catalog": "datasheets/hd_shg_shf_component_catalog.pdf",
    "kollmorgen_tbm2g": "datasheets/kollmorgen_tbm2g_guide.pdf",
    "thk_bnk_sbn": "datasheets/thk_bnk.pdf",
    "rollvis_rv": "datasheets/rollvis_rv.pdf",
    "cubemars_ak10": "datasheets/cubemars_ak_manual.pdf",
}
# Not archived locally: the route by which each reference was verified (no full text read in this repository).
NON_ARCHIVED = {
    "rico2026mechatronics": "ABSTRACT_ONLY (publisher-gated); cited claim limited to the abstract",
    "bls_eia_2026": "WEB_VERIFIED_2026 (specs/sources.csv S14-S15)",
    "filings_2025": "WEB_VERIFIED_2026 (specs/sources.csv S19-S22)",
    "wensing2017proprioceptive": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "seok2015design": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "katz2019mini": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "kenneally2016design": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "lohmeier2009lola": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "field2007process": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "boothroyd2010dfma": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); book, not archived",
    "saltelli2010variance": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "jansen1999analysis": "METADATA_VERIFIED (OpenAlex/DOI 2026-12-10); full text not archived",
    "shapley1953value": "METADATA_VERIFIED (OpenAlex 2026-12-10); book chapter, not archived",
    # cited in the Journal of Engineering Design version only
    "niazi2006product": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "layer2002recent": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "ehrlenspiel2007cost": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "shehab2001manufacturing": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "curran2004review": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "johnson2011importance": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "vanderlaan2008incorporating": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "eddy2020early": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "bertolini2024design": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "zimmermann2017design": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
    "juulnyholm2024multi": "METADATA_VERIFIED (OpenAlex 2026-12-10); JED version; full text not archived",
}


def audit_citations() -> list[dict[str, Any]]:
    bib = (PAPER / "references.bib").read_text(encoding="utf-8")
    keys = sorted(set(re.findall(r"@\w+\{([^,\s]+),", bib)))
    cite_re = r"\\cite(?:t|p|alp|alt)?\{([^}]+)\}"
    cited_in: dict[str, list[str]] = {}
    for label, fname in (("Mechatronics", "manuscript.tex"), ("JED", "manuscript_jed.tex")):
        p = PAPER / fname
        if p.exists():
            for g in re.findall(cite_re, p.read_text(encoding="utf-8")):
                for k in g.split(","):
                    cited_in.setdefault(k.strip(), []).append(label)
    cited = set(cited_in)
    rows = []
    for k in keys:
        if k in ARCHIVES:
            route, ok_route = ARCHIVES[k], (REPO / ARCHIVES[k]).exists()
            if not (REPO / Path(ARCHIVES[k]).parts[0]).exists():  # copy without the third-party archives
                route, ok_route = ARCHIVES[k] + " (archive folder not redistributed in this copy)", True
        elif k in NON_ARCHIVED:
            route, ok_route = NON_ARCHIVED[k], True
        else:
            route, ok_route = "UNMAPPED", False
        rows.append({"bib_key": k, "cited": "/".join(sorted(set(cited_in.get(k, [])))) or "no", "verification": route,
                     "pass": ok_route and k in cited})
    for k in sorted(cited - set(keys)):
        rows.append({"bib_key": k, "cited": True, "verification": "MISSING FROM references.bib", "pass": False})
    return rows


# ---------------------------------------------------------------------------------------------- 5
def audit_assumptions() -> list[dict[str, Any]]:
    m = macros()
    lines = [l for l in (REPO / "docs/assumptions_log.md").read_text(encoding="utf-8").splitlines() if l.startswith("| A")]
    mc_flags = sum(1 for l in lines if [p.strip() for p in l.strip("|").split("|")][2] == "yes")
    supp = (PAPER / "supplementary_material.tex").read_text(encoding="utf-8")
    supp_ids = set(re.findall(r"(?m)^(A\d{3}) &", supp))
    log_ids = {l.strip("|").split("|")[0].strip() for l in lines}
    unc = load_json(RES / "uncertainty_summary.json")
    n_mc = unc["monte_carlo_meta"]["n_perturbed_parameters"]
    return [
        {"check": "assumptions log rows == NumAssumptions", "pass": len(lines) == int(m["NumAssumptions"]), "detail": f"{len(lines)} vs {m['NumAssumptions']}"},
        {"check": "MC-flagged rows == NumAssumptionsMC", "pass": mc_flags == int(m["NumAssumptionsMC"]), "detail": f"{mc_flags} vs {m['NumAssumptionsMC']}"},
        {"check": "every logged assumption appears in Supplementary Table S9", "pass": log_ids <= supp_ids, "detail": f"missing {sorted(log_ids - supp_ids)[:5]}"},
        {"check": "MC parameters == MC-flagged + sourced rates", "pass": n_mc == mc_flags + int(m["NumMCSourced"]),
         "detail": f"{n_mc} vs {mc_flags} + {m['NumMCSourced']}"},
    ]


def _table(rows: list[dict[str, Any]], cols: list[str]) -> list[str]:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(("PASS" if r[c] else "**FAIL**") if c == "pass" else str(r[c]).replace("|", "/") for c in cols) + " |")
    return out


def main() -> int:
    sections = [
        ("1. Macro integrity and compile logs", audit_macro_integrity(), ["check", "pass", "detail"]),
        ("2. Independent recomputation of key results", audit_recomputed_values(), ["macro", "macro_value", "recomputed", "pass"]),
        ("3. Numerals typed into the manuscript prose", audit_hand_typed_numbers(), ["token", "count", "classification", "pass"]),
        ("4. Citations and verification routes", audit_citations(), ["bib_key", "cited", "verification", "pass"]),
        ("5. Assumption reconciliation", audit_assumptions(), ["check", "pass", "detail"]),
    ]
    n_fail = sum(1 for _, rows, _ in sections for r in rows if not r["pass"])
    md = ["# Pre-submission audit", "",
          "Generated by `src/audit_presubmission.py` from the current pipeline outputs. Do not edit by hand.", "",
          f"**Result:** {'PASS' if n_fail == 0 else f'{n_fail} failing check(s)'}", ""]
    for title, rows, cols in sections:
        fails = sum(1 for r in rows if not r["pass"])
        md += [f"## {title}", "", f"{len(rows)} checks, {fails} failing.", ""] + _table(rows, cols) + [""]
        print(f"{title}: {len(rows)} checks, {fails} failing")
        for r in rows:
            if not r["pass"]:
                print("   FAIL:", {k: r[k] for k in cols})
    (REPO / "docs/presubmission_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote docs/presubmission_audit.md ({'PASS' if n_fail == 0 else str(n_fail) + ' failing'})")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
