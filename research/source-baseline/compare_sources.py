"""Source-based simplification assessment; writes only alongside this script."""

import collections
import csv
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
V5 = OUT.parents[1]
ROOT = V5.parent
V4 = ROOT / "V4"
NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def source_extract(path):
    devices = {}
    pcb_attrs = collections.defaultdict(dict)
    schematic_attrs = collections.defaultdict(dict)
    pins = collections.defaultdict(dict)
    lines = {}
    doc, uid = "", ""
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if "||" not in line:
            continue
        h, raw = line.split("||", 1)
        h = json.loads(h)
        try:
            b = json.loads(raw.removesuffix("|"))
        except ValueError:
            # Empty META_PLACEHOLDER/ELE_PLACEHOLDER records have no JSON body.
            continue
        kind = h["type"]
        if kind == "DOCHEAD":
            doc, uid = b["docType"], b["uuid"]
        if doc == "DEVICE" and kind == "META":
            devices[uid] = b.get("attributes", {})
        if doc == "SCH_PAGE" and kind == "ATTR":
            schematic_attrs[(uid, b["parentId"])][b["key"]] = b.get("value")
        if doc == "PCB":
            if kind == "ATTR":
                pcb_attrs[b["parentId"]][b["key"]] = b.get("value")
            if kind == "COMPONENT":
                lines[h["id"]] = number
            if kind == "PAD_NET":
                _, cid, pin, _ = json.loads(h["id"])
                pins[cid][pin] = b.get("padNet")
    sch_values = {}
    for a in schematic_attrs.values():
        if a.get("Designator") and a.get("Value") is not None:
            sch_values[a["Designator"]] = a["Value"]
    parts = {}
    for cid, a in pcb_attrs.items():
        ref = a.get("Designator")
        if not ref:
            continue
        merged = devices.get(a.get("Device"), {}) | {
            k: v for k, v in a.items() if v is not None
        }
        parts[ref] = {
            "PCB_component_line": lines.get(cid),
            "model": merged.get("Manufacturer Part"),
            "source_catalog_identity": merged.get("Supplier Part"),
            "value": sch_values.get(ref, merged.get("Value")),
            "name": merged.get("Name"),
            "pins": pins[cid],
        }
    return {"path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "parts": parts}


def free_rows(path):
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(s.itertext()) for s in ET.fromstring(
                z.read("xl/sharedStrings.xml")).findall("x:si", NS)]
        rows = []
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(
                ".//x:row", NS):
            values = []
            for cell in row.findall("x:c", NS):
                inline, value = cell.find("x:is", NS), cell.find("x:v", NS)
                v = ("".join(inline.itertext()) if inline is not None
                     else "" if value is None else value.text)
                values.append(strings[int(v)] if cell.get("t") == "s" and v else v)
            rows.append(values)
    assert len(rows) == 1587 and rows[0][0] == "元器件编号"
    return {r[0]: dict(zip(rows[0], r)) for r in rows[1:]}


def hashes(manifest):
    items = json.loads(manifest.read_text())
    bad = [p for p, h in items.items() if not Path(p).exists()
           or hashlib.sha256(Path(p).read_bytes()).hexdigest() != h]
    return {"files": len(items), "unchanged": not bad, "mismatches": bad}


def main():
    if (V5 / "design-state.json").exists():
        raise SystemExit(
            "36-part inputs have been promoted. This historical assessment writer "
            "is retired; run V5/tools/check_handoff.py for current verification."
        )
    sources = {k: source_extract(ROOT / p) for k, p in {
        "G": "OpenTherm Gateway.epru", "N": "newpcb/boiler-controller.epru"
    }.items()}
    for k, h in {"G": "c3912b1cfc4634a8cb2f2e24c94f7ec678bb8c2f74bd80d593112350ddd8b5aa",
                 "N": "822106112976c60213e03d0449425a6243ff63429599c9110f7153c37e2bd4ba"}.items():
        assert sources[k]["sha256"] == h
    assert sources["N"]["parts"]["R1"]["value"] == "330"
    assert sources["N"]["parts"]["R5"]["value"] == "1.5K"
    all_models = {p["model"] or "" for s in sources.values() for p in s["parts"].values()}
    additions = ["TPS2553", "TLV803", "INA190", "TLV6700", "TLVH431"]
    assert not any(name in model for name in additions for model in all_models)

    rows = {r["目标位号"]: r for r in csv.DictReader((V4 / "bom-plan.csv").open())}
    initial = {r["目标位号"]: r for r in csv.DictReader((V5 / "bom-plan.csv").open())}
    parts = json.loads((V4 / "tools" / "parts.json").read_text())
    retired = ["CN2", "CN3", "U7", "L1", "R6", "R7", "R8", "C1", "C2", "C4", "D5"]
    for ref in retired:
        del rows[ref]
        del parts[ref]
    free = free_rows(OUT / "official-free-fee-20261217.xlsx")
    old_evidence = json.loads((ROOT / "analysis/v3-components/sources.json").read_text())
    classification = {r["componentCode"]: r["orderLibraryType"]
                      for r in old_evidence["components"]}
    for r in json.loads((V4 / "research/procurement-evidence.json").read_text())["catalog"]:
        classification[r["componentCode"]] = r.get("orderLibraryType", "unknown")

    changes = []

    def change(ref, model, code, value=None, package=None, reason=""):
        row = rows[ref]
        before = {"model": row["设计采购型号"], "code": row["设计采购编码"]}
        row.update({"设计采购型号": model, "设计采购编码": code})
        if value:
            row["型号或标称值"] = value
        if package:
            row["封装基准"] = package
        parts[ref].update({"型号": model, "C料号": code, "封装基准": row["封装基准"]})
        changes.append({"ref": ref, "before_V4": before,
                        "after": {"model": model, "code": code}, "reason": reason})

    # All positions retain their original function; these are procurement/value
    # substitutions, not a new analog architecture or protection stage.
    change("ZD1", "BZT52C4V7", "C19077400", "4.7V", "SOD-123", "原4.7V稳压功能，一对一免换料平替")
    change("ZD2", "BZT52C4V3", "C19077399", "4.3V", "SOD-123", "原4.3V发送支路，一对一免换料平替")
    change("ZD3", "BZT52B15", "C22395570", "15V ±2%", "SOD-123", "原15V发送支路，一对一免换料平替")
    change("C6", "CL21A106KAYNNNE", "C15850", "10uF/25V/X5R", "0805", "模组本地10uF，同值基础库平替")
    change("C7", "CC0805KRX7R9BB104", "C49678", "100nF/50V/X7R", "0805", "原模组100nF，同规格基础库平替")
    for ref in ["SW1", "SW2"]:
        change(ref, "TS-1088-AR02016", "C720477", package="SMD 3.9x3.0 H2.0",
               reason="基础库同功能按键；260gf改160gf，需采用对应封装")
    for led, resistor in [("LED1", "R14"), ("LED2", "R15"), ("LED3", "R16")]:
        change(led, "KT-0805Y", "C2296", "黄色LED", "0805", "三灯保持，黄绿改黄色基础库")
        change(resistor, "0805W8F3300T5E", "C17630", "330Ω", "0805", "与黄色灯配套，沿用既有基础库330Ω")
    # Unchanged C5/R11 are V4's already-selected two-part RC, not a new IC.
    for ref in ["C8", "C9"]:
        code = rows[ref]["设计采购编码"]
        model = free[code]["元器件型号"]
        rows[ref]["设计采购型号"] = model
        parts[ref]["型号"] = model
    parts["U11"]["目标端点"] = parts["U11"]["目标端点"].replace("USB_VBUS", "5V_SYS")
    for ref, row in rows.items():
        part = parts[ref]
        row["目标端点"] = part["目标端点"]
        code = row["设计采购编码"]
        row["设计选型状态"] = "源板基准简化评估方案；未写入CAD"
        row["候选库别"] = {"base": "基础库", "expand": "扩展库"}.get(
            classification.get(code), "既有资料未分类")
        row["官方免换料清单20261217"] = "命中" if code in free else "未命中"
    assert len(rows) == len(parts) == 36
    assert set(rows) == set(parts)
    assert sum(r["装配方式"] == "SMT" for r in rows.values()) == 34
    assert not any(r in rows for r in ["U9", "U12", "U13", "U14", "U15", "C10", "C11",
                                     "C12", "C13", "C14", "R17", "R18", "R19"])
    assert {"ZD1", "R5"} <= rows.keys()
    assert rows["R4"]["设计采购编码"] == "C17630"
    assert rows["R3"]["设计采购编码"] == "C17408"
    assert rows["U2"]["设计采购编码"] == "C109227"
    assert "USB_PWR_FAULT" not in json.dumps(parts)
    assert "OT_BR_N" not in json.dumps(parts)
    assert all(rows[r]["设计采购编码"] in free for r in ["U1", "U2", "Q1", "ZD1", "ZD2",
        "ZD3", "R1", "R2", "R3", "R4", "R5", "R11", "C5", "C6", "C7", "C8", "C9"])

    def pin(ref, number):
        return dict(x.split("=") for x in parts[ref]["目标端点"].split())[str(number)]

    # Logical topology, including the changed SOT-223 Q1 pin numbering, must
    # match newpcb's original OT circuit. Code/footprint substitutions are allowed.
    nmap = {"$1N4": "OT_P", "$1N3": "OT_N", "$1N12": "OT_B",
            "$1N13": "OT_E1", "$1N6": "OT_C", "$1N11": "OT_RX_A",
            "$1N14": "TX_A", "+3V3": "3V3_SYS", "IN": "OT_TX", "OUT": "OT_RX"}
    checked = []
    for ref in ["U1", "U2", "Q1", "R1", "R2", "R3", "R4", "R5"]:
        for oldpin, oldnet in sources["N"]["parts"][ref]["pins"].items():
            p = {"1": "1", "2": "3", "3": "2"}[oldpin] if ref == "Q1" else oldpin
            assert pin(ref, p) == nmap.get(oldnet, oldnet), (ref, p, oldnet)
        checked.append(ref)
    for target, source in [("ZD1", "U3"), ("ZD2", "U4"), ("ZD3", "U5")]:
        for oldpin, oldnet in sources["N"]["parts"][source]["pins"].items():
            assert pin(target, {"1": "K", "2": "A"}[oldpin]) == nmap.get(oldnet, oldnet)
        checked.append(target)
    gmap = {"OT_L": "OT_P", "$3N977": "OT_B", "$3N979": "OT_C",
            "$3N976": "OT_E1", "$3N974": "OT_RX_A", "$3N973": "TX_A",
            "OT_IN": "OT_RX", "OT_OUT": "OT_TX", "3.3V_B": "3V3_SYS"}
    gchecked = {}
    for target, source in {"U1": "U4", "U2": "U5", "Q1": "Q1",
                           "R1": "R3", "R2": "R4", "R3": "R5", "R4": "R6",
                           "R5": "R7", "ZD1": "ZD1", "ZD2": "ZD3", "ZD3": "ZD2"}.items():
        oldpins = sources["G"]["parts"][source]["pins"]
        normalized = {p: gmap.get(n, n) for p, n in oldpins.items()}
        if target.startswith("R"):
            assert set(normalized.values()) == {pin(target, 1), pin(target, 2)}
        else:
            for oldpin, net in normalized.items():
                p = ({"1": "K", "2": "A"}[oldpin] if target.startswith("ZD")
                     else {"1": "1", "2": "3", "3": "2"}[oldpin] if target == "Q1"
                     else oldpin)
                assert pin(target, p) == net, (target, source, p, net)
        gchecked[target] = source
    result = {
        "scope": "source-based assessment candidate only; CAD and existing BOM unchanged",
        "policy": {"source_in_use_status": "user-confirmed", "added_independent_ICs": 0,
                   "extra_protection_monitor_amplifier_comparator_reference_ICs": False,
                   "do_not_fill_to_47": True,
                   "source_runtime_baseline_is_not_full_temperature_protocol_certification": True},
        "counts": {"old_draft": 47, "removed_added_references": sorted(set(initial)-set(rows)),
                   "restored_original_references": sorted(set(rows)-set(initial)),
                   "candidate": 36, "SMT": 34, "THT_or_mixed": 2},
        "netlist": {"OT_source_equivalence_checked_refs": checked,
                    "original_G_OT_equivalence_checked_ref_map": gchecked,
                    "direct_USB_supply": "USB-C VBUS -> 5V_SYS -> existing U8 -> 3V3_SYS",
                    "GPIO35_high_means": "higher OT current, original polarity restored",
                    "GPIO4_fault_removed": True},
        "procurement": {"free_list_rows": len(free),
                        "free_list_sha256": hashlib.sha256((OUT / "official-free-fee-20261217.xlsx").read_bytes()).hexdigest(),
                        "free_positions": sum(r["设计采购编码"] in free for r in rows.values()),
                        "not_in_free_list": [{"ref": ref, "model": r["设计采购型号"],
                                              "code": r["设计采购编码"]}
                                             for ref, r in rows.items() if r["设计采购编码"] not in free]},
        "limits": {"USB2_generic_port_full_load_guarantee": False,
                   "specified_source": "board-end 4.75..5.25V, >=1A",
                   "11_5_to_14_5mA_full_corner_pass_claim": False,
                   "AMS1117_loss_at_5V_0_65A_W": (5.0 - 3.3) * .65,
                   "AMS1117_loss_at_5_25V_0_65A_W": (5.25 - 3.3) * .65},
        "same_position_changes_from_V4": changes,
        "unchanged_previous_V5_files": hashes(OUT / "v5-before.json"),
        "protected_older_files": hashes(V5 / "checks/protected-before.json"),
    }
    assert result["unchanged_previous_V5_files"]["unchanged"]
    assert result["protected_older_files"]["unchanged"]
    with (OUT / "candidate-bom.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(next(iter(rows.values()))))
        w.writeheader()
        w.writerows(rows.values())
    for filename, data in [("source-evidence.json", sources), ("candidate-parts.json", parts),
                           ("results.json", result), ("free-fee-matches.json", {
                               code: free[code] for code in sorted({r["设计采购编码"] for r in rows.values()})
                               if code in free})]:
        (OUT / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ["counts", "netlist", "procurement",
                     "unchanged_previous_V5_files", "protected_older_files"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
