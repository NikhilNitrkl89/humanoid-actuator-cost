"""Unit tests validating Phase 2 spec files against Ground Rules 2 and 6."""
import csv
from pathlib import Path
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SPECS_DIR = REPO_ROOT / "specs"
SOURCES_CSV = SPECS_DIR / "sources.csv"
SPEC_FILES = [
    SPECS_DIR / "rotary_harmonic.yaml",
    SPECS_DIR / "linear_ballscrew.yaml",
    SPECS_DIR / "qdd_planetary.yaml",
]


def load_sources():
    with open(SOURCES_CSV, newline="", encoding="utf-8") as f:
        return {row["source_id"]: row for row in csv.DictReader(f)}


def iter_tagged_nodes(obj, path=""):
    if isinstance(obj, dict):
        if "tag" in obj and "value" in obj:
            yield path, obj
        else:
            for k, v in obj.items():
                yield from iter_tagged_nodes(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            label = v.get("part_id") or v.get("model") or str(i) if isinstance(v, dict) else str(i)
            yield from iter_tagged_nodes(v, f"{path}[{label}]")


def test_sources_ledger_and_archives():
    """Every source is verified, and its local archive exists. A copy without a whole archive folder (the
    anonymised review copy does not redistribute third-party datasheets) skips the existence check for
    the sources stored in that folder."""
    sources = load_sources()
    assert len(sources) >= 15, "Expected at least 15 verified sources in specs/sources.csv"
    allowed_statuses = {"OPENED_AND_VERIFIED", "WEB_VERIFIED_2026", "USER_VERIFIED_2026"}
    for sid, row in sources.items():
        assert row["verification_status"] in allowed_statuses, f"{sid} not verified: {row['verification_status']}"
        archive_path = REPO_ROOT / row["local_archive"]
        if not (REPO_ROOT / Path(row["local_archive"]).parts[0]).exists():
            continue
        assert archive_path.exists() and archive_path.stat().st_size > 200, (
            f"Missing or empty local archive for {sid}: {archive_path}"
        )


def test_all_config_provenance_tags():
    sources = load_sources()
    config_dir = REPO_ROOT / "config"
    config_files = sorted(config_dir.glob("*.yaml"))
    assert len(config_files) >= 6, "Expected Phase 3-4 config YAML files"
    for cfg_path in config_files:
        with open(cfg_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        for path, node in iter_tagged_nodes(data):
            tag = node["tag"]
            assert tag in {"SOURCED", "DERIVED", "ASSUMED"}, f"Invalid tag {tag} at {cfg_path.name}:{path}"
            assert "units" in node, f"Missing units at {cfg_path.name}:{path}"
            if tag == "SOURCED":
                sid = node.get("source_id")
                assert sid in sources, f"Unknown source_id {sid} at {cfg_path.name}:{path}"
                assert node.get("page_or_table"), f"Missing page_or_table at {cfg_path.name}:{path}"
                assert node.get("exact_printed_value") is not None, f"Missing exact_printed_value at {cfg_path.name}:{path}"
            elif tag == "DERIVED":
                assert node.get("formula"), f"Missing formula at {cfg_path.name}:{path}"
                assert node.get("inputs"), f"Missing inputs at {cfg_path.name}:{path}"
            elif tag == "ASSUMED":
                assert node.get("rationale"), f"Missing rationale at {cfg_path.name}:{path}"
                assert "low" in node and "high" in node, f"Missing low/high range at {cfg_path.name}:{path}"
                val, lo, hi = float(node["value"]), float(node["low"]), float(node["high"])
                assert lo <= val <= hi, f"Value {val} outside [{lo}, {hi}] at {cfg_path.name}:{path}"


def test_all_specs_provenance_tags():
    sources = load_sources()
    for spec_path in SPEC_FILES:
        with open(spec_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        tagged = list(iter_tagged_nodes(data))
        assert len(tagged) >= 20, f"Too few tagged values in {spec_path.name}"
        for path, node in tagged:
            tag = node["tag"]
            assert tag in {"SOURCED", "DERIVED", "ASSUMED"}, f"Invalid tag {tag} at {spec_path.name}:{path}"
            assert "units" in node, f"Missing units at {spec_path.name}:{path}"
            if tag == "SOURCED":
                sid = node.get("source_id")
                assert sid in sources, f"Unknown source_id {sid} at {spec_path.name}:{path}"
                assert node.get("page_or_table"), f"Missing page_or_table at {spec_path.name}:{path}"
                assert node.get("exact_printed_value") is not None, f"Missing exact_printed_value at {spec_path.name}:{path}"
            elif tag == "DERIVED":
                assert node.get("formula"), f"Missing formula at {spec_path.name}:{path}"
                assert node.get("inputs"), f"Missing inputs at {spec_path.name}:{path}"
            elif tag == "ASSUMED":
                assert node.get("rationale"), f"Missing rationale at {spec_path.name}:{path}"
                assert "low" in node and "high" in node, f"Missing low/high range at {spec_path.name}:{path}"
                val, lo, hi = float(node["value"]), float(node["low"]), float(node["high"])
                assert lo <= val <= hi, f"Value {val} outside [{lo}, {hi}] at {spec_path.name}:{path}"


def test_bom_mass_reconciliation():
    buckets = ("precision_machined", "extruded_sheet_laminations", "molded_additive", "cots")
    for spec_path in SPEC_FILES:
        with open(spec_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        bom = data["bom"]
        total_mass = sum(
            float(part["mass_kg"]["value"])
            for b in buckets
            for part in bom[b]
        )
        reconciled = float(bom["reconciled_bom_mass_kg"]["value"])
        assert abs(total_mass - reconciled) < 1e-6, (
            f"{spec_path.name}: summed BOM mass {total_mass:.6f} != reconciled {reconciled:.6f}"
        )

    # Check exact component-level published mass anchors
    rh = yaml.safe_load((SPECS_DIR / "rotary_harmonic.yaml").read_text(encoding="utf-8"))
    rh_parts = {p["part_id"]: p["mass_kg"]["value"] for b in buckets for p in rh["bom"][b]}
    hd_sum = rh_parts["rh_flexspline"] + rh_parts["rh_circular_spline"] + rh_parts["rh_wave_generator_plug"] + rh_parts["rh_wg_elliptical_bearing"]
    assert abs(hd_sum - 0.480) < 1e-6, f"SHG-25-2A sub-parts sum {hd_sum} != 0.480 kg"
    tbm_sum = rh_parts["rh_stator_laminations"] + rh_parts["rh_copper_winding"] + rh_parts["rh_rotor_back_iron"] + rh_parts["rh_ndfeb_magnets"]
    assert abs(tbm_sum - 0.723) < 1e-6, f"TBM2G-08526 sub-parts sum {tbm_sum} != 0.723 kg"

    lin = yaml.safe_load((SPECS_DIR / "linear_ballscrew.yaml").read_text(encoding="utf-8"))
    lin_parts = {p["part_id"]: p["mass_kg"]["value"] for b in buckets for p in lin["bom"][b]}
    nut_sum = lin_parts["lin_ball_screw_nut_body"] + lin_parts["lin_precision_balls_return_pipe"]
    assert abs(nut_sum - 0.580) < 1e-6, f"BNK2010 nut sub-parts sum {nut_sum} != 0.580 kg"

    qdd = yaml.safe_load((SPECS_DIR / "qdd_planetary.yaml").read_text(encoding="utf-8"))
    assert abs(qdd["bom"]["reconciled_bom_mass_kg"]["value"] - qdd["performance"]["total_published_mass_kg"]["value"]) < 1e-6
