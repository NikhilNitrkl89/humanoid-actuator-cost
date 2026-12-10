"""Process-Based Cost Modeling (PBCM) engine for humanoid robot actuators.

Implements:
- Hemsen et al. (2023, L22) machine-hour-rate & dynamic equipment allocation PBCM.
- Endogenous manufacturing route selection & exact process switch-over volume V* solver
  (billet CNC -> HPDC/forging + finish CNC; laser -> progressive stamping; SLS -> injection molding;
  manual bench -> automated assembly & EOL test).
- Explicit 4-bucket BOM attribution (precision_machined, extruded_sheet_laminations,
  molded_additive, cots) + explicit Assembly & EOL Test + explicit Scrap + itemized
  Electromagnetic Safety Holding Brake add-on.
- Zero double counting: PBCM custom parts use tooling amortization + process switch-over ONLY;
  Wright's law applies ONLY to COTS items beyond their highest published distributor tier.
- Zero hardcoded rates or part mappings: every rate, tier, material price, and mapping
  is loaded from config/*.yaml.
"""
from __future__ import annotations

import copy
import csv
import json
import math
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
RESULTS_DIR = REPO_ROOT / "results"
BUCKETS = (
    "precision_machined",
    "extruded_sheet_laminations",
    "molded_additive",
    "cots",
)


def val(node: Any) -> float:
    """Extract numeric value from a tagged YAML dict or raw scalar."""
    if isinstance(node, dict) and "value" in node:
        return float(node["value"])
    return float(node)


def load_configs(region: str = "US", config_dir: Path = CONFIG_DIR) -> dict[str, Any]:
    """Load all Phase 4 YAML configuration files into a single structured dict."""
    rate_file = "rates_us.yaml" if region.upper() == "US" else "rates_china.yaml"
    return {
        "region_code": region.upper(),
        "volumes": yaml.safe_load((config_dir / "volumes.yaml").read_text(encoding="utf-8")),
        "rates": yaml.safe_load((config_dir / rate_file).read_text(encoding="utf-8")),
        "materials": yaml.safe_load((config_dir / "materials.yaml").read_text(encoding="utf-8")),
        "processes": yaml.safe_load((config_dir / "processes.yaml").read_text(encoding="utf-8")),
        "cots": yaml.safe_load((config_dir / "cots_pricing.yaml").read_text(encoding="utf-8")),
        "bom_map": yaml.safe_load((config_dir / "bom_cost_map.yaml").read_text(encoding="utf-8")),
    }


def _interp_schedule_log(schedule: dict[int | str, float], volume: float) -> float:
    """Log-linear interpolation over a volume-keyed schedule (exact at anchors, clamped outside)."""
    pts = sorted((float(k), float(v)) for k, v in schedule.items())
    if volume <= pts[0][0]:
        return pts[0][1]
    if volume >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        if x0 <= volume <= x1:
            if abs(volume - x0) < 1e-12:
                return y0
            if abs(volume - x1) < 1e-12:
                return y1
            t = (math.log(volume) - math.log(x0)) / (math.log(x1) - math.log(x0))
            return y0 + t * (y1 - y0)
    return pts[-1][1]


def get_shifts(volume: float, volumes_cfg: dict[str, Any]) -> int:
    """Piecewise-constant shift schedule anchored at config/volumes.yaml shifts_by_volume.

    Exact at all anchor points; transitions at geometric midpoints between shift tiers.
    """
    pts = sorted((float(k), int(v)) for k, v in volumes_cfg["volumes"]["shifts_by_volume"].items())
    for idx, (xv, sh) in enumerate(pts):
        if abs(volume - xv) < 1e-9:
            return sh
    # Use geometric midpoints where shift count changes
    for (x0, s0), (x1, s1) in zip(pts[:-1], pts[1:]):
        if volume <= x0:
            return s0
        if x0 < volume < x1:
            if s0 == s1:
                return s0
            mid = math.sqrt(x0 * x1)
            return s0 if volume < mid else s1
    return pts[-1][1]


def get_batch_size(volume: float, volumes_cfg: dict[str, Any]) -> float:
    """Manufacturing batch/lot size as a smooth function of annual volume."""
    return _interp_schedule_log(volumes_cfg["volumes"]["batch_size_schedule"], volume)


def get_material_price_usd_kg(material_key: str, volume: float, materials_cfg: dict[str, Any]) -> float:
    """Material stock price (USD/kg) adjusted for volume bulk discount (Hemsen L22 p. 118)."""
    base_price = val(materials_cfg["materials"][material_key]["price_usd_kg"])
    disc = _interp_schedule_log(materials_cfg["material_volume_discount"], volume)
    return base_price * disc


def compute_annual_fixed_machine_cost(equip_cfg: dict[str, Any], rates_cfg: dict[str, Any]) -> float:
    """Annual fixed cost of one machine (USD/yr) per Hemsen et al. (2023, L22 Eqs. 2-6)."""
    fac = rates_cfg["facility_and_capital"]
    capex = val(equip_cfg["capex_usd"]) * val(fac["equipment_capex_regional_factor"])
    life = val(equip_cfg["life_years"])
    maint = val(equip_cfg["maint_rate_yr"])
    area = val(equip_cfg["area_m2"])
    r_int = val(fac["imputed_interest_rate"])
    space_rate = val(fac["floor_space_usd_m2_yr"])

    depreciation = capex / life
    imputed_interest = 0.5 * capex * r_int
    maintenance = capex * maint
    floor_space = area * space_rate
    return depreciation + imputed_interest + maintenance + floor_space


def compute_step_conversion_cost_per_actuator(
    step_cfg: dict[str, Any],
    equip_cfg: dict[str, Any],
    rates_cfg: dict[str, Any],
    volumes_cfg: dict[str, Any],
    annual_volume: float,
    subpart_count: int,
    yield_rate: float,
    cycle_mass_scale: float,
) -> dict[str, float]:
    """Compute machine, energy, and direct labor cost per good actuator for one process step."""
    fac = rates_cfg["facility_and_capital"]
    labor = rates_cfg["labor"]

    shifts = get_shifts(annual_volume, volumes_cfg)
    h_shift = val(fac["hours_per_shift_year"])
    u_max = val(fac["max_equipment_utilization"])
    u_shared = val(fac["shared_jobshop_utilization"])
    elec_rate = val(fac["electricity_usd_kwh"])

    t_cycle_min = val(step_cfg["cycle_min"]) * cycle_mass_scale
    t_setup_min = float(step_cfg["setup_min"])
    batch_size = get_batch_size(annual_volume, volumes_cfg)

    n_started_yr = (annual_volume * subpart_count) / yield_rate
    n_batches_yr = max(1.0, n_started_yr / batch_size)

    run_hours_yr = (n_started_yr * t_cycle_min) / 60.0
    setup_hours_yr = (n_batches_yr * t_setup_min) / 60.0
    total_hours_yr = run_hours_yr + setup_hours_yr

    t_avail_yr = shifts * h_shift * u_max
    c_fix_yr = compute_annual_fixed_machine_cost(equip_cfg, rates_cfg)

    n_frac = total_hours_yr / t_avail_yr
    if equip_cfg.get("shared_at_low_vol", True) and n_frac < 1.0:
        t_shared_yr = shifts * h_shift * u_shared
        annual_machine_fixed = c_fix_yr * (total_hours_yr / t_shared_yr)
        machines_used = n_frac
    else:
        n_machines = max(1, math.ceil(n_frac))
        annual_machine_fixed = n_machines * c_fix_yr
        machines_used = float(n_machines)

    annual_energy = total_hours_yr * val(equip_cfg["power_kw"]) * elec_rate

    role_key = f"{equip_cfg['labor_role']}_base_usd_hr"
    loaded_wage = val(labor[role_key]) * val(labor["burden_multiplier"])
    op_ratio = val(equip_cfg["operator_ratio"])
    # Setup requires 1.0 operator; steady run requires op_ratio operators per machine
    annual_labor = (run_hours_yr * op_ratio + setup_hours_yr * 1.0) * loaded_wage

    return {
        "machine_usd": annual_machine_fixed / annual_volume,
        "energy_usd": annual_energy / annual_volume,
        "labor_usd": annual_labor / annual_volume,
        "hours_per_actuator": total_hours_yr / annual_volume,
        "machines_used": machines_used,
    }


def evaluate_custom_route(
    route_cfg: dict[str, Any],
    base_material_key: str,
    total_part_mass_kg: float,
    ref_mass_kg: float,
    subpart_count: int,
    annual_volume: float,
    configs: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate one manufacturing route (low_vol or high_vol) for a custom part.

    Separates good-unit bucket cost (y = 1.0) from explicit yield-loss scrap cost (actual - good).
    """
    rates_cfg = configs["rates"]
    volumes_cfg = configs["volumes"]
    materials_cfg = configs["materials"]
    processes_cfg = configs["processes"]
    pbcm_params = configs["bom_map"]["pbcm_model_params"]

    mat_key = route_cfg.get("material_override") or base_material_key
    mat_price = get_material_price_usd_kg(mat_key, annual_volume, materials_cfg)
    has_scrap_credit = bool(materials_cfg["materials"][mat_key].get("scrap_credit", False))
    scrap_rec = val(materials_cfg["scrap_recovery_credit_fraction"]) if has_scrap_credit else 0.0

    btf = val(route_cfg["btf"])
    y_rate = val(route_cfg["yield_rate"])
    tooling_base = val(route_cfg["tooling_usd"]) * val(rates_cfg["facility_and_capital"]["tooling_cost_regional_factor"])
    die_life = float(route_cfg["die_life_units"])
    horizon_yr = val(volumes_cfg["volumes"]["program_horizon_years"])
    n_cum = annual_volume * horizon_yr

    # Cycle time scales weakly with individual subpart mass vs reference mass
    alpha = val(pbcm_params["cycle_time_mass_exponent"])
    s_min = val(pbcm_params["min_cycle_mass_scale"])
    s_max = val(pbcm_params["max_cycle_mass_scale"])
    subpart_mass = total_part_mass_kg / max(1, subpart_count)
    raw_scale = (subpart_mass / ref_mass_kg) ** alpha if (subpart_mass > 0 and ref_mass_kg > 0) else 1.0
    cycle_mass_scale = max(s_min, min(s_max, raw_scale))

    # Material cost: good-unit (including net BTF swarf/kerf) vs actual (including yield rejects)
    mat_good = total_part_mass_kg * mat_price * (btf - scrap_rec * max(0.0, btf - 1.0))
    # Rejected whole parts lose full mat_good per rejected unit, minus scrap credit on finished part mass
    mat_actual = (mat_good / y_rate) - scrap_rec * total_part_mass_kg * mat_price * ((1.0 / y_rate) - 1.0)

    # Tooling amortization over cumulative volume N_cum, replacing dies when started parts > die_life
    if tooling_base > 0.0:
        n_dies_good = max(1, math.ceil((n_cum * subpart_count) / die_life))
        n_dies_actual = max(1, math.ceil((n_cum * subpart_count / y_rate) / die_life))
        tool_good = (n_dies_good * tooling_base) / n_cum
        tool_actual = (n_dies_actual * tooling_base) / n_cum
    else:
        tool_good = 0.0
        tool_actual = 0.0

    # Machine + energy + direct labor across all process steps (evaluated at y=1.0 and actual y)
    mach_good = energy_good = labor_good = 0.0
    mach_act = energy_act = labor_act = 0.0
    for step in route_cfg["steps"]:
        equip_cfg = processes_cfg["equipment"][step["equip"]]
        g = compute_step_conversion_cost_per_actuator(
            step, equip_cfg, rates_cfg, volumes_cfg, annual_volume, subpart_count, 1.0, cycle_mass_scale
        )
        a = compute_step_conversion_cost_per_actuator(
            step, equip_cfg, rates_cfg, volumes_cfg, annual_volume, subpart_count, y_rate, cycle_mass_scale
        )
        mach_good += g["machine_usd"]
        energy_good += g["energy_usd"]
        labor_good += g["labor_usd"]
        mach_act += a["machine_usd"]
        energy_act += a["energy_usd"]
        labor_act += a["labor_usd"]

    good_total = mat_good + mach_good + energy_good + labor_good + tool_good
    actual_total = mat_actual + mach_act + energy_act + labor_act + tool_actual
    scrap_usd = max(0.0, actual_total - good_total)

    return {
        "route_name": route_cfg["name"],
        "material_used": mat_key,
        "good_total_usd": good_total,
        "scrap_usd": scrap_usd,
        "total_usd": actual_total,
        "material_usd": mat_good,
        "machine_usd": mach_good + energy_good,
        "labor_usd": labor_good,
        "tooling_usd": tool_good,
        "yield_rate": y_rate,
        "cycle_mass_scale": cycle_mass_scale,
    }


def evaluate_cots_item(
    cots_key: str,
    annual_volume: float,
    configs: dict[str, Any],
    qty_mult: float = 1.0,
) -> dict[str, Any]:
    """Price a COTS item using published distributor tiers + Wright's law ONLY beyond Q_max."""
    item = configs["cots"]["cots_items"][cots_key]
    volumes_cfg = configs["volumes"]
    rates_cfg = configs["rates"]

    horizon_yr = val(volumes_cfg["volumes"]["program_horizon_years"])
    b = val(volumes_cfg["volumes"]["cots_wright_learning_rate_b"])
    reg_factor = val(rates_cfg["facility_and_capital"]["cots_regional_factor"])
    # Purchase-quantity convention: contract pricing on program (cumulative) quantity by default;
    # 'annual' prices tiers at the annual call-off quantity (structural scenario, src/structural_scenarios.py)
    basis = volumes_cfg["volumes"].get("cots_quantity_basis", "cumulative")
    n_cum = annual_volume * (1.0 if basis == "annual" else horizon_yr)

    tiers = sorted((float(t["qty"]), float(t["unit_usd"])) for t in item["tiers"])
    q_min, p_min = tiers[0]
    q_max, p_max = tiers[-1]
    floor_frac = val(item["floor_fraction_of_max_tier"])

    regime = "published_tier_interp"
    if n_cum <= q_min:
        unit_us = p_min
        regime = "published_tier_min"
    elif n_cum <= q_max:
        unit_us = p_max
        for (q0, p0), (q1, p1) in zip(tiers[:-1], tiers[1:]):
            if q0 <= n_cum <= q1:
                if abs(n_cum - q0) < 1e-12:
                    unit_us = p0
                elif abs(n_cum - q1) < 1e-12:
                    unit_us = p1
                else:
                    frac = (math.log(n_cum) - math.log(q0)) / (math.log(q1) - math.log(q0))
                    unit_us = math.exp(math.log(p0) + frac * (math.log(p1) - math.log(p0)))
                break
    else:
        exp_b = math.log(b, 2)
        raw_extrap = p_max * ((n_cum / q_max) ** exp_b)
        floor_usd = floor_frac * p_max
        if raw_extrap <= floor_usd:
            unit_us = floor_usd
            regime = "wright_floor_bound"
        else:
            unit_us = raw_extrap
            regime = "wright_beyond_published"

    total_usd = unit_us * reg_factor * qty_mult
    return {
        "cots_key": cots_key,
        "unit_us_usd": unit_us,
        "total_usd": total_usd,
        "n_cum": n_cum,
        "regime": regime,
    }


def evaluate_brake_usd(torque_nm: float, annual_volume: float, configs: dict[str, Any]) -> float:
    """Price a spring-applied holding brake of motor-side rating torque_nm (N*m).

    Log-log interpolation in holding torque between the two priced brake anchors
    (config/cots_pricing.yaml brake_scaling), evaluated at the same annual volume so that
    published tiers, Wright extrapolation and OEM floors are inherited consistently.
    """
    bs = configs["cots"]["brake_scaling"]
    t_lo, t_hi = float(bs["light_rating_nm"]), float(bs["heavy_rating_nm"])
    p_lo = evaluate_cots_item(bs["light_key"], annual_volume, configs)["total_usd"]
    p_hi = evaluate_cots_item(bs["heavy_key"], annual_volume, configs)["total_usd"]
    beta = math.log(p_hi / p_lo) / math.log(t_hi / t_lo)
    return p_lo * (max(torque_nm, 1e-6) / t_lo) ** beta


def electronics_qty_multipliers(current_a_rms: float | None, configs: dict[str, Any]) -> dict[str, float]:
    """Quantity multipliers for current-carrying inverter COTS lines given the required peak phase current."""
    if current_a_rms is None:
        return {}
    es = configs["cots"]["electronics_scaling"]
    i_ref = val(es["inverter_reference_current_a_rms"])
    x = val(es["pcb_current_scaling_exponent"])
    r = max(1.0, float(current_a_rms) / i_ref)
    return {"foc_mosfets_12x": r, "foc_pcb_fab_passives_connectors": r ** x}


def evaluate_assembly_route(
    route_cfg: dict[str, Any],
    bom_good_plus_part_scrap_usd: float,
    annual_volume: float,
    configs: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate Assembly & EOL Test conversion, tooling, and EOL reject scrap."""
    rates_cfg = configs["rates"]
    volumes_cfg = configs["volumes"]
    processes_cfg = configs["processes"]
    eol_loss_frac = val(configs["bom_map"]["pbcm_model_params"]["eol_reject_bom_loss_fraction"])

    y_eol = val(route_cfg["yield_rate"])
    tooling_base = val(route_cfg["tooling_usd"]) * val(rates_cfg["facility_and_capital"]["tooling_cost_regional_factor"])
    die_life = float(route_cfg["die_life_units"])
    horizon_yr = val(volumes_cfg["volumes"]["program_horizon_years"])
    n_cum = annual_volume * horizon_yr

    n_dies_good = max(1, math.ceil(n_cum / die_life)) if tooling_base > 0 else 0
    n_dies_act = max(1, math.ceil((n_cum / y_eol) / die_life)) if tooling_base > 0 else 0
    tool_good = (n_dies_good * tooling_base) / n_cum
    tool_act = (n_dies_act * tooling_base) / n_cum

    mach_g = ener_g = lab_g = 0.0
    mach_a = ener_a = lab_a = 0.0
    for step in route_cfg["steps"]:
        equip_cfg = processes_cfg["equipment"][step["equip"]]
        g = compute_step_conversion_cost_per_actuator(
            step, equip_cfg, rates_cfg, volumes_cfg, annual_volume, 1, 1.0, 1.0
        )
        a = compute_step_conversion_cost_per_actuator(
            step, equip_cfg, rates_cfg, volumes_cfg, annual_volume, 1, y_eol, 1.0
        )
        mach_g += g["machine_usd"]
        ener_g += g["energy_usd"]
        lab_g += g["labor_usd"]
        mach_a += a["machine_usd"]
        ener_a += a["energy_usd"]
        lab_a += a["labor_usd"]

    asm_good = mach_g + ener_g + lab_g + tool_good
    asm_act = mach_a + ener_a + lab_a + tool_act
    # Explicit EOL scrap: re-run assembly/test conversion + unrecoverable BOM fraction on failed units
    eol_bom_scrap = ((1.0 / y_eol) - 1.0) * eol_loss_frac * bom_good_plus_part_scrap_usd
    asm_scrap = max(0.0, asm_act - asm_good) + eol_bom_scrap

    return {
        "route_name": route_cfg["name"],
        "good_total_usd": asm_good,
        "scrap_usd": asm_scrap,
        "total_usd": asm_good + asm_scrap,
        "machine_usd": mach_g + ener_g,
        "labor_usd": lab_g,
        "tooling_usd": tool_good,
        "yield_rate": y_eol,
    }


def solve_process_switchover(
    eval_low_fn,
    eval_high_fn,
    v_min: float = 10.0,
    v_max: float = 2_000_000.0,
    n_grid: int = 400,
) -> dict[str, Any]:
    """Find exact endogenous switch-over volume V* where high_vol cost <= low_vol cost."""
    log_min = math.log10(v_min)
    log_max = math.log10(v_max)
    grid = [10.0 ** (log_min + (log_max - log_min) * i / (n_grid - 1)) for i in range(n_grid)]

    prev_v = grid[0]
    prev_diff = eval_high_fn(prev_v)["total_usd"] - eval_low_fn(prev_v)["total_usd"]
    if prev_diff <= 0.0:
        return {
            "switches": True,
            "v_star_yr": prev_v,
            "cost_at_v_star_usd": eval_high_fn(prev_v)["total_usd"],
            "note": f"high_vol cheaper even at V={prev_v:.0f}/yr",
        }

    for cur_v in grid[1:]:
        cur_diff = eval_high_fn(cur_v)["total_usd"] - eval_low_fn(cur_v)["total_usd"]
        if cur_diff <= 0.0:
            lo, hi = prev_v, cur_v
            for _ in range(40):
                mid = math.sqrt(lo * hi)
                d_mid = eval_high_fn(mid)["total_usd"] - eval_low_fn(mid)["total_usd"]
                if d_mid <= 0.0:
                    hi = mid
                else:
                    lo = mid
                if (hi - lo) / max(lo, 1.0) < 1e-4:
                    break
            v_star = math.sqrt(lo * hi)
            c_low = eval_low_fn(v_star)["total_usd"]
            c_high = eval_high_fn(v_star)["total_usd"]
            return {
                "switches": True,
                "v_star_yr": v_star,
                "cost_at_v_star_usd": 0.5 * (c_low + c_high),
                "note": "Exact endogenous crossover solved",
            }
        prev_v, prev_diff = cur_v, cur_diff

    return {
        "switches": False,
        "v_star_yr": None,
        "cost_at_v_star_usd": None,
        "note": f"low_vol remains cheaper up to V={v_max:,.0f}/yr",
    }


def evaluate_actuator_bom(
    topology: str,
    scaled_bom: dict[str, list[dict[str, Any]]],
    annual_volume: float,
    configs: dict[str, Any],
    part_map_override: dict[str, Any] | None = None,
    include_assembly: bool = True,
) -> dict[str, Any]:
    """Evaluate complete should-cost for one actuator BOM at one annual production volume.

    Reusable for both Phase 4 normalized actuators and Phase 5 unscaled commercial baselines.
    """
    topo_map = configs["bom_map"]["topologies"][topology]
    part_map = copy.deepcopy(topo_map["parts"])
    if part_map_override:
        part_map.update(part_map_override)

    # Design-specific cost attributes carried with the BOM (written by src/normalization.py):
    #   inverter_current_a_rms -> current-scaled MOSFET / PCB quantities (identical rule for all topologies)
    #   brake_torque_nm        -> brake priced by holding torque (identical rule for all topologies)
    #   part_substitutions     -> replace a COTS part's items (structural scenarios)
    #   extra_cots             -> additional COTS lines (e.g., knee pivot bearing of a linkage-driven knee)
    cost_design = scaled_bom.get("cost_design") or {}
    qty_scale: dict[str, float] = dict(electronics_qty_multipliers(cost_design.get("inverter_current_a_rms"), configs))
    for k, m in (cost_design.get("cots_qty_scale") or {}).items():
        qty_scale[k] = qty_scale.get(k, 1.0) * float(m)
    for pid, items in (cost_design.get("part_substitutions") or {}).items():
        part_map[pid] = {"kind": "cots", "items": items}

    processes_cfg = configs["processes"]
    horizon_yr = val(configs["volumes"]["volumes"]["program_horizon_years"])

    bucket_good: dict[str, float] = {b: 0.0 for b in BUCKETS}
    part_scrap_total = 0.0
    custom_mat_total = 0.0
    custom_mach_total = 0.0
    custom_labor_total = 0.0
    custom_tool_total = 0.0
    part_details: list[dict[str, Any]] = []

    for bucket in BUCKETS:
        for part in scaled_bom.get(bucket, []):
            pid = part["part_id"]
            mass_kg = float(part.get("normalized_mass_kg", part.get("baseline_mass_kg", 0.0)))
            spec = part_map[pid]

            if spec["kind"] == "custom":
                tmpl = processes_cfg["route_templates"][spec["route_template"]]
                sub_cnt = int(spec.get("subpart_count", 1))
                low_res = evaluate_custom_route(
                    tmpl["low_vol"], spec["material"], mass_kg, float(spec["ref_mass_kg"]), sub_cnt, annual_volume, configs
                )
                high_res = evaluate_custom_route(
                    tmpl["high_vol"], spec["material"], mass_kg, float(spec["ref_mass_kg"]), sub_cnt, annual_volume, configs
                )
                if high_res["total_usd"] < low_res["total_usd"]:
                    chosen, regime = high_res, "high_vol"
                else:
                    chosen, regime = low_res, "low_vol"

                bucket_good[bucket] += chosen["good_total_usd"]
                part_scrap_total += chosen["scrap_usd"]
                custom_mat_total += chosen["material_usd"]
                custom_mach_total += chosen["machine_usd"]
                custom_labor_total += chosen["labor_usd"]
                custom_tool_total += chosen["tooling_usd"]

                part_details.append(
                    {
                        "part_id": pid,
                        "name": part.get("name", pid),
                        "bucket": bucket,
                        "kind": "custom",
                        "mass_kg": mass_kg,
                        "chosen_regime": regime,
                        "route_name": chosen["route_name"],
                        "good_usd": chosen["good_total_usd"],
                        "scrap_usd": chosen["scrap_usd"],
                        "total_usd": chosen["total_usd"],
                        "material_usd": chosen["material_usd"],
                        "machine_usd": chosen["machine_usd"],
                        "labor_usd": chosen["labor_usd"],
                        "tooling_usd": chosen["tooling_usd"],
                    }
                )
            elif spec["kind"] == "cots":
                cots_sum = 0.0
                regimes = []
                for entry in spec["items"]:
                    q = float(entry.get("qty_mult", 1.0)) * qty_scale.get(entry["cots_key"], 1.0)
                    c_res = evaluate_cots_item(entry["cots_key"], annual_volume, configs, q)
                    cots_sum += c_res["total_usd"]
                    regimes.append(f"{entry['cots_key']}:{c_res['regime']}")
                bucket_good[bucket] += cots_sum
                part_details.append(
                    {
                        "part_id": pid,
                        "name": part.get("name", pid),
                        "bucket": bucket,
                        "kind": "cots",
                        "mass_kg": mass_kg,
                        "chosen_regime": "; ".join(regimes),
                        "route_name": "COTS",
                        "good_usd": cots_sum,
                        "scrap_usd": 0.0,
                        "total_usd": cots_sum,
                        "material_usd": 0.0,
                        "machine_usd": 0.0,
                        "labor_usd": 0.0,
                        "tooling_usd": 0.0,
                    }
                )
            else:
                raise ValueError(f"Unknown part kind {spec['kind']} for {pid}")

    for extra in cost_design.get("extra_cots") or []:
        cots_sum = 0.0
        for entry in extra["items"]:
            cots_sum += evaluate_cots_item(entry["cots_key"], annual_volume, configs, float(entry.get("qty_mult", 1.0)))["total_usd"]
        bucket_good["cots"] += cots_sum
        part_details.append(
            {
                "part_id": extra["part_id"],
                "name": extra.get("name", extra["part_id"]),
                "bucket": "cots",
                "kind": "cots",
                "mass_kg": float(extra.get("mass_kg", 0.0)),
                "chosen_regime": "extra_cots",
                "route_name": "COTS",
                "good_usd": cots_sum,
                "scrap_usd": 0.0,
                "total_usd": cots_sum,
                "material_usd": 0.0,
                "machine_usd": 0.0,
                "labor_usd": 0.0,
                "tooling_usd": 0.0,
            }
        )

    bom_subtotal_with_part_scrap = sum(bucket_good.values()) + part_scrap_total

    if include_assembly:
        asm_tmpl = processes_cfg["assembly_and_test"][topology]
        asm_low = evaluate_assembly_route(asm_tmpl["low_vol"], bom_subtotal_with_part_scrap, annual_volume, configs)
        asm_high = evaluate_assembly_route(asm_tmpl["high_vol"], bom_subtotal_with_part_scrap, annual_volume, configs)
        if asm_high["total_usd"] < asm_low["total_usd"]:
            asm_chosen, asm_regime = asm_high, "high_vol"
        else:
            asm_chosen, asm_regime = asm_low, "low_vol"
        asm_good_usd = asm_chosen["good_total_usd"]
        asm_scrap_usd = asm_chosen["scrap_usd"]
        asm_route_name = asm_chosen["route_name"]
        asm_mach_usd = asm_chosen["machine_usd"]
        asm_labor_usd = asm_chosen["labor_usd"]
        asm_tool_usd = asm_chosen["tooling_usd"]
    else:
        asm_regime = "excluded"
        asm_route_name = "Excluded"
        asm_good_usd = asm_scrap_usd = asm_mach_usd = asm_labor_usd = asm_tool_usd = 0.0

    total_scrap_usd = part_scrap_total + asm_scrap_usd
    total_excl_brake = sum(bucket_good.values()) + asm_good_usd + total_scrap_usd

    brake_key = topo_map["brake_cots_key"]
    if cost_design.get("brake_torque_nm") is not None:
        brake_usd = evaluate_brake_usd(float(cost_design["brake_torque_nm"]), annual_volume, configs)
        brake_key = f"brake_{float(cost_design['brake_torque_nm']):.2f}Nm_interp"
    else:
        brake_usd = evaluate_cots_item(brake_key, annual_volume, configs, qty_mult=1.0)["total_usd"]
    total_incl_brake = total_excl_brake + brake_usd

    return {
        "topology": topology,
        "region": configs["region_code"],
        "annual_volume": annual_volume,
        "cumulative_volume": annual_volume * horizon_yr,
        "precision_machined_usd": bucket_good["precision_machined"],
        "extruded_sheet_laminations_usd": bucket_good["extruded_sheet_laminations"],
        "molded_additive_usd": bucket_good["molded_additive"],
        "cots_usd": bucket_good["cots"],
        "assembly_eol_usd": asm_good_usd,
        "assembly_regime": asm_regime,
        "assembly_route_name": asm_route_name,
        "part_scrap_usd": part_scrap_total,
        "eol_scrap_usd": asm_scrap_usd,
        "scrap_usd": total_scrap_usd,
        "total_excl_brake_usd": total_excl_brake,
        "brake_addon_usd": brake_usd,
        "brake_cots_key": brake_key,
        "total_incl_brake_usd": total_incl_brake,
        # Resource-factor subtotals (for manufacturing cost structure insights)
        "factor_material_usd": custom_mat_total,
        "factor_machine_energy_usd": custom_mach_total + asm_mach_usd,
        "factor_direct_labor_usd": custom_labor_total + asm_labor_usd,
        "factor_tooling_usd": custom_tool_total + asm_tool_usd,
        "factor_cots_excl_brake_usd": bucket_good["cots"],
        "part_details": part_details,
    }


def compute_all_switchovers(
    normalized_data: dict[str, Any],
    configs: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute exact endogenous switch-over volumes V* for every custom part and assembly route."""
    processes_cfg = configs["processes"]
    horizon_yr = val(configs["volumes"]["volumes"]["program_horizon_years"])
    volumes = [float(v) for v in configs["volumes"]["volumes"]["annual_actuator_volumes"]]
    rows: list[dict[str, Any]] = []

    for topo, act in normalized_data["actuators"].items():
        part_map = configs["bom_map"]["topologies"][topo]["parts"]
        for bucket in ("precision_machined", "extruded_sheet_laminations", "molded_additive"):
            for part in act["scaled_bom"][bucket]:
                pid = part["part_id"]
                mass_kg = float(part["normalized_mass_kg"])
                spec = part_map[pid]
                tmpl = processes_cfg["route_templates"][spec["route_template"]]
                sub_cnt = int(spec.get("subpart_count", 1))

                def ev_low(v, _t=tmpl, _s=spec, _m=mass_kg, _k=sub_cnt):
                    return evaluate_custom_route(
                        _t["low_vol"], _s["material"], _m, float(_s["ref_mass_kg"]), _k, v, configs
                    )

                def ev_high(v, _t=tmpl, _s=spec, _m=mass_kg, _k=sub_cnt):
                    return evaluate_custom_route(
                        _t["high_vol"], _s["material"], _m, float(_s["ref_mass_kg"]), _k, v, configs
                    )

                sw = solve_process_switchover(ev_low, ev_high)
                active_by_v = {
                    int(v): ("high_vol" if ev_high(v)["total_usd"] < ev_low(v)["total_usd"] else "low_vol")
                    for v in volumes
                }
                rows.append(
                    {
                        "topology": topo,
                        "part_id": pid,
                        "bucket": bucket,
                        "route_template": spec["route_template"],
                        "low_vol_route": tmpl["low_vol"]["name"],
                        "high_vol_route": tmpl["high_vol"]["name"],
                        "v_star_yr": round(sw["v_star_yr"], 1) if sw["v_star_yr"] is not None else "",
                        "n_cum_star": round(sw["v_star_yr"] * horizon_yr, 0) if sw["v_star_yr"] is not None else "",
                        "cost_at_v_star_usd": round(sw["cost_at_v_star_usd"], 2) if sw["cost_at_v_star_usd"] is not None else "",
                        "route_v100": active_by_v[100],
                        "route_v1000": active_by_v[1000],
                        "route_v10000": active_by_v[10000],
                        "route_v100000": active_by_v[100000],
                        "route_v1000000": active_by_v[1000000],
                        "note": sw["note"],
                    }
                )

        # Assembly & EOL Test endogenous switch-over (using volume-dependent BOM cost)
        asm_tmpl = processes_cfg["assembly_and_test"][topo]

        def ev_asm_low(v, _topo=topo, _act=act, _at=asm_tmpl):
            bom_res = evaluate_actuator_bom(_topo, _act["scaled_bom"], v, configs, include_assembly=False)
            bom_base = bom_res["total_excl_brake_usd"]
            return evaluate_assembly_route(_at["low_vol"], bom_base, v, configs)

        def ev_asm_high(v, _topo=topo, _act=act, _at=asm_tmpl):
            bom_res = evaluate_actuator_bom(_topo, _act["scaled_bom"], v, configs, include_assembly=False)
            bom_base = bom_res["total_excl_brake_usd"]
            return evaluate_assembly_route(_at["high_vol"], bom_base, v, configs)

        sw_asm = solve_process_switchover(ev_asm_low, ev_asm_high)
        active_asm = {
            int(v): ("high_vol" if ev_asm_high(v)["total_usd"] < ev_asm_low(v)["total_usd"] else "low_vol")
            for v in volumes
        }
        rows.append(
            {
                "topology": topo,
                "part_id": f"{topo}_assembly_eol",
                "bucket": "assembly_eol",
                "route_template": f"assembly_and_test.{topo}",
                "low_vol_route": asm_tmpl["low_vol"]["name"],
                "high_vol_route": asm_tmpl["high_vol"]["name"],
                "v_star_yr": round(sw_asm["v_star_yr"], 1) if sw_asm["v_star_yr"] is not None else "",
                "n_cum_star": round(sw_asm["v_star_yr"] * horizon_yr, 0) if sw_asm["v_star_yr"] is not None else "",
                "cost_at_v_star_usd": round(sw_asm["cost_at_v_star_usd"], 2) if sw_asm["cost_at_v_star_usd"] is not None else "",
                "route_v100": active_asm[100],
                "route_v1000": active_asm[1000],
                "route_v10000": active_asm[10000],
                "route_v100000": active_asm[100000],
                "route_v1000000": active_asm[1000000],
                "note": sw_asm["note"],
            }
        )

    return rows


def evaluate_all_topologies(
    normalized_data: dict[str, Any],
    configs: dict[str, Any],
) -> dict[str, dict[int, dict[str, Any]]]:
    """Evaluate all normalized topologies across the full annual volume grid."""
    volumes = [int(v) for v in configs["volumes"]["volumes"]["annual_actuator_volumes"]]
    out: dict[str, dict[int, dict[str, Any]]] = {}
    for topo, act in normalized_data["actuators"].items():
        out[topo] = {}
        for v in volumes:
            out[topo][v] = evaluate_actuator_bom(topo, act["scaled_bom"], float(v), configs)
    return out


def run_phase4_pipeline(region: str = "US", write_outputs: bool = True) -> dict[str, Any]:
    """Run complete Phase 4 PBCM analysis and write CSV/JSON results."""
    normalized_data = json.loads((RESULTS_DIR / "normalized_actuators.json").read_text(encoding="utf-8"))
    configs = load_configs(region=region)
    volumes = [int(v) for v in configs["volumes"]["volumes"]["annual_actuator_volumes"]]
    v_min, v_max = volumes[0], volumes[-1]

    all_res = evaluate_all_topologies(normalized_data, configs)
    switchovers = compute_all_switchovers(normalized_data, configs)

    cost_vs_vol_rows = []
    breakdown_rows = []
    part_detail_rows = []
    pareto_rows = []

    for topo, act in normalized_data["actuators"].items():
        c_v100_nb = all_res[topo][v_min]["total_excl_brake_usd"]
        c_v1m_nb = all_res[topo][v_max]["total_excl_brake_usd"]
        c_v100_wb = all_res[topo][v_min]["total_incl_brake_usd"]
        c_v1m_wb = all_res[topo][v_max]["total_incl_brake_usd"]
        t_peak = float(act["achieved_peak_torque_nm"])
        t_cont = float(act["achieved_cont_torque_thermal_nm"])

        for v in volumes:
            r = all_res[topo][v]
            tot_nb = r["total_excl_brake_usd"]
            tot_wb = r["total_incl_brake_usd"]

            cost_vs_vol_rows.append(
                {
                    "region": region.upper(),
                    "topology": topo,
                    "label": act["label"],
                    "annual_volume": v,
                    "cumulative_volume": int(round(r["cumulative_volume"])),
                    "total_excl_brake_usd": round(tot_nb, 2),
                    "brake_addon_usd": round(r["brake_addon_usd"], 2),
                    "total_incl_brake_usd": round(tot_wb, 2),
                    "vol_reduction_vs_v100_excl_brake_pct": round((1.0 - tot_nb / c_v100_nb) * 100.0, 2),
                    "vol_penalty_ratio_vs_v1m_excl_brake": round(tot_nb / c_v1m_nb, 3),
                    "vol_penalty_ratio_vs_v1m_incl_brake": round(tot_wb / c_v1m_wb, 3),
                    "peak_torque_per_usd_excl_brake": round(t_peak / tot_nb, 4),
                    "peak_torque_per_usd_incl_brake": round(t_peak / tot_wb, 4),
                    "cont_torque_per_usd_excl_brake": round(t_cont / tot_nb, 4),
                }
            )

            breakdown_rows.append(
                {
                    "region": region.upper(),
                    "topology": topo,
                    "annual_volume": v,
                    "precision_machined_usd": round(r["precision_machined_usd"], 2),
                    "extruded_sheet_laminations_usd": round(r["extruded_sheet_laminations_usd"], 2),
                    "molded_additive_usd": round(r["molded_additive_usd"], 2),
                    "cots_usd": round(r["cots_usd"], 2),
                    "assembly_eol_usd": round(r["assembly_eol_usd"], 2),
                    "scrap_usd": round(r["scrap_usd"], 2),
                    "total_excl_brake_usd": round(tot_nb, 2),
                    "brake_addon_usd": round(r["brake_addon_usd"], 2),
                    "total_incl_brake_usd": round(tot_wb, 2),
                    "pct_precision_machined": round(100.0 * r["precision_machined_usd"] / tot_nb, 2),
                    "pct_laminations_em": round(100.0 * r["extruded_sheet_laminations_usd"] / tot_nb, 2),
                    "pct_molded_additive": round(100.0 * r["molded_additive_usd"] / tot_nb, 2),
                    "pct_cots": round(100.0 * r["cots_usd"] / tot_nb, 2),
                    "pct_assembly_eol": round(100.0 * r["assembly_eol_usd"] / tot_nb, 2),
                    "pct_scrap": round(100.0 * r["scrap_usd"] / tot_nb, 2),
                    "factor_material_usd": round(r["factor_material_usd"], 2),
                    "factor_machine_energy_usd": round(r["factor_machine_energy_usd"], 2),
                    "factor_direct_labor_usd": round(r["factor_direct_labor_usd"], 2),
                    "factor_tooling_usd": round(r["factor_tooling_usd"], 2),
                }
            )

            for pd in r["part_details"]:
                part_detail_rows.append(
                    {
                        "region": region.upper(),
                        "topology": topo,
                        "annual_volume": v,
                        "part_id": pd["part_id"],
                        "bucket": pd["bucket"],
                        "kind": pd["kind"],
                        "mass_kg": round(pd["mass_kg"], 4),
                        "chosen_regime": pd["chosen_regime"],
                        "route_name": pd["route_name"],
                        "good_usd": round(pd["good_usd"], 2),
                        "scrap_usd": round(pd["scrap_usd"], 2),
                        "total_usd": round(pd["total_usd"], 2),
                    }
                )

        pareto_rows.append(
            {
                "topology": topo,
                "label": act["label"],
                "mass_excl_brake_kg": act["normalized_mass_no_brake_kg"],
                "mass_incl_brake_kg": act["normalized_mass_with_brake_kg"],
                "peak_torque_density_nm_per_kg": act["peak_torque_density_nm_per_kg"],
                "cont_torque_density_nm_per_kg": act["cont_torque_density_nm_per_kg"],
                "reflected_inertia_kg_m2": act["reflected_inertia_kg_m2"],
                "backdrive_torque_nm": act["estimated_backdrive_torque_nm"],
                "backlash_arcmin": act["backlash_arcmin"],
                "cost_v100_excl_brake_usd": round(all_res[topo][100]["total_excl_brake_usd"], 2),
                "cost_v10k_excl_brake_usd": round(all_res[topo][10000]["total_excl_brake_usd"], 2),
                "cost_v100k_excl_brake_usd": round(all_res[topo][100000]["total_excl_brake_usd"], 2),
                "cost_v1m_excl_brake_usd": round(all_res[topo][1000000]["total_excl_brake_usd"], 2),
                "cost_v100_incl_brake_usd": round(all_res[topo][100]["total_incl_brake_usd"], 2),
                "cost_v100k_incl_brake_usd": round(all_res[topo][100000]["total_incl_brake_usd"], 2),
                "cost_v1m_incl_brake_usd": round(all_res[topo][1000000]["total_incl_brake_usd"], 2),
                "peak_nm_per_usd_v100_excl_brake": round(t_peak / all_res[topo][100]["total_excl_brake_usd"], 4),
                "peak_nm_per_usd_v100k_excl_brake": round(t_peak / all_res[topo][100000]["total_excl_brake_usd"], 4),
                "peak_nm_per_usd_v1m_excl_brake": round(t_peak / all_res[topo][1000000]["total_excl_brake_usd"], 4),
                "volume_penalty_v100_to_v1m_excl_brake": round(c_v100_nb / c_v1m_nb, 3),
                "volume_penalty_v100_to_v1m_incl_brake": round(c_v100_wb / c_v1m_wb, 3),
            }
        )

    summary = {
        "region": region.upper(),
        "volumes": volumes,
        "program_horizon_years": val(configs["volumes"]["volumes"]["program_horizon_years"]),
        "results_by_topology_volume": {
            topo: {
                str(v): {k: v2 for k, v2 in res.items() if k != "part_details"}
                for v, res in vol_map.items()
            }
            for topo, vol_map in all_res.items()
        },
        "switchovers": switchovers,
        "pareto": pareto_rows,
    }

    if write_outputs:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        _write_csv(RESULTS_DIR / "cost_vs_volume.csv", cost_vs_vol_rows)
        _write_csv(RESULTS_DIR / "cost_breakdown.csv", breakdown_rows)
        _write_csv(RESULTS_DIR / "process_switchovers.csv", switchovers)
        _write_csv(RESULTS_DIR / "part_cost_detail.csv", part_detail_rows)
        _write_csv(RESULTS_DIR / "pareto_metrics.csv", pareto_rows)
        (RESULTS_DIR / "cost_model_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    res = run_phase4_pipeline(region="US", write_outputs=True)
    print(f"=== Phase 4 US Primary Should-Cost Summary (Horizon = {res['program_horizon_years']:.0f} yr) ===")
    for topo, vmap in res["results_by_topology_volume"].items():
        vals_nb = [f"V={v}: ${vmap[str(v)]['total_excl_brake_usd']:.2f}" for v in res["volumes"]]
        vals_wb = [f"V={v}: ${vmap[str(v)]['total_incl_brake_usd']:.2f}" for v in res["volumes"]]
        print(f"\n[{topo}]")
        print("  Excl. brake:", " | ".join(vals_nb))
        print("  Incl. brake:", " | ".join(vals_wb))
