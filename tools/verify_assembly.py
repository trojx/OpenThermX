"""Verify client-exported BOMs and restrict the repair to purchasing metadata."""

import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from assembly import CATALOG, PARTS, attributes, device_title, procurement

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "history/before-bom-metadata-fix"
PACKAGE = ROOT / "嘉立创EDA/OTGateway-V5.epro2"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_bom(path):
    data = path.read_bytes()
    text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def verify_exports():
    expected = defaultdict(set)
    for ref, part in PARTS.items():
        expected[part["C料号"]].add(ref)
    reports = {}
    for kind in ["sch", "pcb"]:
        for style in ["default", "with-device"]:
            path = ROOT / f"checks/native/BOM-{kind}-{style}.tsv"
            rows = read_bom(path)
            assert len(rows) == len(expected) == 23, (path, len(rows))
            found = set()
            codes = set()
            for row in rows:
                code = row["Supplier Part"]
                assert code not in codes, (path, "duplicate supplier code", code)
                codes.add(code)
                refs = set(filter(None, re.split(r"[,，\s]+", row["Designator"])))
                assert refs == expected[code], (path, code, refs, expected[code])
                assert not found & refs, (path, "duplicate references", refs)
                assert int(row["Quantity"]) == len(refs), (path, row)
                found |= refs
                ref = min(refs)
                for key, value in attributes(ref).items():
                    if key != "Supplier Footprint":
                        assert row[key] == value, (path, code, key, row[key], value)
                assert row["Footprint"] == procurement(ref)["package"], (path, code, row)
                if style == "with-device":
                    assert row["Device"] == device_title(ref), (path, code, row["Device"])
                    assert row["Name"] == procurement(ref)["value"], (path, code, row["Name"])
            assert found == PARTS.keys() and codes == expected.keys(), path
            reports[f"{kind}-{style}"] = {
                "rows": len(rows), "quantity": sum(int(r["Quantity"]) for r in rows),
                "all_references_once": True, "standard_package_names": True,
                "no_split_supplier_codes": True, "sha256": digest(path),
            }
    return reports


def documents(path):
    with ZipFile(path) as archive:
        source = archive.read("OTGateway-V5.epru").decode()
    result = {}
    for line in source.splitlines():
        head, body = line.split("||", 1)
        head, body = json.loads(head), json.loads(body[:-1])
        if head["type"] == "DOCHEAD":
            doc = {"head": body, "records": {}}
            result[body["uuid"]] = doc
        else:
            doc["records"][head["type"], head["id"]] = (head, body)
    return result


def verify_change_boundary():
    unchanged = [
        "OTGateway.kicad_pcb", "OTGateway.kicad_sch", "OTGateway.kicad_pro",
        "V5.kicad_sym", "bom-plan.csv", "design/parts.json", "design/placement.json",
        "tools/footprints.json",
    ]
    for name in unchanged:
        assert (ROOT / name).read_bytes() == (BASELINE / name).read_bytes(), name
    original_hashes = json.loads((BASELINE / "artifact-sha256.json").read_text())["files"]
    for path in (ROOT / "V5.pretty").glob("*.kicad_mod"):
        # The original local library is independent of native library display names.
        assert digest(path) == original_hashes[str(path.relative_to(ROOT))], path
    old = documents(BASELINE / "嘉立创EDA/OTGateway-V5.epro2")
    new = documents(PACKAGE)
    assert old.keys() == new.keys(), "Document identities changed"
    changes = Counter()
    allowed_attrs = set(attributes(next(iter(PARTS))))
    for uid, current in new.items():
        previous = old[uid]
        assert current["head"] == previous["head"], uid
        assert current["records"].keys() == previous["records"].keys(), uid
        doc_type = current["head"]["docType"]
        for key, (head, body) in current["records"].items():
            old_head, old_body = previous["records"][key]
            assert head == old_head, (uid, key)
            if body == old_body:
                continue
            expected = json.loads(json.dumps(old_body))
            if doc_type == "FOOTPRINT" and key[0] == "META":
                assert body["title"] in {c["package"] for c in CATALOG.values()}
                expected["title"] = body["title"]
            elif doc_type == "FOOTPRINT" and key[0] == "ATTR" and body["key"] == "Footprint":
                assert body["value"] in {c["package"] for c in CATALOG.values()}
                expected["value"] = body["value"]
            elif doc_type == "DEVICE" and key[0] == "META":
                expected["title"] = body["title"]
                for attr in allowed_attrs:
                    expected["attributes"][attr] = body["attributes"][attr]
            elif doc_type == "PCB" and key[0] == "COMPONENT":
                old_device = json.loads(expected["attrs"]["DeviceName"])
                new_device = json.loads(body["attrs"]["DeviceName"])
                old_device["name"] = new_device["name"]
                assert old_device == new_device, (uid, key)
                expected["attrs"]["DeviceName"] = body["attrs"]["DeviceName"]
            elif doc_type == "SCH_PAGE" and key[0] == "ATTR" and body["key"] == "Name":
                expected["value"] = body["value"]
            else:
                raise AssertionError(("Non-metadata change", uid, doc_type, key))
            assert body == expected, ("Unexpected field change", uid, key)
            changes[f"{doc_type}/{key[0]}"] += 1
    return {"unchanged_inputs": unchanged, "native_document_ids_unchanged": True,
            "native_non_metadata_records_unchanged": True, "changed_records": dict(changes)}


def main():
    report = {"status": "PASS", "archive_sha256": digest(PACKAGE),
              "exports": verify_exports(), "change_boundary": verify_change_boundary(),
              "online_factory_check_performed": False}
    (ROOT / "checks/assembly.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("Native BOM and unchanged PCB geometry: PASS (23 rows / 36 placements)")
    return report


if __name__ == "__main__":
    main()
