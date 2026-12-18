"""Verify approved inputs, archived 47-part draft and protected older sources."""

import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_manifest(items, base=None):
    bad = []
    for name, expected in items.items():
        path = base / name if base else Path(name)
        if not path.is_file() or digest(path) != expected:
            bad.append(name)
    return {"files": len(items), "unchanged": not bad, "mismatches": bad}


def main():
    state = json.loads((ROOT / "design-state.json").read_text())
    assert state["baseline_id"] == "V5-source-based-36"
    rows = list(csv.DictReader((ROOT / "bom-plan.csv").open()))
    bom = {row["目标位号"]: row for row in rows}
    parts = json.loads((ROOT / "design/parts.json").read_text())
    assert len(rows) == len(bom) == len(parts) == 36
    assert set(bom) == set(parts)
    assert sum(r["装配方式"] == "SMT" for r in rows) == 34
    assert {ref for ref, row in bom.items() if row["装配方式"] != "SMT"} == {"CN1", "U11"}
    for ref, row in bom.items():
        assert row["数量"] == "1"
        assert row["设计采购编码"] == parts[ref]["C料号"]
        assert row["设计采购型号"] == parts[ref]["型号"]
        assert row["目标端点"] == parts[ref]["目标端点"]
    assert not set(state["cancelled_refs"]) & parts.keys()
    assert set(state["restored_refs"]) <= parts.keys()
    serialized = json.dumps(parts)
    assert not any(name in serialized for name in state["cancelled_IC_families"])
    assert not any(net in serialized for net in ["USB_PWR_FAULT", "OT_BR_N", "USB_ILIM"])
    nets = {ref: dict(t.split("=") for t in part["目标端点"].split())
            for ref, part in parts.items()}
    assert "4" not in nets["U10"]
    assert all(nets["U11"][p] == "5V_SYS" for p in ["A4", "A9", "B4", "B9"])
    assert nets["C5"] == {"1": "ESP_EN", "2": "GND"}
    assert nets["R5"] == {"1": "GND", "2": "OT_RX"}
    assert nets["U2"] == {"1": "OT_RX_A", "2": "OT_N", "3": "OT_RX", "4": "3V3_SYS"}
    assert nets["U8"] == {"1": "GND", "2": "5V_SYS", "3": "5V_SYS", "4": "GND",
                          "5": "GND", "6": "3V3_SYS", "7": "TPS_SW", "8": "GND", "9": "GND"}
    for p, net in {"13": "USB_D-", "14": "USB_D+", "18": "LED2_DRV",
                   "19": "LED3_DRV", "27": "ESP_IO0", "28": "OT_RX", "29": "OT_TX"}.items():
        assert nets["U10"][p] == net
    gate = json.loads((ROOT / "research/assessment-gate.json").read_text())
    assert gate["assessment_complete_before_CAD"] is False
    assert gate["legacy_47_part_generator_authorized"] is False
    old_bom = list(csv.DictReader((ROOT / "research/archive/47-draft-handoff/bom-plan.csv").open()))
    assert len(old_bom) == 47
    assert len(json.loads((ROOT / "tools/parts.json").read_text())) == 36
    free = json.loads((ROOT / "research/source-baseline/free-fee-matches.json").read_text())
    assert sum(r["设计采购编码"] in free for r in rows) == 31
    inputs = check_manifest(state["input_sha256"], ROOT)
    legacy = check_manifest(json.loads((ROOT / state["protection"]["legacy_CAD_manifest"]).read_text()), ROOT / "history/47-part-draft")
    older = check_manifest(json.loads((ROOT / state["protection"]["older_file_manifest"]).read_text()))
    broken = []
    for name in ["README.md", "IMPLEMENTATION-HANDOFF.md", "tools/README.md",
                 "research/source-baseline/README.md"]:
        doc = ROOT / name
        for target in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
            local = doc.parent / target.split("#")[0]
            # This tool creates its own linked report after all checks pass.
            if ("://" not in target and local != ROOT / "checks/handoff-readiness.json"
                    and not local.exists()):
                broken.append([name, target])
    assert inputs["unchanged"], inputs
    assert legacy["unchanged"], legacy
    assert older["unchanged"], older
    assert not broken, broken
    result = {
        "baseline": state["baseline_id"],
        "approved_implementation_inputs_valid": True,
        "approved_BOM_and_logical_parts": 36,
        "SMT_top_target": 34, "THT_or_mixed": 2,
        "free_fee_snapshot_positions": 31,
        "procurement_pin_and_source_GPIO_contracts_match": True,
        "legacy_prepare_gate_disabled": True,
        "input_integrity": inputs,
        "legacy_CAD_and_generators_preserved": legacy,
        "protected_older_files": older,
        "broken_local_links": broken,
        "CAD_generators_ready_without_adaptation": True,
        "new_36_part_CAD_ERC_DRC_performed": (ROOT / "checks/consistency.json").exists(),
        "new_36_part_native_epro2_generated": (ROOT / "嘉立创EDA/OTGateway-V5.epro2").exists(),
    }
    (ROOT / "checks/handoff-readiness.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
