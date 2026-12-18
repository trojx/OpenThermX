"""Offline native readback. Intentionally exports no CAM/manufacturing data."""

import base64
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path
from zipfile import ZipFile

from assembly import attributes as procurement_attributes
from assembly import procurement

P = Path("/project")
OUT = P / "checks/native"
EXE = "/app/lceda-pro"


def cli(*args):
    r = subprocess.run(
        [EXE, *map(str, args), "--no-sandbox"],
        capture_output=True,
        timeout=150,
        check=False,
    )
    if args == ("--help",):
        r.check_returncode()
        return r.stdout.decode().splitlines()[0]
    try:
        j = json.loads(r.stdout.decode("utf-8-sig"))
    except ValueError:
        raise RuntimeError(r.stderr.decode(errors="replace")[-2000:])
    if r.returncode or not j.get("ok"):
        raise RuntimeError(j)
    return j["value"]


def invoke(sid, code):
    return cli("invoke", "--session", sid, "--code", code)


def netlist(v):
    return {
        (c["props"]["Designator"], p): v["net"]
        for c in v["components"].values()
        for p, v in c["pinInfoMap"].items()
    }


def export_boms(sid, kind):
    """Use the client's exporter after import; do not synthesize a BOM from netlists."""
    result = invoke(sid, f"""const api=eda.{kind}_ManufactureData;
const fields=['Comment','Designator','Footprint','Value','Manufacturer Part','Manufacturer','Supplier Part','Supplier','Device','Name'];
const columns=fields.map(property=>({{property,group:property==='Designator'?'No':'Yes'}}));
const files={{}};
for(const style of ['default','with-device']){{
const file=style==='default'?await api.getBomFile('verification','csv'):
await api.getBomFile('verification','csv',undefined,undefined,['No.','Quantity'],fields,columns);
if(!file)throw new Error('BOM exporter returned no file: '+style);
let binary='';for(const b of new Uint8Array(await file.arrayBuffer()))binary+=String.fromCharCode(b);
files[style]={{name:file.name,base64:btoa(binary)}};
}}return files;""")
    for style, record in result.items():
        (OUT / f"BOM-{kind}-{style}.tsv").write_bytes(base64.b64decode(record["base64"]))
    return result


def main():
    pkg = P / "嘉立创EDA/OTGateway-V5.epro2"
    OUT.mkdir(parents=True, exist_ok=True)
    archive = pkg.read_bytes()
    title = "OTGateway-V5"
    version = cli("--help")
    mode = cli("mode", "query")["mode"]
    assert mode == "OFFLINE"
    for cmd in [
        ("format", "validate"),
        ("session", "close"),
        ("invoke",),
        ("doc", "api"),
    ]:
        r = subprocess.run(
            [EXE, *cmd, "--help", "--no-sandbox"], capture_output=True, check=True
        )
        (OUT / ("-".join(cmd) + "-help.txt")).write_bytes(r.stdout)
    # Reuse captured signatures only for the same installed client version.
    previous = OUT / "native.json"
    reuse_api = previous.exists() and json.loads(previous.read_text()).get("client") == version
    # Persist help-derived API signatures used below.
    for cls, meth in [
        ("SYS_FileManager", "importProjectByProjectFile"),
        ("DMT_Project", "waitForReady"),
        ("DMT_Board", "getAllBoardsInfo"),
        ("DMT_EditorControl", "openDocument"),
        ("DMT_EditorControl", "waitForDocumentReady"),
        ("SCH_Drc", "check"),
        ("SCH_Netlist", "getNetlist"),
        ("PCB_Net", "getNetlist"),
        ("PCB_Drc", "checkDetailed"),
        ("PCB_Document", "getRatlines"),
        ("PCB_Layer", "getStackup"),
        ("PCB_PrimitivePad", "getAll"),
        ("PCB_PrimitivePolyline", "getAll"),
        ("PCB_PrimitiveLine", "getAll"),
        ("PCB_PrimitiveComponent", "getAll"),
        ("PCB_PrimitiveComponent", "getAllPinsByPrimitiveId"),
        ("SCH_ManufactureData", "getBomFile"),
        ("PCB_ManufactureData", "getBomFile"),
    ]:
        if reuse_api and (OUT / (cls + "-" + meth + ".json")).exists():
            continue
        r = cli("doc", "api", "--class-name", cls, "--method-name", meth)
        (OUT / (cls + "-" + meth + ".json")).write_text(
            json.dumps(r, ensure_ascii=False, indent=2) + "\n"
        )
    with ZipFile(pkg) as z:
        assert z.testzip() is None
        source = z.read(title + ".epru")
        assert len(z.namelist()) == 4
    with tempfile.TemporaryDirectory(prefix="v5-native-") as tmp:
        tmp = Path(tmp)
        path = tmp / (title + ".epru")
        path.write_bytes(source)
        validation = cli("format", "validate", "--file", path)
        (OUT / "format.json").write_text(
            json.dumps(validation, ensure_ascii=False, indent=2) + "\n"
        )
        assert validation["ok"] and not validation["problems"], validation["problems"][
            :5
        ]
        sid = cli("open", "--headless")["sessionId"]
        try:
            js = tmp / "load.js"
            data = base64.b64encode(archive).decode()
            js.write_text(f'''const bytes=Uint8Array.from(atob("{data}"),c=>c.charCodeAt(0));
const file=new File([bytes],"{title}.epro2",{{type:"application/zip"}});
return await eda.sys_FileManager.importProjectByProjectFile(file,"JLCEDA Pro",{{importOption:"ImportDocument"}},{{operation:"Offline Client Local Path",folderPath:{json.dumps(str(tmp))},fileFormat:"eprj3"}});''')
            r = cli("invoke", "--session", sid, "--code-file", js)
            assert r["itemType"] == "Project", r
        finally:
            cli("session", "close", "--session", sid, "--destroy")
        (project,) = tmp.rglob("*.eprj3")
        sid = cli("open", "--headless", "--path", project)["sessionId"]
        try:
            for i in range(30):
                ready = invoke(
                    sid,
                    'if(!await eda.dmt_Project.waitForReady(undefined,2500))return false;const b=(await eda.dmt_Board.getAllBoardsInfo())?.[0];return b?.pcb?.name==="PCB1" && b?.schematic?.page?.[0]?.name==="P1";',
                )
                if ready:
                    break
                time.sleep(0.5)
            assert ready
            for item in ["schematic.page[0]", "pcb"]:
                assert invoke(
                    sid,
                    f"const b=(await eda.dmt_Board.getAllBoardsInfo())[0];const t=await eda.dmt_EditorControl.openDocument(b.{item}.uuid);return Boolean(t && await eda.dmt_EditorControl.waitForDocumentReady(t));",
                )
                if item != "pcb":
                    erc = invoke(
                        sid, "return await eda.sch_Drc.check(true,false,true);"
                    )
                    sch = invoke(
                        sid,
                        'return JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA"));',
                    )
                    export_boms(sid, "sch")
            pcb = invoke(
                sid, 'return JSON.parse(await eda.pcb_Net.getNetlist("JLCEDA"));'
            )
            export_boms(sid, "pcb")
            board = invoke(
                sid,
                """const earlyOutline=(await eda.pcb_PrimitivePolyline.getAll(undefined,11)).map(p=>({id:p.getState_PrimitiveId(),source:p.getState_Polygon().getSource()}));const parts=await eda.pcb_PrimitiveComponent.getAll();const pads={};for(const c of parts){pads[c.getState_Designator()]=(await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())).map(p=>[p.getState_PadNumber(),p.getState_X(),p.getState_Y(),p.getState_Net()]);}function states(obj){const keys=new Set();for(let t=obj;t&&t!==Object.prototype;t=Object.getPrototypeOf(t)){for(const k of Object.getOwnPropertyNames(t)){if(k.startsWith('getState_'))keys.add(k);}}const out={};for(const k of keys){try{out[k]=JSON.parse(JSON.stringify(obj[k]()));}catch{}}return out;}const freePads=(await eda.pcb_PrimitivePad.getAll()).map(states);const outlines={lines:(await eda.pcb_PrimitiveLine.getAll(undefined,11)).map(states),polylines:(await eda.pcb_PrimitivePolyline.getAll(undefined,11)).map(states)};return {drc:await eda.pcb_Drc.checkDetailed(),rats:await eda.pcb_Document.getRatlines(),stack:await eda.pcb_Layer.getStackup(),pads,freePads,outlines,earlyOutline};""",
            )
        finally:
            closed = cli("session", "close", "--session", sid, "--destroy")
        import shutil
        retained = OUT / "imported-project"
        if retained.exists():
            shutil.rmtree(retained)
        shutil.copytree(project.parent, retained)
    for k, v in [
        ("schematic-netlist", sch),
        ("pcb-netlist", pcb),
        ("board", board),
        ("erc", erc),
    ]:
        (OUT / (k + ".json")).write_text(
            json.dumps(v, ensure_ascii=False, indent=2) + "\n"
        )
    sn, pn = netlist(sch), netlist(pcb)
    parts = json.loads((P / "tools/parts.json").read_text())
    assert sn == pn, "Native schematic/PCB mismatch"
    expected = {
        (r, p): n
        for r, row in parts.items()
        for p, n in (t.split("=") for t in row["目标端点"].split())
    }
    assert {k: v for k, v in sn.items() if v} == expected, (
        "Native netlist vs BOM pin map"
    )
    assert len(board["pads"]) == len(parts)
    native_bom = {}
    for label, netdata in [("schematic", sch), ("PCB", pcb)]:
        components = {c["props"]["Designator"]: c for c in netdata["components"].values()}
        assert components.keys() == parts.keys()
        native_bom[label] = {}
        for ref, c in components.items():
            props = c["props"]
            assert props["Supplier Part"] == parts[ref]["C料号"], ref
            for key, expected_value in procurement_attributes(ref).items():
                assert props.get(key) == expected_value, (label, ref, key, props.get(key), expected_value)
            assert props["FootprintName"] == procurement(ref)["package"], (label, ref, props["FootprintName"])
            if label == "PCB":
                assert props["PCB Layer"] == "TopLayer", (ref, props["PCB Layer"])
            native_bom[label][ref] = {k: props[k] for k in [*procurement_attributes(ref), "FootprintName", "DeviceName", "Name"]}
    copper = [l["layerId"] for l in board["stack"]["layers"] if l["kind"] == "copper"]
    assert copper == [1, 2], copper
    from verify_assembly import verify_exports
    exported_boms = verify_exports()
    (OUT / "BOM-readback.json").write_text(json.dumps(native_bom, ensure_ascii=False, indent=2) + "\n")
    report = {
        "client": version,
        "mode": mode,
        "network": "bwrap --unshare-all; no network namespace access",
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "format_ok": validation["ok"],
        "native_erc": erc,
        "native_drc": board["drc"],
        "ratlines": board["rats"],
        "identical_pin_nets": True,
        "expected_pin_map_matches": True,
        "components": len(parts),
        "SMT_top": sum(p["装配方式"] == "SMT" for p in parts.values()),
        "THT_or_mixed_top": sum(p["装配方式"] != "SMT" for p in parts.values()),
        "BOM_procurement_identity_matches": True,
        "BOM_standard_packages_match": True,
        "BOM_native_exports": exported_boms,
        "copper_layer_ids": copper,
        "logical_pins": len(sn),
        "connected_pins": len(expected),
        "session_closed": closed,
        "manufacturing_exports": False,
        "client_imported_project_preserved": "checks/native/imported-project",
        "client_persisted_PCB_sha256": hashlib.sha256((OUT / "imported-project/pcb/PCB1.epcb2").read_bytes()).hexdigest(),
    }
    (OUT / "native.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
