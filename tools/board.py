"""Render the V5 layout and refill the production copper using KiCad 9."""

import json
import math
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew
from layout import HERE, PROJECT, envelope, foot, holes, loc, nets, parts, trans
from routing import autoroute, tracks, vias

pcb = PROJECT / "OTGateway.kicad_pcb"
lib = PROJECT / "V5.pretty"
lib.mkdir(exist_ok=True)
ids = json.loads((HERE / "symbols.json").read_text())


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "otgateway-v5/kicad/" + key))


with tempfile.TemporaryDirectory() as td:
    nl = Path(td) / "net.xml"
    subprocess.run(
        [
            "kicad-cli",
            "sch",
            "export",
            "netlist",
            "--format",
            "kicadxml",
            "-o",
            str(nl),
            str(pcb.with_suffix(".kicad_sch")),
        ],
        check=True,
    )
    for net in ET.parse(nl).findall("nets/net"):
        for node in net.findall("node"):
            r, p = node.get("ref"), node.get("pin")
            name = net.get("name")
            if p not in nets[r]:
                assert name.startswith("unconnected-")
                nets[r][p] = name
            assert name == nets[r][p]
names = sorted({n for d in nets.values() for n in d.values()})


def netno(n):
    return names.index(n) + 1


def pos(x, y):
    return f"{x + 100:.6f} {y + 80:.6f}"


def point(x, y):
    return f"(xy {pos(x, y)})"


def shape(x, y, X, Y, l, w=0.1, kind="rect"):
    return f'(fp_{kind} (start {x} {y})(end {X} {Y})(stroke(width {w})(type default))(fill none)(layer "{l}"))'.replace(
        "(fill none)", "" if kind == "line" else "(fill none)"
    )


def field(k, v, side, a=0, size=0.55, hide=True):
    mirror = "(justify mirror)" if side == "B" else ""
    return f'(property "{k}" "{v}" (at 0 0 {a})(layer "{side}.Fab") {"(hide yes)" if hide else ""}(effects(font(size {size} {size})(thickness 0.09)){mirror}))'


def footprint(r, standalone=False):
    hole = r in holes
    x, y, a, b = (0, 0, 0, 0) if standalone else ((*holes[r], 0, 0) if hole else loc[r])
    side = "B" if b else "F"
    tag = '(version 20241229)(generator "pcbnew")' if standalone else ""
    name = "M2" if hole else r
    header = (
        f'(footprint "{"" if standalone else "V5:"}{name}" {tag}(layer "{side}.Cu")'
    )
    out = [header]
    if not standalone:
        out.append(f'(uuid "{uid(r)}")(at {pos(x, y)} {a})')
        if not hole:
            out.append(
                f'(path "/{ids["symbols"][r]}")(sheetname "Root")(sheetfile "OTGateway.kicad_sch")'
            )
    if hole:
        out.extend(
            [
                field("Reference", "REF**" if standalone else r, "F", hide=True),
                field("Value", "M2 NPTH", "F"),
                "(attr exclude_from_pos_files exclude_from_bom board_only)",
                '(pad "" np_thru_hole circle (at 0 0)(size 2.2 2.2)(drill 2.2)(layers "*.Cu" "*.Mask"))',
            ]
        )
    else:
        data = parts[r]
        out.extend(
            [
                field(
                    "Reference",
                    "REF**" if standalone else r,
                    side,
                    0,
                    0.52 if len(r) < 4 else 0.43,
                    False,
                ),
                field("Value", data["型号"], side),
                field("LCSC", data["C料号"], side),
                field("Source", data["来源位置"], side),
            ]
        )
        tht = data["装配方式"] == "THT"
        out.append("(attr through_hole)" if tht else "(attr smd)")
        for k, l, e in [(foot[r]["body"], "Fab", 0), (envelope(r), "CrtYd", 0.1)]:
            xx, yy, u, v = k
            if b:
                yy, v = -v, -yy
            out.append(
                shape(xx - e, yy - e, u + e, v + e, side + "." + l, 0.05 if e else 0.1)
            )
        for i, p in enumerate(foot[r]["pads"]):
            pin = p["pin"]
            dx, dy = p["x"], p["y"] * (-1 if b else 1)
            if tht:
                u, v = p["drill"]
                drill = f"(drill {u})" if u == v else f"(drill oval {u} {v})"
                layers = '"*.Cu" "*.Mask"'
            else:
                drill = ""
                layers = f'"{side}.Cu" "{side}.Paste" "{side}.Mask"'
            net = nets[r][pin]
            detail = (
                ""
                if standalone
                else f'(net {netno(net)} "{net}")(uuid "{uid(r + str(i) + "pad")}")'
            )
            rr = "(roundrect_rratio 0.25)" if p["shape"] == "roundrect" else ""
            out.append(
                f'(pad "{pin}" {"thru_hole" if tht else "smd"} {p["shape"]}(at {dx} {dy} {a})(size {p["w"]} {p["h"]}){drill}(layers {layers}){rr}{detail})'
            )
    return "\n".join(out) + ")\n"


header = """(kicad_pcb (version 20241229)(generator "pcbnew")
(general(thickness 1.6))(paper "A4")
(title_block(title "OpenTherm Gateway prototype design")(rev "V5")(date "2026-12-17"))
(layers (0 "F.Cu" signal)(2 "B.Cu" signal)
(13 "F.Paste" user)(15 "B.Paste" user)(5 "F.SilkS" user "F.Silkscreen")(7 "B.SilkS" user "B.Silkscreen")
(1 "F.Mask" user)(3 "B.Mask" user)(17 "Dwgs.User" user "User.Drawings")(25 "Edge.Cuts" user)
(31 "F.CrtYd" user "F.Courtyard")(29 "B.CrtYd" user "B.Courtyard")(35 "F.Fab" user)(33 "B.Fab" user))
(setup(stackup
(layer "F.SilkS" (type "Top Silk Screen"))(layer "F.Paste" (type "Top Solder Paste"))
(layer "F.Mask" (type "Top Solder Mask")(thickness 0.015)(epsilon_r 3.8))
(layer "F.Cu" (type "copper")(thickness 0.035))
(layer "dielectric 1" (type "core")(thickness 1.53)(material "FR4")(epsilon_r 4.5))
(layer "B.Cu" (type "copper")(thickness 0.035))
(layer "B.Mask" (type "Bottom Solder Mask")(thickness 0.015)(epsilon_r 3.8))
(layer "B.Paste" (type "Bottom Solder Paste"))(layer "B.SilkS" (type "Bottom Silk Screen")))
(pad_to_mask_clearance 0)(tenting front back)(aux_axis_origin 100 115)(grid_origin 100 115))
(net 0 "")"""

out = [header]


def zone(n, layer, pts, gap=0.2):
    out.append(
        f'(zone(net {netno(n)})(net_name "{n}")(layer "{layer}")(hatch edge 0.5)(connect_pads yes(clearance {gap}))(min_thickness 0.15)(fill yes(thermal_gap 0.3)(thermal_bridge_width 0.3))(polygon(pts {" ".join(point(x, y) for x, y in pts)})))'
    )


def silk(value, x, y, h=0.85, angle=0, side="F"):
    mirror = "(justify mirror)" if side == "B" else ""
    out.append(
        f'(gr_text "{value}"(at {pos(x, y)} {angle})(layer "{side}.SilkS")(effects(font(size {h} {h})(thickness 0.15)){mirror}))'
    )


def stroke(x, y, u, v, side="F", w=0.16):
    out.append(
        f'(gr_line(start {pos(x, y)})(end {pos(u, v)})(stroke(width {w})(type default))(layer "{side}.SilkS"))'
    )


def render():
    for n in names:
        out.append(f'(net {netno(n)} "{n}")')
    for r in [*holes, *loc]:
        (lib / (("M2" if r in holes else r) + ".kicad_mod")).write_text(
            footprint(r, True)
        )
        out.append(footprint(r))
    for r, (x, y) in holes.items():
        points = " ".join(
            point(
                x + 3.03 * math.cos(i * math.pi / 40),
                y + 3.03 * math.sin(i * math.pi / 40),
            )
            for i in range(80)
        )
        # Annular keepout, excluding only the NPTH itself.
        core = " ".join(
            point(
                x + 1.12 * math.cos(-i * math.pi / 40),
                y + 1.12 * math.sin(-i * math.pi / 40),
            )
            for i in range(80)
        )
        out.append(
            f'(zone(net 0)(net_name "")(layers "*.Cu")(name "{r} M2")(hatch edge 0.4)(connect_pads(clearance 0))(min_thickness 0.1)(keepout(tracks not_allowed)(vias not_allowed)(pads not_allowed)(copperpour not_allowed)(footprints not_allowed))(fill(thermal_gap .3)(thermal_bridge_width .3))(polygon(pts {points}))(polygon(pts {core})))'
        )
        out.append(
            f'(gr_circle(center {pos(x, y)})(end {pos(x + 3, y)})(stroke(width .1)(type default))(fill none)(layer "Dwgs.User"))'
        )
    out.append(
        '(gr_rect(start 100 80)(end 150 115)(stroke(width 0.05)(type default))(fill none)(layer "Edge.Cuts"))'
    )
    for n, z, w, x, y, u, v in tracks:
        out.append(
            f'(segment(start {pos(x, y)})(end {pos(u, v)})(width {w})(layer "{"B" if z else "F"}.Cu")(net {netno(n)}))'
        )
    for n, x, y, d, h in vias:
        out.append(
            f'(via(at {pos(x, y)})(size {d})(drill {h})(layers "F.Cu" "B.Cu")(net {netno(n)}))'
        )

    digital=[(.3,.3),(24.9,.3),(24.9,7.2),(34.75,7.2),(34.75,34.7),(.3,34.7)]
    bus=[(25.8,.3),(42.7,.3),(49.7,7.5),(49.7,34.7),(36.1,34.7),(36.1,6.1),(25.8,6.1)]
    for layer in ['F.Cu','B.Cu']:
        zone('GND',layer,digital,.24)
        zone('OT_N',layer,bus,.24)
    # Collector pad and regulator rail; electrically distinct from OT_N.
    zone('OT_C','F.Cu',[(33.6,.4),(41.4,.4),(41.4,7.1),(33.6,7.1)],.24)
    silk('V5 36 PARTS',22,28.2,.8)
    silk('OT 1/2',28,5.6,.8)
    silk('USB 5V',7.0,18.0,.8)
    silk('RESET',3.5,6.6,.8);silk('BOOT',3.0,17.6,.8)
    for x,tag in [(13,'PWR'),(20,'LED2'),(27,'LED3')]:silk(tag,x,29.6,.8)
    for ref in ['D1','D2','D3','D4','ZD1','ZD2','ZD3','LED1','LED2','LED3']:
        pad=next(p for p in foot[ref]['pads'] if p['pin']=='K');x=pad['x']-pad['w']/2-.34
        stroke(*trans(ref,x,-.48),*trans(ref,x,.48),'F',.2)
    for text,x,y,X,Y in [('USB PLUG',-8,20.1,4.8,27.8),('OT WIRE',25.75,-12,33.25,1),('RF ACCESS',9,2.5,17,8.5)]:
        out.append(f'(gr_rect(start {pos(x,y)})(end {pos(X,Y)})(stroke(width .1)(type dash))(fill none)(layer "Dwgs.User"))')
        out.append(f'(gr_text "{text}"(at {pos((x+X)/2,(y+Y)/2)})(layer "Dwgs.User")(effects(font(size .7 .7)(thickness .1))))')
    pcb.write_text("\n".join(out) + ")\n")
    b = pcbnew.LoadBoard(str(pcb))
    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(str(pcb), b, True)


if __name__ == "__main__":
    autoroute()
    render()
