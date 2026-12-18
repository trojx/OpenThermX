"""Check current BOM, both editable representations, result bindings and protected files."""

import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

import pcbnew
import sexpdata

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P / "tools"))
import easy_pcb
import easy_sch
from schematic import PARTS
from verify_assembly import main as verify_assembly


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    rows = list(csv.DictReader((P / "bom-plan.csv").open()))
    refs = {r["目标位号"]: r for r in rows}
    assert len(refs) == len(rows) == 36
    assembly = Counter(r["装配方式"] for r in rows)
    assert assembly == {"SMT": 34, "THT": 2}
    assert refs.keys() == PARTS.keys()
    for ref, r in refs.items():
        assert PARTS[ref]["型号"] == r["设计采购型号"]
        assert PARTS[ref]["C料号"] == r["设计采购编码"]
    board = pcbnew.LoadBoard(str(P / "OTGateway.kicad_pcb"))
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    assert fps.keys() == refs.keys() | {"H1", "H2", "H3", "H4"}
    for r, row in refs.items():
        assert fps[r].GetLayer() == pcbnew.F_Cu
        assert fps[r].GetValue() == row["设计采购型号"]
        assert fps[r].GetFieldByName("LCSC").GetText() == row["设计采购编码"]
    sheet = sexpdata.loads((P / "OTGateway.kicad_sch").read_text())
    symbols = easy_sch.children(sheet, "symbol")
    found = {}
    for s in symbols:
        props = {x[1]: x[2] for x in easy_sch.children(s, "property")}
        ref = props["Reference"]
        if ref.startswith("#"):
            continue
        found[ref] = props
        assert props["Value"] == refs[ref]["设计采购型号"]
        assert props["LCSC"] == refs[ref]["设计采购编码"]
    assert found.keys() == refs.keys()
    package = P / "嘉立创EDA/OTGateway-V5.epro2"
    with ZipFile(package) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == 4
        source = z.read("OTGateway-V5.epru").decode()
    schcheck = easy_sch.verify(source)
    pcbcheck = easy_pcb.verify(source, board)
    native = json.loads((P / "checks/native/native.json").read_text())
    assert native["archive_sha256"] == digest(package), "Native check is stale"
    assert native["format_ok"] and native["native_erc"] == []
    assert native["native_drc"]["totalCount"] == 0
    assert native["ratlines"]["total"] == 0
    assert native["BOM_procurement_identity_matches"]
    assert native["BOM_standard_packages_match"]
    assembly_check = verify_assembly()
    assert native["SMT_top"] == 34 and native["THT_or_mixed_top"] == 2
    assert native["expected_pin_map_matches"] and native["identical_pin_nets"]
    # The KiCad and serialized native layer stacks are independently checked.
    assert board.GetCopperLayerCount() == 2
    nboard = json.loads((P / "checks/native/board.json").read_text())
    copper = [
        r["layerId"]
        for r in nboard["stack"]["layers"]
        if r.get("thickness") and r["layerId"] in [1, 2, 15, 16]
    ]
    assert copper == [1, 2], copper
    actual_pads = defaultdict(list)
    for ref, pads in nboard["pads"].items():
        for pin,x,y,net in pads:
            actual_pads[ref,str(pin),net].append((x*.0254,y*.0254))
    max_error = 0
    pad_count = 0
    for ref, f in fps.items():
        if ref.startswith("H"):
            continue
        for p in f.Pads():
            net = easy_pcb.pad_net(p)
            x,y = pcbnew.ToMM(p.GetPosition())
            expected_xy = (x-100,115-y)
            candidates = actual_pads[ref,p.GetNumber(),net]
            found = min(candidates,key=lambda v:math.dist(v,expected_xy))
            error = math.dist(found,expected_xy)
            assert error < .002, (ref,p.GetNumber(),error)
            max_error = max(error,max_error)
            candidates.remove(found)
            pad_count += 1
    assert not any(actual_pads.values())
    holes = {p["getState_PadNumber"]:p for p in nboard["freePads"] if p["getState_PadNumber"] in {"H1","H2","H3","H4"}}
    assert len(holes) == 4
    for ref, p in holes.items():
        x,y = pcbnew.ToMM(fps[ref].GetPosition())
        assert math.dist((x-100,115-y),(p["getState_X"]*.0254,p["getState_Y"]*.0254)) < .002
        assert p["getState_Metallization"] is False and p["getState_Net"] == ""
        assert abs(p["getState_Hole"][1]*.0254-2.2) < 1e-6
    # Read the actual client-created folder project, independently of SDK polygons.
    persisted = P / "checks/native/imported-project/pcb/PCB1.epcb2"
    native_persisted_check = easy_pcb.verify(persisted.read_text(), board)
    imported_docs = easy_pcb.parse(persisted.read_text())
    imported_pcb = imported_docs[easy_sch.eid("pcb")]
    outline = [(k,v) for k,v in imported_pcb["POLY"].items() if v.get("polyType") == "BOARD_OUTLINE"]
    assert len(outline) == 1 and outline[0][1]["layerId"] == 11
    outline_id, poly = outline[0]
    coords = poly["path"][:2] + poly["path"][3:]
    outline_mm = [(max(coords[::2])-min(coords[::2]))*.0254,
                  (max(coords[1::2])-min(coords[1::2]))*.0254]
    assert all(abs(a-b) < 1e-6 for a,b in zip(outline_mm,[50,35])), outline_mm
    sdk_outlines = nboard["outlines"]["polylines"]
    sdk_polygon = next(x for x in sdk_outlines if x["getState_PrimitiveId"] == outline_id)["getState_Polygon"]["polygon"]
    sdk_coords = sdk_polygon[:2] + sdk_polygon[3:]
    sdk_mm = [(max(sdk_coords[::2])-min(sdk_coords[::2]))*.0254,
              (max(sdk_coords[1::2])-min(sdk_coords[1::2]))*.0254]
    sdk_matches = all(abs(a-b)<.002 for a,b in zip(sdk_mm,outline_mm))
    native_geometry = {"component_pads":pad_count,"max_pad_position_error_mm":max_error,
                       "quantization_tolerance_mm":.002,"NPTH":4,"NPTH_diameter_mm":2.2,
                       "native_coordinate_resolution_mil":.1,
                       "outline_mm_from_client_persisted_PCB":outline_mm,
                       "client_persisted_PCB_matches_KiCad":native_persisted_check,
                       "client_persisted_PCB_sha256":digest(persisted),
                       "polyline_API_outline_matches_persisted_PCB":sdk_matches,
                       "polyline_API_outline_mm":sdk_mm,
                       "outline_verification_method":"client-imported PCB1.epcb2 BOARD_OUTLINE record; SDK getState_Polygon is unreliable in 4.1.128"}
    (P/"checks/native/geometry.json").write_text(json.dumps(native_geometry,indent=2)+"\n")
    pin_map = {}
    import xml.etree.ElementTree as ET
    for net in ET.parse(P / "checks/netlist.xml").findall("nets/net"):
        for node in net.findall("node"):
            if not net.get("name").startswith("unconnected-"):
                pin_map[node.get("ref"), node.get("pin")] = net.get("name")
    expected = {(r,p):n for r,row in PARTS.items() for p,n in (t.split("=") for t in row["目标端点"].split())}
    assert pin_map == expected
    assert len(board.GetFootprints()) == 40
    assert sorted([list(pcbnew.ToMM(f.GetPosition())) for r,f in fps.items() if r.startswith("H")]) == [[104,84],[104,111],[146,84],[146,111]]
    erc = json.loads((P / "checks/erc.json").read_text())
    assert not [v for s in erc["sheets"] for v in s["violations"]]
    drc = json.loads((P / "checks/drc.json").read_text())
    assert (
        not drc["violations"]
        and not drc["unconnected_items"]
        and not drc["schematic_parity"]
    )
    before = json.loads((P / "checks/protected-before.json").read_text())
    missing = [f for f in before if not Path(f).is_file()]
    changed = [
        f for f, h in before.items() if Path(f).is_file() and digest(Path(f)) != h
    ]
    assert not changed and not missing, (changed, missing)
    protection = {
        "files": len(before),
        "changed": changed,
        "missing": missing,
        "status": "PASS",
    }
    (P / "checks/protection.json").write_text(json.dumps(protection, indent=2) + "\n")
    report = {
        "status": "PASS",
        "BOM_unique": len(refs),
        "assembly": assembly,
        "KiCad_schematic_BOM_PCB_identity": True,
        "native_serialized_schematic": schcheck,
        "native_serialized_PCB": pcbcheck,
        "native_archive_sha256": digest(package),
        "native_recorded_check_matches_package": True,
        "native_assembly": assembly_check,
        "native_electrical_pin_parity": True,
        "native_copper_layer_ids": copper,
        "native_actual_pad_and_NPTH_readback": native_geometry,
        "KiCad_rule_exclusions": json.loads((P / "OTGateway.kicad_pro").read_text())[
            "board"
        ]["design_settings"]["drc_exclusions"],
        "KiCad_ERC_exclusions": json.loads((P / "OTGateway.kicad_pro").read_text()).get(
            "erc", {}
        ).get("erc_exclusions", []),
        "protected": protection,
        "electrical_release": False,
        "CAD_implementation_complete": True,
        "manufacturing_exports": False,
        "hardware_measurements_performed": False,
    }
    assert report["KiCad_rule_exclusions"] == []
    (P / "checks/consistency.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    native["post_import_geometry_verifier"] = "tools/verify_consistency.py"
    native["post_import_geometry"] = native_geometry
    (P / "checks/native/native.json").write_text(json.dumps(native, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
