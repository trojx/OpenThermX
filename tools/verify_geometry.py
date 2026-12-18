"""Read actual two-layer copper and package geometry; no fabrication exports."""

import json
from collections import defaultdict
from pathlib import Path

import layout
import pcbnew as pcb
from shapely import LineString, Point, Polygon, box, union_all

P = Path(__file__).resolve().parents[1]


def xy(p):
    return pcb.ToMM(p.x) - 100, pcb.ToMM(p.y) - 80


def polygons(p):
    def pts(c):
        return [xy(c.CPoint(i)) for i in range(c.PointCount())]

    return union_all(
        [
            Polygon(
                pts(p.COutline(i)), [pts(p.CHole(i, j)) for j in range(p.HoleCount(i))]
            ).buffer(0)
            for i in range(p.OutlineCount())
        ]
    )


def main():
    b = pcb.LoadBoard(str(P / "OTGateway.kicad_pcb"))
    assert b.GetCopperLayerCount() == 2
    copper = defaultdict(list)
    zones = {}
    pair = defaultdict(list)
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        poly = z.GetFilledPolysList(z.GetLayer()).CloneDropTriangulation()
        poly.Unfracture()
        g = polygons(poly)
        copper[z.GetLayer()].append((g, z.GetNetname()))
        zones[z.GetLayer(), z.GetNetname()] = g
    for f in b.GetFootprints():
        if f.GetReference() in layout.holes:
            continue
        for p in f.Pads():
            for layer in [pcb.F_Cu, pcb.B_Cu]:
                if p.FlashLayer(layer):
                    poly = pcb.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(poly, layer, 0, 500, pcb.ERROR_OUTSIDE)
                    copper[layer].append((polygons(poly), p.GetNetname()))
    for t in b.GetTracks():
        if isinstance(t, pcb.PCB_VIA):
            assert not t.GetNetname().startswith("USB_D")
            for layer in [pcb.F_Cu, pcb.B_Cu]:
                copper[layer].append(
                    (
                        Point(xy(t.GetPosition())).buffer(
                            pcb.ToMM(t.GetWidth(layer)) / 2, 64
                        ),
                        t.GetNetname(),
                    )
                )
        else:
            line = LineString([xy(t.GetStart()), xy(t.GetEnd())])
            w = pcb.ToMM(t.GetWidth())
            copper[t.GetLayer()].append((line.buffer(w / 2, 64), t.GetNetname()))
            if t.GetNetname().startswith("USB_D"):
                pair[t.GetNetname()].append((line, w, t.GetLayer()))
    ot = {"OT1", "OT2", "OT_P", "OT_B", "OT_C", "OT_N", "OT_E1", "OT_RX_A"}
    res = {"package_envelopes": layout.check_geometry(), "layers": {}, "USB": {}}
    for layer in [pcb.F_Cu, pcb.B_Cu]:
        c = copper[layer]
        bus = union_all([g for g, n in c if n in ot])
        logic = union_all([g for g, n in c if n not in ot])
        dist = bus.distance(logic)
        assert dist >= 0.9 - 1e-6, dist
        holes = {
            r: Point(v).distance(union_all([g for g, n in c]))
            for r, v in layout.holes.items()
        }
        assert min(holes.values()) >= 3.0, holes
        res["layers"][b.GetLayerName(layer)] = {
            "OT_to_digital_copper_mm": dist,
            "hole_center_to_copper_mm": holes,
        }
    ground = union_all([g for g, n in copper[pcb.B_Cu] if n == "GND"])
    for n, traces in pair.items():
        main = [s for s, w, l in traces if abs(w - 0.17) > 1e-6]
        uniform = [s for s, w, l in traces if abs(w - 0.37) < 1e-6]
        missing = union_all(main).difference(ground)
        # Connector hole antipads are necessarily discontinuous; evaluate the external pair from x=9 onward separately.
        ext = union_all(main).intersection(box(9, 20, 12.5, 25))
        unsupported = ext.difference(ground)
        assert unsupported.length < 1e-5, (n, unsupported.length)
        res["USB"][n] = {
            "main_mm": sum(s.length for s in main),
            "connector_crossover_mm": sum(
                s.length for s, w, l in traces if abs(w - 0.17) < 1e-6
            ),
            "uniform_0_37mm_length_mm": sum(s.length for s in uniform),
            "main_projection_outside_B_GND_mm": missing.length,
            "projection_x_ge_9mm_outside_B_GND_mm": unsupported.length,
            "explicit_data_vias": 0,
        }
    assert abs(res["USB"]["USB_D+"]["main_mm"] - res["USB"]["USB_D-"]["main_mm"]) < 1e-5
    assert (
        abs(
            res["USB"]["USB_D+"]["connector_crossover_mm"]
            - res["USB"]["USB_D-"]["connector_crossover_mm"]
        )
        < 1e-5
    )
    res["Q1_OT_C_filled_area_mm2"] = zones[pcb.F_Cu, "OT_C"].area
    res["mechanical"] = {
        "outline_mm": [50, 35],
        "hole_diameter_mm": 2.2,
        "hole_centers_lower_left_mm": [(x, 35 - y) for x, y in layout.holes.values()],
        "hole_keepout_diameter_mm": 6,
        "USB_plug_and_header_wire_rectangles": "Dwgs.User; engineering envelopes, no enclosure supplied",
        "header_mating": "vertical +Z; reserve >=15mm top access and route wire exits beyond board north",
        "RF_mating": "Dwgs.User RF ACCESS projection; external antenna feed exits north-west; no digital ground crossing OT band",
    }
    (P / "checks/geometry.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
