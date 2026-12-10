"""Regenerate docs/assumptions_log.md from every ASSUMED node in config/*.yaml and specs/*.yaml.

Each entry records where the parameter is used and whether the cost Monte Carlo perturbs it, so the
counts quoted in the paper (logged entries vs. Monte Carlo parameters) reconcile exactly.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from src.cost_model import load_configs
from src.uncertainty import _collect_uncertain_targets

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "docs" / "assumptions_log.md"

USE_BY_FILE = {
    "rotary_harmonic.yaml": "Component specification",
    "linear_ballscrew.yaml": "Component specification",
    "qdd_planetary.yaml": "Component specification",
    "joint_requirements.yaml": "Joint requirement",
    "design_space.yaml": "Design space",
    "rates_us.yaml": "Cost model",
    "materials.yaml": "Cost model",
    "processes.yaml": "Cost model",
    "cots_pricing.yaml": "Cost model",
    "bom_cost_map.yaml": "Cost model",
    "volumes.yaml": "Cost model",
    "rates_china.yaml": "Region scenario",
    "markup_and_validation.yaml": "Markup and validation",
    "cost_levers.yaml": "Cost levers",
}
FILES = [("specs", f) for f in ("rotary_harmonic.yaml", "linear_ballscrew.yaml", "qdd_planetary.yaml")] + [
    ("config", f) for f in ("joint_requirements.yaml", "design_space.yaml", "rates_us.yaml", "materials.yaml", "processes.yaml",
                            "cots_pricing.yaml", "bom_cost_map.yaml", "volumes.yaml", "rates_china.yaml",
                            "markup_and_validation.yaml", "cost_levers.yaml")]
ID_KEYS = ("part_id", "id", "item_id", "key", "name")


# Internal project-stage labels in config/spec rationale strings, mapped to reader-facing wording.
_INTERNAL_LABELS = [
    ("(Phase 2 gate locked)", "(fixed requirement)"),
    ("in Phase 3/6 sensitivity", "in the design and uncertainty analyses"),
    ("in Phase 3/6", "in the design and uncertainty analyses"),
    ("Phase 3/6", "the design and uncertainty analyses"),
    ("in Phase 3", "in the design model"),
    ("in Phase 6", "in the uncertainty analysis"),
    ("Phase 5", "validation"),
    ("Phase 3", "the design model"),
    ("Phase 2", "the requirement definition"),
    ("per brief the design model requirement", "per the study brief"),
]


def plain_language(text: str) -> str:
    """Replace internal stage labels (e.g. 'Phase 3') in free-text rationales with reader-facing wording."""
    for a, b in _INTERNAL_LABELS:
        text = text.replace(a, b)
    return text


def _fmt(x: Any) -> str:
    if isinstance(x, float):
        return f"{x:g}"
    return str(x)


def _walk(obj: Any, path: str, out: list[dict[str, Any]]) -> None:
    if isinstance(obj, dict):
        if obj.get("tag") == "ASSUMED" and "low" in obj and "high" in obj:
            if "value" in obj:
                nominal = _fmt(obj["value"])
            elif "tiers" in obj:
                tiers = "; ".join(f"q{t['qty']}=${t['unit_usd']}" for t in obj["tiers"][:3])
                nominal = f"1.0x ({tiers})"
            else:
                nominal = "1.0x"
            out.append({"path": path, "nominal": nominal, "low": _fmt(obj["low"]), "high": _fmt(obj["high"]),
                        "units": obj.get("units", "multiplier" if "tiers" in obj else ""),
                        "rationale": " ".join(str(obj.get("rationale", obj.get("description", ""))).split())})
        for k, v in obj.items():
            if k == "tiers":
                continue
            _walk(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            tag = next((str(v[k]) for k in ID_KEYS if isinstance(v, dict) and k in v and isinstance(v[k], str)), str(i))
            _walk(v, f"{path}[{tag}]", out)


def collect() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    # The MC targets are matched onto the freshly parsed YAML by key path (they are different objects).
    mc_paths = {t[2] for t in _collect_uncertain_targets(load_configs("US"))}
    for folder, fname in FILES:
        data = yaml.safe_load((REPO / folder / fname).read_text(encoding="utf-8"))
        found: list[dict[str, Any]] = []
        _walk(data, "", found)
        for r in found:
            r["file"] = fname
            r["use"] = USE_BY_FILE[fname]
            rows.append(r)
    # A cost-model entry is in the Monte Carlo when its key path matches one of the MC target paths.
    mc_suffixes = {p.split(".", 1)[1] if "." in p else p for p in mc_paths}
    from src.uncertainty import LEVER_ONLY_KEYS
    for r in rows:
        r["in_mc"] = r["use"] == "Cost model" and _path_key(r["path"]) in {_path_key(s) for s in mc_suffixes}
        if r["use"] == "Cost model" and not r["in_mc"] and any(k in r["path"] for k in LEVER_ONLY_KEYS):
            r["use"] = "Cost levers"
    return rows


def _path_key(p: str) -> str:
    """Normalise list indices so YAML-walk paths ([part_id]) and MC paths ([index]) compare on keys only."""
    import re
    return re.sub(r"\[[^\]]*\]", "[]", p)


def main() -> None:
    rows = collect()
    by_use = Counter(r["use"] for r in rows)
    n_mc_logged = sum(r["in_mc"] for r in rows)
    lines = [
        "# Assumptions Log",
        "",
        "Generated by `src/build_assumptions_log.py` from every `ASSUMED` node (with low/high bounds) in `config/*.yaml`"
        " and `specs/*.yaml`. Do not edit by hand.",
        "",
        f"- **Logged `ASSUMED` entries:** {len(rows)} ("
        + ", ".join(f"{k}: {v}" for k, v in sorted(by_use.items(), key=lambda kv: -kv[1])) + ")",
        f"- **Perturbed by the cost Monte Carlo:** {n_mc_logged} logged cost-model entries (column *MC*), plus four `SOURCED`"
        " wage/electricity rates varied by ±10%. Component-specification, requirement and design-space entries act through"
        " the design optimizer and the structural scenarios; region entries through the China scenario; validation entries"
        " (benchmark SKU volumes) through the validation; lever entries through the cost-lever analysis.",
        "",
        "| ID | Use | MC | File / Key | Nominal | Low | High | Units | Rationale |",
        "| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :--- | :--- |",
    ]
    for i, r in enumerate(rows, start=1):
        rat = plain_language(r["rationale"]).replace("|", "/")
        lines.append(f"| A{i:03d} | {r['use']} | {'yes' if r['in_mc'] else ''} | `{r['file']}:{r['path']}` | {r['nominal']} | {r['low']} | "
                     f"{r['high']} | {r['units']} | {rat} |")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(rows)} entries, {n_mc_logged} in MC; {dict(by_use)}")


if __name__ == "__main__":
    main()
