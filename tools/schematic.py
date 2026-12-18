#!/usr/bin/env python3
"""Generate the editable KiCad 9 design sheet and its project-local symbol library."""

import itertools
import csv
import re
import json
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parents[1]
PARTS = json.loads((OUT / "tools/parts.json").read_text())
BOM = {r["目标位号"]: r for r in csv.DictReader((OUT / "bom-plan.csv").open())}


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"OTGateway/v5/sch/{key}"))


NC_MAP = {"U10": set(map(str,range(1,42))) - {t.split("=")[0] for t in PARTS["U10"]["目标端点"].split()}}

IDS = {"root": uid("sheet"), "symbols": {r: uid(r) for r in PARTS}}


def write_ids():
    (OUT / "tools/symbols.json").write_text(json.dumps(IDS, indent=2) + "\n")


# Drawing coordinates use a 50 mil grid, positive Y down. Library primitives
# are specified in the same system and flipped only when serialising.
def mm(n):
    return f"{1.27 * n:.5f}".rstrip("0").rstrip(".")


def xy(x, y):
    return f"{mm(x)} {mm(y)}"


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def font(size=1.1, align="", hidden=False, bold=False):
    align = f"(justify {align})" if align else ""
    return (
        f"(effects (font (size {size} {size}) {'(bold yes)' if bold else ''}) "
        f"{align} {'(hide yes)' if hidden else ''})"
    )


def prop(name, value, x=0, y=0, size=1.15, align="", hidden=False, bold=False):
    return f"(property {quote(name)} {quote(value)} (at {xy(x, y)} 0) {font(size, align, hidden, bold)})"


def line(*points, thick=0.254, solid=False):
    pts = " ".join(f"(xy {xy(x, -y)})" for x, y in points)
    return (
        f"(polyline (pts {pts}) (stroke (width {thick}) (type default)) "
        f"(fill (type {'outline' if solid else 'none'})))"
    )


def box(x1, y1, x2, y2):
    return (
        f"(rectangle (start {xy(x1, -y1)}) (end {xy(x2, -y2)}) "
        "(stroke (width 0.254) (type default)) (fill (type background)))"
    )


def circle(x, y, radius):
    return (
        f"(circle (center {xy(x, -y)}) (radius {mm(radius)}) "
        "(stroke (width 0.254) (type default)) (fill (type none)))"
    )


def arc(x1, y1, xm, ym, x2, y2):
    return (
        f"(arc (start {xy(x1, -y1)}) (mid {xy(xm, -ym)}) (end {xy(x2, -y2)}) "
        "(stroke (width 0.254) (type default)) (fill (type none)))"
    )


class Symbol:
    def __init__(self, name, prefix, graphics, show_names=False, show_numbers=False):
        self.name = name
        self.prefix = prefix
        self.graphics = graphics
        self.names = show_names
        self.numbers = show_numbers
        self.pins = {}
        self.flag = prefix == "#FLG"

    def pin(self, number, x, y, angle, length, name="~", kind="passive"):
        self.pins[str(number)] = (x, y, angle, length, name, kind)

    def sexpr(self, cached=False):
        pins = []
        for number, (x, y, angle, length, name, kind) in self.pins.items():
            pins.append(
                f"(pin {kind} line (at {xy(x, -y)} {angle}) (length {mm(length)}) "
                f"(name {quote(name)} {font(1.08)}) (number {quote(number)} {font(0.95)}))"
            )
        in_design = "no" if self.flag else "yes"
        return "\n".join(
            [
                f'(symbol "{"V5:" if cached else ""}{self.name}"',
                "(power)" if self.flag else "",
                "" if self.numbers else "(pin_numbers (hide yes))",
                "(pin_names (offset 0.8)" + ("" if self.names else " (hide yes)") + ")",
                f"(exclude_from_sim no) (in_bom {in_design}) (on_board {in_design})",
                prop("Reference", self.prefix, 0, -4),
                prop("Value", self.name, 0, 4),
                prop("Footprint", "", hidden=True),
                prop("Datasheet", "", hidden=True),
                f'(symbol "{self.name}_0_1"',
                *self.graphics,
                ")",
                f'(symbol "{self.name}_1_1"',
                *pins,
                "))",
            ]
        )


# Pin order is explicit, including anode/cathode and vertical orientation.
def pair(name, ref, art, first, second, vertical=False, length=2):
    s = Symbol(name, ref, art)
    if vertical:
        s.pin(first, 0, -4, 270, length)
        s.pin(second, 0, 4, 90, length)
    else:
        s.pin(first, -4, 0, 0, length)
        s.pin(second, 4, 0, 180, length)
    return s


def diode(name, kind="D", up=False, schottky=False):
    # Local forward current goes from left to right, or bottom to top.
    def path(*pts, **kw):
        return line(*[(y, -x) if up else (x, y) for x, y in pts], **kw)

    art = [
        path((-1.35, -1.4), (-1.35, 1.4), (1.35, 0), (-1.35, -1.4)),
        path((-1.35, 0), (1.35, 0)),
    ]
    if kind == "ZD":
        art.append(path((0.6, -2.0), (1.35, -1.4), (1.35, 1.4), (2.1, 2.0)))
    elif schottky:
        art.append(
            path(
                (0.5, -0.9),
                (0.5, -1.4),
                (1.35, -1.4),
                (1.35, 1.4),
                (2.2, 1.4),
                (2.2, 0.9),
            )
        )
    else:
        art.append(path((1.35, -1.4), (1.35, 1.4)))
    if kind == "LED":
        for x in [-0.55, 1]:
            art.extend(
                [
                    path((x, -1.5), (x + 1.5, -3)),
                    path((x + 0.7, -2.8), (x + 1.5, -3), (x + 1.3, -2.2), solid=True),
                ]
            )
    return pair(name, kind, art, *(("K", "A") if up else ("A", "K")), up, 2.65)


R_H = pair("R_H", "R", [box(-2, -0.8, 2, 0.8)], 1, 2)
R_REV = pair("R_H_21", "R", [box(-2, -0.8, 2, 0.8)], 2, 1)
R_V = pair("R_V", "R", [box(-0.8, -2, 0.8, 2)], 1, 2, True)
R_UP = pair("R_V_21", "R", [box(-0.8, -2, 0.8, 2)], 2, 1, True)
C_V = pair(
    "C_V",
    "C",
    [line((-1.35, y), (1.35, y), thick=0.45) for y in (-0.4, 0.4)],
    1,
    2,
    True,
    3.6,
)
C_UP = pair("C_V_21", "C", C_V.graphics, 2, 1, True, 3.6)
C_H = pair(
    "C_H",
    "C",
    [line((x, -1.35), (x, 1.35), thick=0.45) for x in (-0.4, 0.4)],
    1,
    2,
    False,
    3.6,
)
C_REV = pair("C_H_21", "C", C_H.graphics, 2, 1, False, 3.6)
IND = pair(
    "Inductor",
    "L",
    [arc(x, 0, x + 0.6, -0.6, x + 1.2, 0) for x in (-2.4, -1.2, 0, 1.2)],
    1,
    2,
    False,
    1.6,
)
DIODE = diode("Diode", up=True)
ZENER = diode("Zener", "ZD", up=True)
SS34 = diode("SS34", schottky=True)
FREE = diode("SS34_Up", up=True, schottky=True)
LED = diode("Yellow", "LED")
SW = pair(
    "Push",
    "SW",
    [
        circle(-1.5, 0, 0.25),
        circle(1.5, 0, 0.25),
        line((-1.5, -0.5), (1.5, -0.5)),
        line((0, -0.5), (0, -1.45)),
    ],
    1,
    2,
    False,
    2.25,
)

FLAG = Symbol(
    "PWR_FLAG",
    "#FLG",
    [line((0, 0), (0, -1), (-1.5, -1.8), (0, -2.6), (1.5, -1.8), (0, -1))],
)
FLAG.pin(1, 0, 0, 0, 0, "pwr", "power_out")


class Sheet:
    def __init__(self):
        self.instances = {}
        self.library = {}
        self.items = []
        self.ends = {}
        self.placed_labels = {}

    def add(self, item):
        self.items.append(item)

    def wire(self, *pts):
        for a, b in itertools.pairwise(pts):
            assert a != b and (a[0] == b[0] or a[1] == b[1]), (a, b)
            self.add(
                f"(wire (pts (xy {xy(*a)}) (xy {xy(*b)})) "
                f'(stroke (width 0) (type default)) (uuid "{uid(f"wire-{a}-{b}")}"))'
            )
            for p in (a, b):
                self.ends[p] = self.ends.get(p, 0) + 1

    def label(self, name, x, y, side="L"):
        angle = {"L": 180, "R": 0, "U": 90, "D": 270}[side]
        align = "left" if side in ("R", "U") else "right"
        assert (x, y) not in self.placed_labels
        self.placed_labels[x, y] = name
        self.add(
            f'(global_label "{name}" (shape bidirectional) (at {xy(x, y)} {angle}) '
            f'{font(1.09, align)} (uuid "{uid(f"label-{x}-{y}")}") '
            + prop("Intersheetrefs", "${INTERSHEET_REFS}", x, y, hidden=True)
            + ")"
        )

    def text(self, txt, x, y, size=1.15, bold=False):
        self.add(
            f"(text {quote(txt)} (exclude_from_sim no) (at {xy(x, y)} 0) "
            f'{font(size, "left", False, bold)} (uuid "{uid(f"text-{x}-{y}")}"))'
        )

    def frame(self, n, title, x, y, x2, y2):
        self.add(
            f"(rectangle (start {xy(x, y)}) (end {xy(x2, y2)}) "
            f"(stroke (width 0.254) (type default)) (fill (type none)) "
            f'(uuid "{uid(f"frame-{n}")}"))'
        )
        self.text(f"0{n}   /   {title}", x + 3, y + 4, 1.67, True)

    def place(self, ref, sym, x, y, desc="", dx=0, dy=-4, align=""):
        if sym.flag:
            row = {"型号": "PWR_FLAG", "C料号": "", "来源位置": "", "目标端点": ""}
        else:
            row = PARTS[ref]
        assert ref not in self.instances
        self.library[sym.name] = sym
        self.instances[ref] = sym
        active = "no" if sym.flag else "yes"
        fp = "" if sym.flag else "V5:" + ref
        items = [
            f'(symbol (lib_id "V5:{sym.name}") (at {xy(x, y)} 0) (unit 1)',
            f"(exclude_from_sim no) (in_bom {active}) (on_board {active}) (dnp no)",
            f'(uuid "{uid(ref)}")',
            prop("Reference", ref, x + dx, y + dy, 1.14, align, sym.flag, True),
            prop(
                "Value",
                row["型号"],
                x + dx,
                y + dy + 1.7,
                1.1,
                align,
                bool(desc) or sym.flag,
            ),
            prop("Footprint", fp, x, y, hidden=True),
            prop("Datasheet", "", x, y, hidden=True),
        ]
        if not sym.flag:
            items += [
                prop("LCSC", row["C料号"], x, y, hidden=True),
                prop("Source", row["来源位置"], x, y, hidden=True),
            ]
            if desc:
                items.append(prop("Rating", desc, x + dx, y + dy + 1.7, 1.08, align))
        used = dict(t.split("=") for t in row["目标端点"].split())
        for pin, (px, py, *_) in sym.pins.items():
            items.append(f'(pin "{pin}" (uuid "{uid(f"{ref}.{pin}")}"))')
            if pin not in used and not sym.flag:
                assert pin in NC_MAP.get(ref,set())
                self.add(
                    f'(no_connect (at {xy(x + px, y + py)}) (uuid "{uid(f"nc-{ref}.{pin}")}"))'
                )
        assert used.keys() <= sym.pins.keys()
        items.append(
            f'(instances (project "OTGateway" (path "/{IDS["root"]}" '
            f'(reference "{ref}") (unit 1)))))'
        )
        self.add("\n".join(items))

    def vert(self, ref, sym, x, y, desc, side=1):
        self.place(
            ref, sym, x, y, desc, side * 2, -0.8, "left" if side > 0 else "right"
        )

    def save(self):
        lib = list(self.library.values())
        (OUT / "V5.kicad_sym").write_text(
            "\n".join(
                [
                    '(kicad_symbol_lib (version 20241209) (generator "OTGateway")',
                    *(s.sexpr() for s in lib),
                    ")",
                    "",
                ]
            )
        )
        (OUT / "sym-lib-table").write_text(
            "(sym_lib_table\n  (version 7)\n"
            '  (lib (name "V5")(type "KiCad")(uri "${KIPRJMOD}/V5.kicad_sym")(options "")'
            '(descr "OpenTherm Gateway V5"))\n)\n'
        )
        junctions = [
            f'(junction (at {xy(*p)}) (diameter 0) (color 0 0 0 0) (uuid "{uid(f"j-{p}")}"))'
            for p, n in self.ends.items()
            if n > 2
        ]
        (OUT / "OTGateway.kicad_sch").write_text(
            "\n".join(
                [
                    '(kicad_sch (version 20250114) (generator "OTGateway")',
                    f'(uuid "{IDS["root"]}") (paper "A2")',
                    (
                        '(title_block (title "OpenTherm Gateway   /   USB 5 V") (date "2026-12-17") '
                        '(rev "V5") (company "ESP32-S3-WROOM-1U-N4") (comment 1 "50 × 35 mm    /    34 top SMT + 2 THT"))'
                    ),
                    "(lib_symbols",
                    *(s.sexpr(True) for s in lib),
                    ")",
                    *self.items,
                    *junctions,
                    '(sheet_instances (path "/" (page "1")))',
                    ")",
                    "",
                ]
            )
        )


def connector(prefix, power_out=False):
    s = Symbol(
        prefix,
        "CN",
        [
            box(-3, -3, 2, 3),
            circle(0, -2, 0.48),
            circle(0, 2, 0.48),
            line((0.48, -2), (2, -2)),
            line((0.48, 2), (2, 2)),
        ],
        show_numbers=True,
    )
    for i, y in enumerate((-2, 2), 1):
        s.pin(i, 5, y, 180, 3, "~", "power_out" if power_out else "passive")
    return s


def regulator(name, left, right):
    s = Symbol(name, "U", [box(-9, -8, 9, 8)], True, True)
    for side, pins in [(-1, left), (1, right)]:
        for y, (number, title, kind) in zip((-6, -2, 2, 6), pins, strict=True):
            s.pin(number, side * 12, y, 0 if side < 0 else 180, 3, title, kind)
    return s


def make_symbol(ref):
    row = PARTS[ref]
    used = dict(t.split("=") for t in row["目标端点"].split())
    if ref.startswith("R"):
        return R_H
    if ref.startswith("C") and not ref.startswith("CN"):
        return C_H
    if ref.startswith("L") and not ref.startswith("LED"):
        return IND
    if ref.startswith(("D", "ZD", "LED")):
        return diode(
            "Part_" + ref,
            "LED" if ref.startswith("LED") else "ZD" if ref.startswith("ZD") else "D",
            schottky=ref == "D5",
        )
    if ref.startswith("SW"):
        return SW
    pp = list(used)
    if ref == "U10":
        pp = [str(i) for i in range(1, 42)]
    h = (len(pp) + 1) // 2
    sym = Symbol(
        "Part_" + ref, ref.rstrip("0123456789"), [box(-9, -h, 9, h)], True, True
    )
    for i, pin in enumerate(pp):
        side = -1 if i < h else 1
        y = -h + 1 + 2 * (i if i < h else i - h)
        kind = "passive"
        if ref == "U10":
            kind = (
                "power_in"
                if pin in ["1", "2", "40", "41"]
                else "input"
                if pin in ["3", "27", "28"]
                else "output"
                if pin in ["18", "19", "29"]
                else "bidirectional"
            )
        if ref == "U8":
            kind = {
                "1": "power_in",
                "2": "power_in",
                "3": "input",
                "4": "power_in",
                "5": "input",
                "6": "input",
                "7": "power_out",
                "8": "open_collector",
                "9": "power_in",
            }[pin]
        role = {
            'U1': {'1':'passive','2':'passive','3':'open_emitter','4':'passive'},
            'U2': {'1':'passive','2':'passive','3':'open_emitter','4':'passive'},
            'Q1': {'1':'input','2':'passive','3':'passive','4':'passive'},
        }
        names = {
            'U8':{'1':'PGND','2':'VIN','3':'EN','4':'AGND','5':'FB_GND','6':'VOS','7':'SW','8':'PG','9':'EP'},
            'Q1':{'1':'B','2':'C','3':'E','4':'C_TAB'},
            'U1':{'1':'LED_A','2':'LED_K','3':'E','4':'C'},
            'U2':{'1':'LED_A','2':'LED_K','3':'E','4':'C'},
            'U10':dict(zip(map(str,range(1,42)),[
                'GND','3V3','EN','GPIO4','GPIO5','GPIO6','GPIO7','GPIO15','GPIO16',
                'GPIO17','GPIO18','GPIO8','GPIO19_USB_D-','GPIO20_USB_D+','GPIO3',
                'GPIO46','GPIO9','GPIO10','GPIO11','GPIO12','GPIO13','GPIO14','GPIO21',
                'GPIO47','GPIO48','GPIO45','GPIO0_BOOT','GPIO35_OT_RX','GPIO36_OT_TX',
                'GPIO37','GPIO38','GPIO39','GPIO40','GPIO41','GPIO42','RXD0','TXD0',
                'GPIO2','GPIO1','GND','EP_GND']))
        }
        sym.pin(pin,side*12,y,0 if side<0 else 180,3,names.get(ref,{}).get(pin,used.get(pin,'NC')),role.get(ref,{}).get(pin,kind))

    return sym


def rating(ref):
    text = BOM[ref]["型号或标称值"]
    if ref.startswith("R"):
        return re.search(r"\d+(?:\.\d+)?[kM]?Ω", text).group()
    if ref.startswith("C") and not ref.startswith("CN"):
        cap = re.search(r"\d+(?:\.\d+)?[uµn]F", text).group()
        voltage = re.search(r"\d+V", text)
        return cap + (" / " + voltage.group() if voltage else "")
    if ref.startswith("ZD"):
        return text + " / " + PARTS[ref]["型号"]
    return PARTS[ref]["型号"]


def design():
    sheet=Sheet()
    groups=[
      ('OT bridge / voltage transmitter',['CN1','D1','D2','D3','D4','Q1','U1','ZD2','ZD3','R1','R4'],12,20,155),
      ('OT original current receiver / bias',['ZD1','R2','R3','U2','R5'],165,20,155),
      ('Single USB-C 5V / TPS62162 to 3V3',['U11','U8','L2','C8','C9','R12','R13'],318,20,155),
      ('ESP32-S3-WROOM-1U-N4',['U10'],12,193,100),
      ('RC reset / boot / local decoupling',['R11','C5','SW1','SW2','C6','C7'],165,193,100),
      ('Three yellow indicators',['LED1','LED2','LED3','R14','R15','R16'],318,193,100)]
    for gi,(title,refs,x,y,h) in enumerate(groups,1):
        sheet.frame(gi,title,x,y,x+147,y+h)
        for i,ref in enumerate(refs):
            sym=make_symbol(ref);cx=x+24+(i%3)*46;cy=y+19+(i//3)*24
            if ref=='U10':cx=x+74;cy=y+52
            sheet.place(ref,sym,cx,cy,rating(ref),dy=-(max(abs(v[1]) for v in sym.pins.values())+(7 if ref.startswith("LED") else 5)))
            used=dict(t.split('=') for t in PARTS[ref]['目标端点'].split())
            for pin,(dx,dy,*_) in sym.pins.items():
                if pin not in used:continue
                if dx==0:
                    ex=cx;ey=cy+dy+(3 if dy>0 else -3)
                    sheet.wire((cx+dx,cy+dy),(ex,ey));sheet.label(used[pin],ex,ey,'D' if dy>0 else 'U')
                else:
                    side=-1 if dx<0 else 1;ex=cx+dx+3*side;ey=cy+dy
                    sheet.wire((cx+dx,cy+dy),(ex,ey));sheet.label(used[pin],ex,ey,'L' if side<0 else 'R')
    sheet.text('U8 PG(8) intentionally connected to GND: TI SLVSAM2E, section 8.3.3.',321,115,1.1)
    sheet.text('KiCad ERC: one local PG(8) / GND PWR_FLAG exclusion; PG retains its open-collector pin type.',321,120,1.1)
    sheet.text('V5 / single USB 5V supply / 36 parts = 34 top SMT + 2 top THT or mixed / 2 copper layers / prototype design only.',15,302,1.25,True)
    sheet.text('Specified 5V >=1A source. Generic USB2 full-load operation is not supported. GPIO35 HIGH = high OT current; GPIO36 HIGH = low OT voltage.',15,307,1.1)
    sheet.text('BOOT: hold BOOT, press/release RESET, keep BOOT low >=3ms after EN release. Verify startup/load steps/OT waveforms at 0/25/65C.',15,312,1.1)
    for i,net in enumerate(['GND','5V_SYS','3V3_SYS']):
        x=15+i*50;y=319
        sheet.place(f'#FLG0{i}',FLAG,x,y);sheet.wire((x,y),(x+3,y));sheet.label(net,x+3,y,'R')
    assert {r for r in sheet.instances if not r.startswith('#')}==set(PARTS)
    return sheet


if __name__ == "__main__":
    design().save()
    write_ids()
