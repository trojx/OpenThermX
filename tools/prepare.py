"""Build local inputs from the approved BOM and pin contract; never rewrite them."""
import copy
import csv
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1]
T = P / "tools"


def prepare():
    parts = json.loads((P / "design/parts.json").read_text())
    rows = list(csv.DictReader((P / "bom-plan.csv").open()))
    assert len(parts) == len(rows) == 36
    assert {r["目标位号"] for r in rows} == parts.keys()
    for row in rows:
        part = parts[row["目标位号"]]
        assert (part["型号"], part["C料号"], part["目标端点"]) == (
            row["设计采购型号"], row["设计采购编码"], row["目标端点"])
    v4 = json.loads((P.parent / "V4/tools/footprints.json").read_text())
    v3 = json.loads((P.parent / "V3/tools/footprints.json").read_text())
    foot = {}
    for ref in parts:
        source = v3 if ref.startswith(("ZD", "LED", "SW")) else v4
        key = "ZD1" if ref.startswith("ZD") else ref
        foot[ref] = copy.deepcopy(source[key])
        assert {p["pin"] for p in foot[ref]["pads"]} >= {
            t.split("=")[0] for t in parts[ref]["目标端点"].split()}
    for name, data in [("parts.json", parts), ("footprints.json", foot)]:
        (T / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    pro = json.loads((P / "OTGateway.kicad_pro").read_text())
    assert pro["board"]["design_settings"]["drc_exclusions"] == []
    (P / "fp-lib-table").write_text('(fp_lib_table (version 7) (lib (name "V5")(type "KiCad")(uri "${KIPRJMOD}/V5.pretty")(options "")(descr "V5 local footprints")))\n')
    (P / "checks/footprint-provenance.json").write_text(json.dumps({
        "parts": len(foot), "V3_read_only": "SOD-123 A/K, C720477 switch, C2296 LED A/K",
        "V4_read_only": "remaining compatible packages including LTV817, BCP53 and TPS62162",
        "authority": ["bom-plan.csv", "design/parts.json"]}, ensure_ascii=False, indent=2) + "\n")
    print(len(parts), "approved parts prepared")


if __name__ == "__main__":
    prepare()
