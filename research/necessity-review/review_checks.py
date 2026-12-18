"""Reassess the 13 V5 reference additions without changing design inputs or CAD."""

import csv
import hashlib
import itertools
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
V5 = HERE.parents[1]
V4 = V5.parent / "V4"


def read_bom(path):
    return {r["目标位号"]: r for r in csv.DictReader(path.open())}


def file_check(manifest):
    data = json.loads(manifest.read_text())
    bad = []
    for name, expected in data.items():
        p = Path(name)
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            bad.append(name)
    return {"count": len(data), "unchanged": not bad, "mismatches": bad}


def current_limit(resistance, fractional_error):
    rk = resistance / 1000
    return [
        25230 / (rk * (1 + fractional_error)) ** 1.016 / 1000,
        22980 / (rk * (1 - fractional_error)) ** 0.94 / 1000,
    ]


def rx_screen(max_supply):
    # Reproduce the previous engineering screen, with a wider supply range.
    # These bounds retain its assumptions, including 5 mΩ shared trace allowance.
    rmin = 1.2 * (1 - 0.001 - 25e-6 * 40) - 0.005
    rmax = 1.2 * (1 + 0.001 + 25e-6 * 40) + 0.005
    gmin = 25 * (1 - 0.002 - 7e-6 * 40)
    gmax = 25 * (1 + 0.002 + 7e-6 * 40)
    offset = (
        15 + 80e-3 * 40 + 5 * (max_supply - 1.8)
        + 12 / 10 ** (132 / 20) * 1e6
    ) * 1e-6
    rising = [(.396 / gmax - offset) / rmax * 1000,
              (.404 / gmin + offset) / rmin * 1000]
    falling = [(.387 / gmax - offset) / rmax * 1000,
               (.400 / gmin + offset) / rmin * 1000]
    return {
        "supply_upper_screen_V": max_supply,
        "rising_mA": rising, "falling_mA": falling,
        "within_protocol_window_in_this_model":
            min(rising + falling) > 11.5 and max(rising + falling) < 14.5,
        "hardware_or_joint_manufacturer_guarantee": False,
    }


def rc_delay(final_v, slope_v_us):
    # Same instantaneous-rail reset-low criterion as V4, no imports/writes to V4.
    tau = 9900 * .75e-6 * 1e6
    rise = final_v / slope_v_us

    def en(t):
        if t <= rise:
            return slope_v_us * (t - tau * (1 - math.exp(-t / tau)))
        end = slope_v_us * (rise - tau * (1 - math.exp(-rise / tau)))
        return final_v - (final_v - end) * math.exp(-(t - rise) / tau)

    lo, hi = 0., rise + 10 * tau
    for _ in range(70):
        mid = (lo + hi) / 2
        if en(mid) < .25 * min(final_v, slope_v_us * mid):
            lo = mid
        else:
            hi = mid
    return {"final_V": final_v, "slope_V_us": slope_v_us,
            "delay_after_2V8_us": hi - 2.8 / slope_v_us,
            "scope": "linear cold-start ramp, EN initially zero; not hot-replug proof"}


def main():
    old, now = read_bom(V4 / "bom-plan.csv"), read_bom(V5 / "bom-plan.csv")
    added, removed = sorted(now.keys() - old.keys()), sorted(old.keys() - now.keys())
    assert len(old) == len(now) == 47 and len(added) == len(removed) == 13
    old_codes = {r["设计采购编码"] for r in old.values()}
    codes = {now[ref]["设计采购编码"] for ref in added}
    assert len(codes) == 11 and len(codes - old_codes) == 7

    primary = {}
    for name in ["catalog-candidates.json", "catalog-extra.json",
                 "catalog-TLV803EA29DBZR.json"]:
        catalog = json.loads((V5 / "research" / name).read_text())

        def walk(x):
            if isinstance(x, dict):
                if "componentCode" in x and "orderLibraryType" in x:
                    primary[x["componentCode"]] = x["orderLibraryType"]
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        walk(catalog)
    independently_saved_expand = [r for r in added
                                  if primary.get(now[r]["设计采购编码"]) == "expand"]
    assert len(independently_saved_expand) == 7
    # C77082's expanded-library status is supplied by the user. Live catalogue
    # requests in this review returned challenge pages, so do not label it a new
    # independent API verification.
    user_reported_expand = ["C11", "C12", "C13"]

    supply_power = 3.432 * .65 / .85
    input_current = (4.75 - math.sqrt(4.75**2 - 4 * .14 * supply_power)) / (.28)
    reuse_limits = current_limit(30000, .01 + 100e-6 * 40)
    assert input_current < reuse_limits[0] and reuse_limits[1] < 1

    # R17=30k and R18=10k, both ±1%, with ±100ppm/K and 40 K excursion.
    # Conservative DC screening only. C14/loop/startup have separate decisions.
    rlo, rhi = 30000 * .986, 30000 * 1.014
    ratlo, rathi = rlo / (10000 * 1.014), rhi / (10000 * .986)
    vlo = (1.215 - .0027 * (5.5 - 1.215)) * (1 + ratlo) - .4 * (1 + rathi) * .023
    vhi = 1.265 * (1 + rathi) + .9e-6 * rhi + .4 * (1 + rathi) * .023
    led_min = (vlo - 1.70 - .25) / (1500 * 1.014)
    led_max = (vhi - 1.25) / (1500 * .986)
    assert 1.8 < vlo < vhi < 5.5
    assert led_min > .0016 and led_max < .003
    rx = rx_screen(5.5)
    assert rx["within_protocol_window_in_this_model"]
    collector = (.005 - 1 / (330 * .99)) * 25 / 26
    nominal_charge_ms = 22e-6 * 4.1168 / (
        collector - 65e-6 - 13e-6 - 1.27 / (10000 * .99)
    ) * 1000
    output = {
        "scope": "assessment only; no CAD, BOM or existing design report writes",
        "reference_diff": {"V4": len(old), "V5": len(now),
                           "added": added, "removed": removed,
                           "added_reference_unique_codes": len(codes),
                           "new_codes_among_added_references": sorted(codes - old_codes),
                           "saved_API_expand_refs": independently_saved_expand,
                           "user_reported_expand_refs": user_reported_expand,
                           "remaining_refs_current_library_type_not_verified":
                               ["C10", "C14", "R18"]},
        "R19": {"existing_32400_1pct_limit_A": current_limit(32400, .01),
                "reuse_30000_1pct_plus_TCR_limit_A": reuse_limits,
                "screen_input_current_A": input_current,
                "existing_basic_identity": "0805W8F3002T5E/C17621 (V4 R8)",
                "full_USB2_100_500mA_compatibility_claim": False},
        "R17_30k_R18_10k_candidate": {
            "nominal_V": 1.24 * 4,
            "conservative_DC_envelope_V": [vlo, vhi],
            "R2_companion_change": "820 ohm/C17837 -> 1.5 kohm/C4310 (old V4 R5)",
            "LED_current_DC_screen_mA": [led_min * 1000, led_max * 1000],
            "VF_1V70_is_cold_temperature_engineering_allowance": True,
            "stability_or_full_temperature_guarantee": False,
        },
        "receiver_with_wider_supply_screen": rx,
        "reset_RC": [rc_delay(v, s) for v, s in itertools.product(
            [3.1845, 3.432], [.0125, .025])],
        "PG_caveat": {"minimum_release_V_screen": 3.1845 * .92,
                      "guarantees_module_3V0_operating_minimum": False},
        "C14": {"old_22uF_estimated_charge_ms": nominal_charge_ms,
                "charge_model": "constant conservative Q1 current; nominal cap, no LED; not waveform simulation",
                "22uF_uniquely_required": False,
                "remove_without_loop_review_authorized": False},
        "comparison_counts": {
            "existing_unapproved_draft": 47,
            "passive_model_value_changes_only": 47,
            "cancel_U12_restore_existing_C5_RC": 46,
            "also_remove_C14_if_stability_proven": 45,
            "also_restore_ZD1_and_remove_R17_R18_C14_if_rail_bounds_proven": 43,
            "approved_new_target_count": None,
        },
        "original_V5_unchanged": file_check(HERE / "v5-before.json"),
        "protected_older_files": file_check(V5 / "checks" / "protected-before.json"),
    }
    assert output["original_V5_unchanged"]["unchanged"]
    assert output["protected_older_files"]["unchanged"]
    (HERE / "results.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"added_refs": added, "R19": output["R19"],
                      "R17": output["R17_30k_R18_10k_candidate"],
                      "file_integrity": [output["original_V5_unchanged"],
                                         output["protected_older_files"]]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
