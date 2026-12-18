#!/usr/bin/env python3
"""Translate the V5 single sheet to EDA Pro 4.1.128 document records.

Run after schematic.py. The output comprises the non-PCB sections for merging
with the matching footprint and PCB records. Requires sexpdata 1.0.2.
"""

import argparse
import json
import uuid
from collections import defaultdict
from pathlib import Path

import sexpdata as sex
from assembly import attributes as procurement_attributes
from assembly import device_title, procurement
from schematic import NC_MAP, OUT, PARTS

# Fixed project revision timestamp (2026-12-17 00:00 UTC).
STAMP = 1797465600000
STYLE = {
    "strokeColor": None,
    "strokeStyle": None,
    "fillColor": None,
    "strokeWidth": None,
    "fillStyle": None,
}
TYPE = {
    "passive": "Undefined",
    "power_in": "Power",
    "power_out": "Power",
    "input": "IN",
    "output": "OUT",
    "bidirectional": "BI",
    "open_collector": "OUT",
    "open_emitter": "OUT",
}


def eid(key):
    return uuid.uuid5(uuid.NAMESPACE_URL, "otgateway-v5/" + key).hex


def children(node, kind):
    return [p for p in node[1:] if isinstance(p, list) and str(p[0]) == kind]


def field(node, kind):
    return children(node, kind)[0]


def scale(mm):
    """Map one 50 mil KiCad grid step to a 10-unit EDA Pro step."""
    return round(mm * 10 / 1.27, 4)


def point(record, tag="at", flip=True):
    _, x, y, *_ = field(record, tag)
    return (scale(x), scale(-y if flip else y))


def dump(item):
    return json.dumps(item, ensure_ascii=False, separators=(",", ":"))


class Document:
    def __init__(self, kind, identity):
        self.kind, self.identity = kind, identity
        self.records = []

    def add(self, kind, data, identity=None):
        ticket = len(self.records) + 1
        key = identity or f"e{ticket}"
        self.records.append(({"type": kind, "ticket": ticket, "id": key}, data))
        return key

    def element(self, kind, data):
        row = {"groupId": "", "locked": False, "zIndex": len(self.records) + 1}
        if self.kind == "SYMBOL":
            row["partId"] = self.part
        return self.add(kind, row | data)

    def attr(
        self,
        parent,
        key,
        value,
        pos=(None, None),
        align="LEFT_MIDDLE",
        visible=False,
        size=None,
        angle=0,
    ):
        return self.element(
            "ATTR",
            {
                "parentId": parent,
                "key": key,
                "value": value,
                "keyVisible": False,
                "valueVisible": visible,
                "x": pos[0],
                "y": pos[1],
                "rotation": angle,
                "color": None,
                "fillColor": None,
                "fontFamily": None,
                "fontSize": size,
                "strikeout": False,
                "underline": False,
                "italic": False,
                "fontWeight": False,
                "align": align,
                "version": "2.0",
            },
        )

    def render(self):
        header = {"type": "DOCHEAD", "ticket": len(self.records) + 1}
        body = {
            "docType": self.kind,
            "client": eid("client")[:16],
            "uuid": self.identity,
            "updateTime": STAMP,
            "version": str(STAMP),
            "editVersion": "4.1.128",
            "user": {},
        }
        return "".join(
            f"{dump(h)}||{dump(v)}|\n" for h, v in [(header, body), *self.records]
        )


def graphics(doc, node, bounds):
    kind = str(node[0])

    def coord(key):
        x, y = point(node, key, False)
        bounds.append((x, y))
        return x, y

    style = STYLE | {"strokeWidth": scale(field(field(node, "stroke"), "width")[1])}
    if kind == "rectangle":
        x1, y1 = coord("start")
        x2, y2 = coord("end")
        doc.element(
            "RECT",
            style
            | {
                "dotX1": x1,
                "dotY1": y1,
                "dotX2": x2,
                "dotY2": y2,
                "radiusX": 0,
                "radiusY": 0,
                "rotation": 0,
            },
        )
    elif kind == "polyline":
        points = [(scale(x), scale(y)) for _, x, y in field(node, "pts")[1:]]
        bounds.extend(points)
        filled = str(field(field(node, "fill"), "type")[1]) == "outline"
        if filled:
            style["fillColor"] = "#880000"
        doc.element(
            "POLY",
            style
            | {
                "points": [{"x": x, "y": y} for x, y in points],
                "closed": filled or points[0] == points[-1],
            },
        )
    elif kind == "circle":
        x, y = coord("center")
        r = scale(field(node, "radius")[1])
        bounds.extend([(x - r, y - r), (x + r, y + r)])
        doc.element("CIRCLE", style | {"centerX": x, "centerY": y, "radius": r})
    elif kind == "arc":
        x1, y1 = coord("start")
        xm, ym = coord("mid")
        x2, y2 = coord("end")
        doc.element(
            "ARC",
            style
            | {
                "startX": x1,
                "startY": y1,
                "referX": xm,
                "referY": ym,
                "endX": x2,
                "endY": y2,
            },
        )
    else:
        raise ValueError(kind)


def symbol_doc(ref, definition):
    title = f"V5_{ref}"
    doc = Document("SYMBOL", eid("symbol/" + ref))
    doc.part = title + ".1"
    doc.add("CANVAS", {"originX": 0, "originY": 0}, "CANVAS")
    part = {"title": doc.part}
    doc.add("PART", part, doc.part)
    prefix = field(definition, "property")[2] + "?"
    doc.attr("", "Symbol", title)
    doc.attr("", "Designator", prefix)
    art, pins = children(definition, "symbol")
    bounds = []
    for primitive in art[2:]:
        graphics(doc, primitive, bounds)
    xx, yy = zip(*bounds)
    part["BBOX"] = [min(xx), min(yy), max(xx), max(yy)]
    names = not children(field(definition, "pin_names"), "hide")
    numbers = not children(definition, "pin_numbers")
    contacts = {}
    for item in children(pins, "pin"):
        x, y = point(item, flip=False)
        angle = field(item, "at")[3]
        length = scale(field(item, "length")[1])
        key = doc.element(
            "PIN",
            {
                "display": True,
                "x": x,
                "y": y,
                # EDA Pro measures pin rotation clockwise. N.Q1 at lines
                # 1112 and 1122 uses 270 degrees for the lower pin.
                "rotation": (-angle) % 360,
                "length": length,
                "color": None,
                "pinShape": "NONE",
            },
        )
        number = field(item, "number")[1]
        name = field(item, "name")[1]
        contacts[number] = (key, x, y)
        dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[angle]
        align = "LEFT" if dx + dy > 0 else "RIGHT"
        inner = (x + dx * (length + 5), y + dy * (length + 5))
        end = (
            x + dx * length / 2 + (3 if dy else 0),
            y + dy * length / 2 + (0 if dy else 3),
        )
        doc.attr(
            key,
            "Pin Name",
            number if name == "~" else name,
            inner,
            align + "_MIDDLE",
            names,
            10,
            angle % 180,
        )
        doc.attr(
            key, "Pin Number", number, end, "CENTER_BOTTOM", numbers, 9, angle % 180
        )
        doc.attr(key, "Pin Type", TYPE[str(item[1])], (x, y))
    doc.add(
        "META",
        {
            "title": title,
            "description": PARTS[ref]["型号"],
            "tags": [],
            "docType": 2,
            "source": "",
        },
        "META",
    )
    return doc, contacts, prefix


def device_doc(ref, prefix):
    row = PARTS[ref]
    attrs = {
        **procurement_attributes(ref),
        "Add into BOM": "yes",
        "Convert to PCB": "yes",
        "Symbol": eid("symbol/" + ref),
        "Footprint": eid("fp/" + ref),
        "Designator": prefix,
        "Name": "={Value}",
        "Source": row["来源位置"],
        "Description": row["型号"] + " / " + row["装配方式"],
    }
    doc = Document("DEVICE", eid("device/" + ref))
    doc.add(
        "META",
        {
            "title": device_title(ref),
            "tags": [],
            "source": "",
            "images": [],
            "attributes": attrs,
        },
        "META",
    )
    return doc


def wire_groups(sheet, page):
    """Build one WIRE for each connected set of LINE segments.

    T junctions share explicit endpoints. Unjoined crossings share no vertex.
    Separate wires with the same NET attribute form a named network.
    """
    adjacent = defaultdict(set)
    for wire in children(sheet, "wire"):
        a, b = [(scale(x), scale(-y)) for _, x, y in field(wire, "pts")[1:]]
        adjacent[a].add(b)
        adjacent[b].add(a)
    labels = {point(item): item for item in children(sheet, "global_label")}
    if not labels.keys() <= adjacent.keys():
        raise ValueError("A net label has no wire segment")
    seen = {}
    for pt in adjacent:
        if pt in seen:
            continue
        edges = set()
        stack = [pt]
        vertices = set()
        while stack:
            p = stack.pop()
            if p in vertices:
                continue
            vertices.add(p)
            for q in adjacent[p]:
                edges.add(tuple(sorted([p, q])))
                stack.append(q)
        (key,) = vertices.intersection(labels)
        name = labels[key][1]
        seen.update(dict.fromkeys(vertices, name))
        line_group = page.element("WIRE", {})
        for (x1, y1), (x2, y2) in sorted(edges):
            page.add(
                "LINE",
                STYLE
                | {
                    "startX": x1,
                    "startY": y1,
                    "endX": x2,
                    "endY": y2,
                    "lineGroup": line_group,
                },
            )
        page.attr(line_group, "Relevance", "[]")
        side = "RIGHT" if field(labels[key], "at")[3] == 180 else "LEFT"
        page.attr(line_group, "NET", name, key, side + "_MIDDLE", True, 10)
    return seen


def component(page, item, library, nets, nc):
    props = {p[1]: p for p in children(item, "property")}
    ref = props["Reference"][2]
    x, y = point(item)
    sym, pins, prefix = symbol_doc(ref, library[field(item, "lib_id")[1]])
    shown = props.get("Rating", props["Value"])
    device = device_doc(ref, prefix)
    cid = page.element(
        "COMPONENT",
        {
            "partId": sym.part,
            "x": x,
            "y": y,
            "rotation": 0,
            "isMirror": False,
            "attrs": {},
        },
    )
    for key, value in [
        ("Symbol", sym.identity),
        ("Device", device.identity),
        ("Unique ID", "v5" + ref),
        ("Footprint", eid("fp/" + ref)),
        ("Reuse Block", ""),
        ("Group ID", ""),
        ("Channel ID", ""),
    ]:
        page.attr(cid, key, value)
    for key, prop in (("Designator", props["Reference"]), ("Name", shown)):
        pos = point(prop)
        just = children(field(prop, "effects"), "justify")
        side = str(just[0][1]).upper() if just else "CENTER"
        value = procurement(ref)["value"] if key == "Name" else prop[2]
        page.attr(cid, key, value, pos, side + "_MIDDLE", True, 11)
    expected = dict(term.split("=") for term in PARTS[ref]["目标端点"].split())
    mapped = {}
    for number, (pin, dx, dy) in pins.items():
        pos = x + dx, y + dy
        if pos in nc:
            page.attr(cid + "-" + pin, "NO_CONNECT", "yes", pos, "LEFT_TOP")
            nc.remove(pos)
        else:
            mapped[number] = nets[pos]
    if expected != mapped:
        raise ValueError((ref, expected, mapped))
    return sym, device


def drawing(page, sheet):
    for frame in children(sheet, "rectangle"):
        x1, y1 = point(frame, "start")
        x2, y2 = point(frame, "end")
        corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        page.element(
            "POLY",
            STYLE
            | {
                "strokeColor": "#214C7B",
                "points": [{"x": x, "y": y} for x, y in corners],
                "closed": True,
                "startShape": None,
                "endShape": None,
            },
        )
    for txt in children(sheet, "text"):
        x, y = point(txt)
        font = field(field(txt, "effects"), "font")
        page.element(
            "TEXT",
            {
                "x": x,
                "y": y,
                "rotation": 0,
                "value": txt[1],
                "color": "#214C7B",
                "fillColor": None,
                "fontFamily": None,
                "fontSize": field(font, "size")[1] * 10,
                "strikeout": False,
                "underline": False,
                "italic": False,
                "fontWeight": bool(children(font, "bold")),
                "align": "LEFT_MIDDLE",
                "version": "2.0",
            },
        )
    for y, txt in [
        (-2050, "OpenTherm Gateway   /   USB 5 V     •     V5"),
        (-2100, "ESP32-S3-WROOM-1U-N4"),
        (-2150, "50 × 35 mm   /   34 top SMT + 2 THT"),
        (-2200, "P1    /    2026-12-17"),
    ]:
        page.element(
            "TEXT",
            {
                "x": 2420,
                "y": y,
                "rotation": 0,
                "value": txt,
                "color": "#214C7B",
                "fillColor": None,
                "fontFamily": None,
                "fontSize": 18,
                "strikeout": False,
                "underline": False,
                "italic": False,
                "fontWeight": True,
                "align": "LEFT_MIDDLE",
                "version": "2.0",
            },
        )


def export():
    sheet = sex.loads((OUT / "OTGateway.kicad_sch").read_text(encoding="utf-8"))
    library = {s[1]: s for s in children(field(sheet, "lib_symbols"), "symbol")}
    board = Document("BOARD", eid("board"))
    board.add("META", {"title": "OTGateway-V5", "zIndex": 1}, "META")
    sch = Document("SCH", eid("sch"))
    sch.add(
        "META",
        {"title": "Schematic1", "source": "", "board": board.identity, "zIndex": None},
        "META",
    )
    page = Document("SCH_PAGE", eid("page"))
    page.add("CANVAS", {"originX": 0, "originY": 0}, "CANVAS")
    page.add(
        "META",
        {"title": "P1", "source": "", "schematic": sch.identity, "zIndex": 1},
        "META",
    )
    drawing(page, sheet)
    nets = wire_groups(sheet, page)
    nc = {point(item) for item in children(sheet, "no_connect")}
    symbols, devices = [], []
    for item in children(sheet, "symbol"):
        if str(field(item, "on_board")[1]) == "no":
            continue
        symbol, device = component(page, item, library, nets, nc)
        symbols.append(symbol)
        devices.append(device)
    if nc or len({s.identity for s in symbols}) != len(PARTS):
        raise ValueError("Incomplete reference or NC mapping")
    config = Document("CONFIG", "CONFIG")
    config.add(
        "UNIVERSAL",
        {
            "allowLibRename": True,
            "multipartCrossLayer": False,
            "defaultNetName": True,
            "wireMultipleNet": True,
            "netFlagCrossLayerConnection": True,
            "netLabelCrossPageConnection": True,
            "busGenerateNetClass": True,
            "relevanceDisplayRow": "SINGLE",
            "relevanceBelongSchPage": "NAME",
            "relevanceLocation": "ZONE",
        },
        "UNIVERSAL",
    )
    config.add("META", {"defaultSheet": ""}, "META")
    return "".join(
        doc.render() for doc in [*symbols, *devices, board, sch, page, config]
    )


def verify(text):
    """Reconstruct pin nets from serialized Pro wire endpoints and pin offsets."""
    docs = {}
    by_type = defaultdict(list)
    for line in text.splitlines():
        if not line:
            continue
        h, payload = line.removesuffix("|").split("||", 1)
        header = json.loads(h)
        kind = header["type"]
        if kind == "DOCHEAD":
            body = json.loads(payload)
            identity = body["uuid"]
            if identity in docs:
                raise ValueError(f"Duplicate document {identity}")
            doc = docs[identity] = defaultdict(dict)
            by_type[body["docType"]].append(identity)
        elif (
            kind in {"ATTR", "COMPONENT", "META", "PIN", "WIRE", "LINE", "PART"}
            and payload
        ):
            key = header["id"]
            if key in doc[kind]:
                raise ValueError(f"Duplicate {kind}.{key}")
            doc[kind][key] = json.loads(payload)

    def attributes(document):
        lookup = defaultdict(dict)
        for attr in document["ATTR"].values():
            lookup[attr["parentId"]][attr["key"]] = attr["value"]
        return lookup

    (page_id,) = by_type["SCH_PAGE"]
    page = docs[page_id]
    sch = docs[page["META"]["META"]["schematic"]]
    if sch["META"]["META"]["board"] != eid("board") or eid("board") not in docs:
        raise ValueError("Missing board link")
    attrs = attributes(page)
    vertices = {}
    for segment in page["LINE"].values():
        group = segment["lineGroup"]
        if group not in page["WIRE"]:
            raise ValueError(f"Unknown wire group {group}")
        net = attrs[group]["NET"]
        for end in ("start", "end"):
            point = segment[end + "X"], segment[end + "Y"]
            if vertices.setdefault(point, net) != net:
                raise ValueError(f"Multiple nets meet at {point}")
    assigned = 0
    unused = 0
    refs = set()
    for key, instance in page["COMPONENT"].items():
        a = attrs[key]
        ref = a["Designator"]
        row = PARTS[ref]
        if ref in refs or a["Unique ID"] != "v5" + ref:
            raise ValueError(f"Duplicate or unexpected ID for {ref}")
        refs.add(ref)
        symbol = docs[a["Symbol"]]
        device = docs[a["Device"]]["META"]["META"]["attributes"]
        if (
            instance["partId"] not in symbol["PART"]
            or device["Symbol"] != a["Symbol"]
            or device["Footprint"] != a["Footprint"]
            or by_type["FOOTPRINT"]
            and device["Footprint"] not in by_type["FOOTPRINT"]
            or device["Supplier Part"] != row["C料号"]
            or any(device.get(k) != v for k, v in procurement_attributes(ref).items())
        ):
            raise ValueError(f"Library mismatch for {ref}")
        pin_attrs = attributes(symbol)
        actual = {}
        for pin_id, pin in symbol["PIN"].items():
            num = pin_attrs[pin_id]["Pin Number"]
            point = instance["x"] + pin["x"], instance["y"] + pin["y"]
            if attrs[f"{key}-{pin_id}"].get("NO_CONNECT") == "yes":
                if num not in NC_MAP.get(ref,set()) or point in vertices:
                    raise ValueError(f"Unexpected NC {ref}.{num}")
                unused += 1
            else:
                actual[num] = vertices[point]
                assigned += 1
        if actual != dict(term.split("=") for term in row["目标端点"].split()):
            raise ValueError(f"Check wires for {ref}")
    if (
        refs != PARTS.keys()
        or assigned != sum(len(r["目标端点"].split()) for r in PARTS.values())
        or unused != sum(len(x) for x in NC_MAP.values())
    ):
        raise ValueError("Missing or excess parts, assigned pins or no-connects")
    return {
        "parts": len(refs),
        "nets": len(set(vertices.values())),
        "assigned": assigned,
        "nc": unused,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, nargs="?", default=Path("/tmp/ot-kicad/esch.epru")
    )
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(export(), encoding="utf-8")
    print(verify(args.output.read_text(encoding="utf-8")))
