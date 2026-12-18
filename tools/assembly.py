"""Canonical purchasing fields for the native project, separate from pad geometry."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "design/parts.json").read_text())
CATALOG = json.loads((ROOT / "design/assembly-metadata.json").read_text())["parts"]
assert set(CATALOG) == {p["C料号"] for p in PARTS.values()}


def procurement(ref):
    selected = PARTS[ref]
    entry = CATALOG[selected["C料号"]]
    # Existing planning models may append a human-readable rating to the MPN.
    assert selected["型号"] == entry["manufacturer_part"] or selected["型号"].startswith(
        entry["manufacturer_part"] + " "
    ), (ref, selected["型号"], entry)
    return entry


def device_title(ref):
    return procurement(ref)["manufacturer_part"]


def attributes(ref):
    entry = procurement(ref)
    return {
        "Supplier": "LCSC",
        "Supplier Part": PARTS[ref]["C料号"],
        "Manufacturer": entry["manufacturer"],
        "Manufacturer Part": entry["manufacturer_part"],
        "Supplier Footprint": entry["package"],
        "Value": entry["value"],
        "Comment": entry["comment"],
    }
