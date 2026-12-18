#!/usr/bin/env python3
"""Build the EasyEDA Pro 4.1.128 PCB and 36 footprint sections.

Uses KiCad 9 pcbnew with the same sexpdata environment as easy_sch.py.
The board must already be routed and filled. No source designs are modified.
"""

import argparse
import itertools
import json
import math
from collections import Counter
from pathlib import Path

import pcbnew as pcb
from assembly import device_title, procurement
from easy_sch import Document, dump, eid
from easy_sch import export as schematic
from footprints import source_lines
from schematic import OUT, PARTS

LAYER = {
    pcb.F_Cu: 1,
    pcb.In1_Cu: 15,
    pcb.In2_Cu: 16,
    pcb.B_Cu: 2,
    pcb.F_SilkS: 3,
    pcb.B_SilkS: 4,
    pcb.F_Mask: 5,
    pcb.B_Mask: 6,
    pcb.F_Paste: 7,
    pcb.B_Paste: 8,
    pcb.F_Fab: 9,
    pcb.B_Fab: 10,
    pcb.Edge_Cuts: 11,
    pcb.Dwgs_User: 14,
    pcb.Cmts_User: 13,
    pcb.User_1: 14,
    pcb.User_2: 14,
}
CU = (pcb.F_Cu, pcb.B_Cu)
N = source_lines("N")
NET = json.loads(N[2370 - 1].split("||")[1][:-1])
ORIGIN = (100, 115)
HOLES = {"H1", "H2", "H3", "H4"}


def mil(mm):
    return round(mm / 0.0254, 7)


def xy(p):
    """Top-view lower-left origin. Both X and Y increase in EDA Pro."""
    return mil(pcb.ToMM(p.x) - ORIGIN[0]), mil(ORIGIN[1] - pcb.ToMM(p.y))


def template(first, last):
    for line in N[first - 1 : last]:
        h, data = line.split("||", 1)
        item = json.loads(h)
        data = json.loads(data[:-1])
        # The source predates the required 4.1.128 display/stack preferences.
        if item["type"] == "CANVAS":
            data.update(layerBrightness="NORMAL")
        elif item["type"] == "PREFERENCE":
            data.update(preferenceConfig="")
        yield item["type"], item["id"], data


def element(doc, kind, **kwargs):
    item = {"groupId": 0, "locked": False, "zIndex": len(doc.records) + 1}
    if doc.kind == "PCB":
        item.update(partitionId="")
    return doc.add(kind, item | kwargs)


def attr(doc, parent, key, value, layer=3, pos=(None, None)):
    return element(
        doc,
        "ATTR",
        parentId=parent,
        layerId=layer,
        x=pos[0],
        y=pos[1],
        key=key,
        value=value,
        keyVisible=False,
        valueVisible=False,
        fontFamily="default",
        fontSize=mil(0.8),
        strokeWidth=mil(0.12),
        bold=False,
        italic=False,
        origin="CENTER_MIDDLE",
        angle=0,
        reverse=False,
        expansion=0,
        mirror=False,
    )


def land(doc, pin, x, y, w, h, shape, drill, plated=True):
    hole = None
    if drill[0]:
        hole = {
            "holeType": "ROUND" if drill[0] == drill[1] else "SLOT",
            "width": mil(drill[0]),
            "height": mil(drill[1]),
        }
    copper = {
        "padType": {
            "roundrect": "RECT",
            "rect": "RECT",
            "circle": "ELLIPSE",
            "oval": "OVAL",
        }[shape],
        "width": mil(w),
        "height": mil(h),
    }
    if copper["padType"] == "RECT":
        copper["radius"] = 50 if shape == "roundrect" else 0
    return element(
        doc,
        "PAD",
        netName="",
        layerId=12 if hole else 1,
        num=pin,
        centerX=mil(x),
        centerY=mil(-y),
        padAngle=0,
        hole=hole,
        defaultPad=copper,
        specialPad=[],
        padOffsetX=0,
        padOffsetY=0,
        relativeAngle=0,
        plated=plated,
        padType="NORMAL",
        topSolderExpansion=0,
        bottomSolderExpansion=0,
        topPasteExpansion=None,
        bottomPasteExpansion=None,
        locked=not plated,
        connectMode=None,
        spokeSpace=None,
        spokeWidth=None,
        spokeAngle=None,
        unusedInnerLayers=[],
        padLen=0,
    )


def path(points, close=True):
    pairs = list(points)
    if close and pairs[-1] != pairs[0]:
        pairs.append(pairs[0])
    return [*pairs[0], "L", *(v for pair in pairs[1:] for v in pair)]


def footprint(ref, data):
    doc = Document("FOOTPRINT", eid("fp/" + ref))
    for kind, key, v in template(328, 348):
        doc.add(kind, v, key)
    x0, y0, x1, y1 = data["body"]
    outline = [(mil(x), mil(-y)) for x, y in ((x0, y0), (x0, y1), (x1, y1), (x1, y0))]
    element(
        doc,
        "POLY",
        netName="",
        layerId=48,
        width=2,
        path=path(outline),
        polyType="NORMAL",
    )
    pads = [(p, land(doc, **p)) for p in data["pads"]]
    name = procurement(ref)["package"]
    attr(doc, "", "Footprint", name)
    attr(doc, "", "Designator", ref.rstrip("0123456789") + "?")
    doc.add("NET", NET, dump(["NET", ""]))
    doc.add(
        "PRIMITIVE", {"display": False, "pick": True}, dump(["PRIMITIVE", "PROPERTY"])
    )
    doc.add(
        "META",
        {"title": name, "description": PARTS[ref]["型号"], "tags": [], "source": ""},
        "META",
    )
    return doc, pads


def pad_net(p):
    name = p.GetNetname()
    return "" if name.startswith("unconnected-(") else name


def board_header(board):
    doc = Document("PCB", eid("pcb"))
    doc.add(
        "META",
        {
            "title": "PCB1",
            "parent": "",
            "source": "",
            "board": eid("board"),
            "zIndex": None,
        },
        "META",
    )
    project = json.loads((OUT / "OTGateway.kicad_pro").read_text())["board"][
        "design_settings"
    ]
    settings = project["rules"]
    clearance = mil(settings["min_clearance"])
    min_track = mil(settings["min_track_width"])
    for kind, key, data in template(2242, 2369):
        if kind == "LAYER":
            if data["layerId"] in (15, 16):
                data.update(use=False, show=False)
        elif kind == "LAYER_PHYS":
            if json.loads(key)[1] == 361:
                data.update(thickness=mil(1.53), material="FR4", permittivity=4.5)
            if json.loads(key)[1] in (1, 2):
                data.update(thickness=mil(0.035))
            if json.loads(key)[1] in (5, 6):
                data.update(thickness=mil(0.015), permittivity=3.8)
        elif kind == "RULE_TEMPLATE":
            data["name"] = "V5 2L / 1 oz"
        elif kind == "RULE":
            rule = json.loads(key)[1]
            rc = data["ruleContext"]
            if data["ruleState"] != "DEFAULT":
                continue
            if rule == "SOLDER":
                rc.update(padTopExpan=0, padBotExpan=0)
            elif rule == "TRACK":
                rc["track"]["content"][0]["stroMin"] = min_track
            elif rule == "OTHER":
                rc.update(holeClearance=mil(settings["min_hole_to_hole"]))
            elif rule == "RADIUS":
                rc.update(
                    minRadius=mil(settings["min_via_diameter"] / 2),
                    minInner=mil(settings["min_through_hole_diameter"] / 2),
                )
            elif rule == "DIFFER_ENTAIL":
                dims = project["diff_pair_dimensions"][0]
                rc["stroWidth"]["content"][0].update(
                    stroMin=min_track, stroDef=mil(dims["width"])
                )
                rc["spacing"]["content"][0].update(
                    spacMin=clearance, spacDef=mil(dims["gap"])
                )
            elif rule == "AUTO_ROUTER":
                rc["layers"] = [1, 2, 12]
            elif rule == "SAFE":
                matrix = rc["safeSpacing"][0]["content"]
                for r in range(8):
                    for c in range(r + 1):
                        matrix[r][c] = clearance
                matrix[11] = [mil(settings["min_copper_edge_clearance"])] * 12
                matrix[12] = [mil(settings["min_hole_clearance"])] * 13
                matrix[12][12] = mil(settings["min_hole_to_hole"])
            elif rule == "COPPER":
                for pad in ("sglPad", "mulPad"):
                    rc[pad]["content"][0]["connType"] = "DIRECT"
        elif kind == "PRIMITIVE" and json.loads(key)[1] == "RATLINE":
            data["display"] = True
        doc.add(kind, data, key)
    names = {pad_net(p) for p in board.GetPads()} | {
        t.GetNetname() for t in board.GetTracks()
    }
    for name in sorted(names | {""}):
        doc.add("NET", NET, dump(["NET", name]))
    return doc


def channel_ids():
    """P1 channel numbers follow component insertion order in the native netlist."""
    page = parse(schematic())[eid("page")]
    refs = {
        a["parentId"]: a["value"]
        for a in page["ATTR"].values()
        if a["key"] == "Designator"
    }
    return {refs[cid]: f"$1e{i}" for i, cid in enumerate(page["COMPONENT"], 1)}


def board_item(doc, fp, pads, channel):
    ref = fp.GetReference()
    angle = fp.GetOrientationDegrees()
    pos = xy(fp.GetPosition())
    layer = LAYER[fp.GetLayer()]
    key = element(
        doc,
        "COMPONENT",
        layerId=layer,
        x=pos[0],
        y=pos[1],
        angle=angle,
        attrs={
            "Reuse Block": "",
            "Group ID": "",
            "Channel ID": channel,
            "Unique ID": "v5" + ref,
            "DeviceName": dump(
                {
                    "name": device_title(ref),
                    "source": "",
                    "uuid": eid("device/" + ref),
                }
            ),
        },
        footprintPrimitives=True,
        locked=fp.IsLocked(),
    )
    candidate = {p.GetNumber(): pad_net(p) for p in fp.Pads()}
    for p, pid in pads:
        number = p["pin"]
        doc.add(
            "PAD_NET",
            {"partitionId": "", "padNet": candidate[number], "padLen": 0},
            dump(["PAD_NET", key, number, pid]),
        )
    attr(doc, key, "Footprint", eid("fp/" + ref), layer + 2)
    attr(doc, key, "Designator", ref, layer + 2, pos)
    attr(doc, key, "Device", eid("device/" + ref), layer + 2)


def track(doc, t):
    net = t.GetNetname()
    if isinstance(t, pcb.PCB_VIA):
        x, y = xy(t.GetPosition())
        element(
            doc,
            "VIA",
            netName=net,
            ruleName="",
            centerX=x,
            centerY=y,
            holeDiameter=mil(pcb.ToMM(t.GetDrillValue())),
            viaDiameter=mil(pcb.ToMM(t.GetWidth(pcb.F_Cu))),
            viaType="NORMAL",
            topSolderExpansion=None,
            bottomSolderExpansion=None,
            unusedInnerLayers=[],
        )
    elif t.GetClass() == "PCB_TRACK":
        x1, y1 = xy(t.GetStart())
        x2, y2 = xy(t.GetEnd())
        element(
            doc,
            "LINE",
            netName=net,
            layerId=LAYER[t.GetLayer()],
            startX=x1,
            startY=y1,
            endX=x2,
            endY=y2,
            width=mil(pcb.ToMM(t.GetWidth())),
        )
    else:
        raise ValueError(t.GetClass())


def contours(polys):
    """Convert fractured KiCad islands into exterior + hole rings."""
    shape = polys.CloneDropTriangulation()
    shape.Unfracture()
    for i in range(shape.OutlineCount()):
        rings = [
            shape.COutline(i),
            *(shape.CHole(i, j) for j in range(shape.HoleCount(i))),
        ]
        yield [
            path(xy(ring.CPoint(j)) for j in range(ring.PointCount())) for ring in rings
        ]


def fill(doc, layer, net, rings):
    element(
        doc,
        "FILL",
        netName=net,
        layerId=layer,
        width=0,
        fillStyle="SOLID",
        path=rings,
        isBridgingCopper=False,
        networkList=[],
        refs=[],
    )


def mounting_rule(ring):
    """Avoid shared FILL/REGION edges while retaining the full Ø6 mm keepout."""
    values = ring[:2] + ring[3:-2]
    xx, yy = values[::2], values[1::2]
    cx, cy = (max(xx) + min(xx)) / 2, (max(yy) + min(yy)) / 2
    points = []
    for x, y in zip(xx, yy):
        radius = math.hypot(x - cx, y - cy)
        if len(xx) != 80 or abs(mm(radius) - 3.03) > 0.00001:
            raise ValueError("Unexpected M2 keepout")
        scale = mil(3.005) / radius
        points.append(
            (round(cx + (x - cx) * scale, 7), round(cy + (y - cy) * scale, 7))
        )
    return path(points)


def zone(doc, z):
    for layer in CU:
        if not z.IsOnLayer(layer):
            continue
        if z.GetIsRuleArea():
            flags = [
                key
                for key, flag in (
                    ("COMPONENT", z.GetDoNotAllowFootprints()),
                    ("TRACK", z.GetDoNotAllowTracks()),
                    ("COPPER", z.GetDoNotAllowCopperPour()),
                    ("VIA", z.GetDoNotAllowVias()),
                    ("FILL", z.GetDoNotAllowCopperPour()),
                )
                if flag
            ]
            for rings in contours(z.Outline()):
                if z.GetZoneName() in {h + " M2" for h in HOLES}:
                    rings[0] = mounting_rule(rings[0])
                element(
                    doc,
                    "REGION",
                    layerId=LAYER[layer],
                    width=0.2,
                    prohibitType=flags,
                    path=rings,
                    name=z.GetZoneName() or None,
                    regionType="PROHIBIT",
                    locked=True,
                )
        else:
            if not z.IsFilled():
                raise ValueError(f"Refill zones before exporting {z.GetNetname()}")
            for rings in contours(z.GetFilledPolysList(layer)):
                fill(doc, LAYER[layer], z.GetNetname(), rings)


def drawing(doc, item):
    if item.GetLayer() in (pcb.F_CrtYd, pcb.B_CrtYd):
        return
    layer = LAYER[item.GetLayer()]
    if isinstance(item, pcb.PCB_TEXT):
        if not item.IsVisible():
            return
        x, y = xy(item.GetPosition())
        hor = {-1: "LEFT", 0: "CENTER", 1: "RIGHT"}[int(item.GetHorizJustify())]
        ver = {-1: "TOP", 0: "MIDDLE", 1: "BOTTOM"}[int(item.GetVertJustify())]
        element(
            doc,
            "STRING",
            layerId=layer,
            x=x,
            y=y,
            text=item.GetShownText(False),
            fontFamily="default",
            fontSize=mil(pcb.ToMM(item.GetTextHeight())),
            strokeWidth=mil(pcb.ToMM(item.GetTextThickness())),
            bold=item.IsBold(),
            italic=item.IsItalic(),
            origin=hor + "_" + ver,
            angle=item.GetDrawRotation().AsDegrees() * (-1 if item.IsMirrored() else 1),
            reverse=False,
            expansion=0,
            mirror=item.IsMirrored() ^ (layer in (4, 10)),
        )
        return
    typ = item.GetShape()
    if typ == pcb.SHAPE_T_RECT:
        coords = path(xy(p) for p in item.GetRectCorners())
    elif typ == pcb.SHAPE_T_SEGMENT:
        coords = path([xy(item.GetStart()), xy(item.GetEnd())], False)
    elif typ == pcb.SHAPE_T_CIRCLE:
        coords = ["CIRCLE", *xy(item.GetCenter()), mil(pcb.ToMM(item.GetRadius()))]
    elif typ == pcb.SHAPE_T_POLY:
        for rings in contours(item.GetPolyShape()):
            if item.IsFilled():
                fill(doc, layer, item.GetNetname(), rings)
            else:
                for ring in rings:
                    element(
                        doc,
                        "POLY",
                        netName="",
                        layerId=layer,
                        width=mil(pcb.ToMM(item.GetWidth())),
                        path=ring,
                        polyType="NORMAL",
                    )
        return
    else:
        raise ValueError(f"Unsupported drawing {item.GetClass()} {typ}")
    if item.IsFilled():
        fill(doc, layer, item.GetNetname(), [coords])
    else:
        element(
            doc,
            "POLY",
            netName="",
            layerId=layer,
            width=mil(pcb.ToMM(item.GetWidth())),
            path=coords,
            locked=layer == 11,
            polyType="BOARD_OUTLINE" if layer == 11 else "NORMAL",
        )


def export(board):
    if board.GetCopperLayerCount() != 2:
        raise ValueError("Expected two copper layers")
    library = json.loads(Path(__file__).with_name("footprints.json").read_text())
    doc = board_header(board)
    channels = channel_ids()
    fpdocs = []
    instances = {fp.GetReference(): fp for fp in board.GetFootprints()}
    if set(instances) != set(PARTS) | HOLES:
        raise ValueError(set(instances) ^ (set(PARTS) | HOLES))
    for ref in sorted(instances):
        fp = instances[ref]
        if ref in HOLES:
            (p,) = fp.Pads()
            if (
                p.GetAttribute() != pcb.PAD_ATTRIB_NPTH
                or p.GetDrillSizeX() != pcb.FromMM(2.2)
            ):
                raise ValueError(ref)
            x, y = pcb.ToMM(p.GetPosition())
            land(
                doc,
                ref,
                x - ORIGIN[0],
                y - ORIGIN[1],
                2.2,
                2.2,
                "circle",
                (2.2, 2.2),
                plated=False,
            )
        else:
            package, pads = footprint(ref, library[ref])
            fpdocs.append(package.render())
            board_item(doc, fp, pads, channels[ref])
        for item in fp.GraphicalItems():
            drawing(doc, item)
        for field in fp.GetFields():
            if field.IsVisible():
                drawing(doc, field)
    for item in board.GetDrawings():
        drawing(doc, item)
    for route in board.GetTracks():
        track(doc, route)
    for area in board.Zones():
        zone(doc, area)
    return "".join(fpdocs) + doc.render()


def mm(mils):
    return round(mils * 0.0254, 5)


def parse(text):
    docs = {}
    for line in text.splitlines():
        head, raw = map(json.loads, line.removesuffix("|").split("||", 1))
        kind = head["type"]
        if kind == "DOCHEAD":
            doc = docs.setdefault(raw["uuid"], {})
            if doc:
                raise ValueError("Duplicate document")
            continue
        values = doc.setdefault(kind, {})
        if head["id"] in values:
            raise ValueError("Duplicate record")
        values[head["id"]] = raw
    return docs


def verify(text, board):
    """Read back all pads, mounting holes, tracks, vias, islands and cutouts."""
    docs = parse(text)
    data = docs[eid("pcb")]
    if data["META"]["META"]["board"] != eid("board"):
        raise ValueError("PCB1 board id")
    attrs = {}
    for a in data["ATTR"].values():
        attrs.setdefault(a["parentId"], {})[a["key"]] = a["value"]
    bindings = {
        tuple(json.loads(k)[1:]): v["padNet"] for k, v in data["PAD_NET"].items()
    }
    checks = Counter()
    for cid, comp in data["COMPONENT"].items():
        a = attrs[cid]
        ref = a["Designator"]
        target = dict(t.split("=") for t in PARTS[ref]["目标端点"].split())
        if (
            comp["attrs"]["Unique ID"] != "v5" + ref
            or a["Device"] != eid("device/" + ref)
            or a["Footprint"] != eid("fp/" + ref)
        ):
            raise ValueError(ref)
        theta = math.radians(comp["angle"])
        c, s = math.cos(theta), math.sin(theta)
        for pid, p in docs[a["Footprint"]]["PAD"].items():
            pin = p["num"]
            net = bindings.pop((cid, pin, pid))
            if net != target.get(pin, ""):
                raise ValueError((ref, pin, net))
            x, y = p["centerX"], p["centerY"]
            if comp["layerId"] == 2:
                y = -y
            X = mm(comp["x"] + x * c - y * s)
            Y = mm(comp["y"] + x * s + y * c)
            copper = p["defaultPad"]
            w, h = mm(copper["width"]), mm(copper["height"])
            hole = p["hole"] or {"width": 0, "height": 0}
            dx, dy = mm(hole["width"]), mm(hole["height"])
            if comp["angle"] % 180:
                w, h = h, w
                dx, dy = dy, dx
            checks[ref, pin, net, X, Y, w, h, dx, dy] += 1
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            x, y = map(mm, xy(p.GetPosition()))
            w, h = pcb.ToMM(p.GetSize())
            dx, dy = pcb.ToMM(p.GetDrillSize())
            if p.GetOrientationDegrees() % 180:
                w, h = h, w
                dx, dy = dy, dx
            if ref in HOLES:
                hpad = next(v for v in data["PAD"].values() if v["num"] == ref)
                if (
                    hpad["plated"]
                    or hpad["netName"]
                    or mm(hpad["centerX"]) != x
                    or mm(hpad["centerY"]) != y
                    or mm(hpad["hole"]["width"]) != dx
                ):
                    raise ValueError(ref)
                continue
            checks[ref, p.GetNumber(), pad_net(p), x, y, w, h, dx, dy] -= 1
    unmatched = {k: v for k, v in checks.items() if v}
    if (
        unmatched
        or bindings
        or sum(len(d.get("PAD", {})) for d in docs.values() if d is not data)
        != sum(len(v["pads"]) for v in __import__("layout").foot.values())
    ):
        raise ValueError(("PCB pad readback", list(unmatched.items())[:5], bindings))
    segments = Counter()
    vias = Counter()
    for t in board.GetTracks():
        w = mil(
            pcb.ToMM(
                t.GetWidth(pcb.F_Cu) if isinstance(t, pcb.PCB_VIA) else t.GetWidth()
            )
        )
        if isinstance(t, pcb.PCB_VIA):
            vias[
                t.GetNetname(),
                *xy(t.GetPosition()),
                w,
                mil(pcb.ToMM(t.GetDrillValue())),
            ] += 1
        else:
            segments[
                t.GetNetname(),
                LAYER[t.GetLayer()],
                *xy(t.GetStart()),
                *xy(t.GetEnd()),
                w,
            ] += 1
    for t in data.get("LINE", {}).values():
        segments[
            t["netName"],
            t["layerId"],
            t["startX"],
            t["startY"],
            t["endX"],
            t["endY"],
            t["width"],
        ] -= 1
    for t in data.get("VIA", {}).values():
        vias[
            t["netName"],
            t["centerX"],
            t["centerY"],
            t["viaDiameter"],
            t["holeDiameter"],
        ] -= 1
    if any(segments.values()) or any(vias.values()):
        raise ValueError("Routing readback")
    areas = Counter()
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        for layer in CU:
            if z.IsOnLayer(layer):
                areas[LAYER[layer], z.GetNetname()] += (
                    z.GetFilledPolysList(layer).Area() / 1e12
                )
    for f in data.get("FILL", {}).values():
        if f["layerId"] not in (1, 15, 16, 2):
            continue
        for i, ring in enumerate(f["path"]):
            coords = ring[:2] + ring[3:]
            pairs = list(zip(coords[::2], coords[1::2]))
            area = (
                abs(
                    sum(x * v - y * u for (x, y), (u, v) in itertools.pairwise(pairs))
                    / 2
                )
                * 0.0254**2
            )
            areas[f["layerId"], f["netName"]] -= area if i == 0 else -area
    if any(abs(a) > 1e-4 for a in areas.values()):
        raise ValueError(("Copper area readback", areas))
    return {
        k: len(data.get(k, {}))
        for k in (
            "COMPONENT",
            "PAD_NET",
            "PAD",
            "LINE",
            "VIA",
            "REGION",
            "FILL",
            "STRING",
        )
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, nargs="?", default=Path("/tmp/ot-kicad/epcb.epru")
    )
    args = parser.parse_args()
    pcb_board = pcb.LoadBoard(str(OUT / "OTGateway.kicad_pcb"))
    result = export(pcb_board)
    print(verify(result, pcb_board))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(result, encoding="utf-8")
