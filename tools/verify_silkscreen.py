"""Check visible reference and polarity marks on the V5 component side."""

import math
import argparse
from pathlib import Path
from zipfile import ZipFile

import pcbnew

PROJECT = Path(__file__).resolve().parents[1]
BOARD = PROJECT / "OTGateway.kicad_pcb"
REFERENCES = {
    "U8", "U1", "U2", "D1", "D2", "D3", "D4",
    "ZD1", "ZD2", "ZD3", "LED1", "LED2", "LED3",
}
PIN_MARKS = {"U8", "U1", "U2"}
POLARIZED = {"D1", "D2", "D3", "D4", "ZD1", "ZD2", "ZD3", "LED1", "LED2", "LED3"}


def mm(value):
    return pcbnew.ToMM(value)


def bounds(item):
    box = item.GetBoundingBox()
    return tuple(mm(value) for value in (box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom()))


def box_gap(a, b):
    return math.hypot(max(b[0] - a[2], 0, a[0] - b[2]), max(b[1] - a[3], 0, a[1] - b[3]))


def point_to_segment(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length2 = dx * dx + dy * dy
    t = 0 if not length2 else max(0, min(1, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length2))
    return math.hypot(point[0] - start[0] - t * dx, point[1] - start[1] - t * dy)


def verify_native(board):
    import easy_pcb
    import easy_sch

    package = PROJECT / "嘉立创EDA/OTGateway-V5.epro2"
    persisted = PROJECT / "checks/native/imported-project/pcb/PCB1.epcb2"
    with ZipFile(package) as archive:
        source = archive.read("OTGateway-V5.epru").decode()

    def records(text):
        return easy_pcb.parse(text)[easy_sch.eid("pcb")]

    def silk_marks(doc):
        strings = [
            item["text"] for item in doc["STRING"].values()
            if item["layerId"] == 3 and item["text"] in REFERENCES
        ]
        assert set(strings) == REFERENCES and len(strings) == len(REFERENCES), strings
        circles = [
            circle for item in doc["FILL"].values() if item["layerId"] == 3
            for circle in item["path"] if circle and circle[0] == "CIRCLE"
        ]
        return circles

    source_doc = records(source)
    imported_doc = records(persisted.read_text())
    source_circles = silk_marks(source_doc)
    imported_circles = silk_marks(imported_doc)
    assert len(source_circles) == len(imported_circles) == len(PIN_MARKS)

    expected = []
    for item in board.GetDrawings():
        if item.GetClass() != "PCB_SHAPE" or item.GetLayer() != pcbnew.F_SilkS:
            continue
        if item.GetShape() != pcbnew.SHAPE_T_CIRCLE:
            continue
        x = (mm(item.GetCenter().x) - 100) / 0.0254
        y = (115 - mm(item.GetCenter().y)) / 0.0254
        radius = mm(item.GetRadius()) / 0.0254
        expected.append((x, y, radius))

    def normalized(circles):
        return sorted(tuple(float(v) for v in circle[1:4]) for circle in circles)

    target = sorted(expected)
    for actual in [normalized(source_circles), normalized(imported_circles)]:
        assert len(actual) == len(target)
        for found, want in zip(actual, target):
            assert math.dist(found, want) * 0.0254 < 0.002, (found, want)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true", help="also check package and client readback")
    args = parser.parse_args()
    board = pcbnew.LoadBoard(str(BOARD))
    components = {fp.GetReference(): fp for fp in board.GetFootprints()}
    assert REFERENCES <= components.keys()

    texts = [
        item for item in board.GetDrawings()
        if isinstance(item, pcbnew.PCB_TEXT)
        and item.GetLayer() == pcbnew.F_SilkS
        and item.IsVisible()
    ]
    by_text = {}
    for item in texts:
        by_text.setdefault(item.GetText(), []).append(item)
    for ref in REFERENCES:
        assert len(by_text.get(ref, [])) == 1, (ref, len(by_text.get(ref, [])))

    pads = []
    for fp in components.values():
        for pad in fp.Pads():
            pads.append((fp.GetReference(), pad.GetNumber(), bounds(pad)))
    text_boxes = []
    for item in texts:
        if item.GetText() not in REFERENCES:
            continue
        box = bounds(item)
        assert box[0] >= 100.2 and box[1] >= 80.2
        assert box[2] <= 149.8 and box[3] <= 114.8, (item.GetText(), box)
        nearest = min((box_gap(box, pad), ref, number) for ref, number, pad in pads)
        assert nearest[0] >= 0.15, (item.GetText(), nearest)
        text_boxes.append((item.GetText(), box))
    for i, (text, box) in enumerate(text_boxes):
        for other, other_box in text_boxes[i + 1:]:
            assert box_gap(box, other_box) >= 0.15, (text, other)

    silk_shapes = [
        item for item in board.GetDrawings()
        if item.GetClass() == "PCB_SHAPE" and item.GetLayer() == pcbnew.F_SilkS
    ]
    circles = [item for item in silk_shapes if item.GetShape() == pcbnew.SHAPE_T_CIRCLE]
    assert len(circles) == len(PIN_MARKS), len(circles)
    for ref in PIN_MARKS:
        fp = components[ref]
        pin1 = next(pad for pad in fp.Pads() if pad.GetNumber() == "1")
        pin_center = (mm(pin1.GetPosition().x), mm(pin1.GetPosition().y))
        circle = min(
            circles,
            key=lambda item: math.dist(
                (mm(item.GetCenter().x), mm(item.GetCenter().y)), pin_center
            ),
        )
        center = (mm(circle.GetCenter().x), mm(circle.GetCenter().y))
        assert math.dist(center, pin_center) < 3.0, (ref, center, pin_center)
        pad_distances = {
            pad.GetNumber(): box_gap(
                (center[0], center[1], center[0], center[1]), bounds(pad)
            )
            for pad in fp.Pads()
        }
        assert min(pad_distances, key=pad_distances.get) == "1", (ref, pad_distances)
        outer_radius = mm(circle.GetRadius()) + mm(circle.GetWidth()) / 2
        for owner, number, pad_box in pads:
            center_box = (center[0], center[1], center[0], center[1])
            assert box_gap(center_box, pad_box) - outer_radius >= 0.2, (
                ref, owner, number, box_gap(center_box, pad_box), outer_radius
            )
        circles.remove(circle)

    lines = [
        item for item in silk_shapes if item.GetShape() == pcbnew.SHAPE_T_SEGMENT
    ]
    for ref in POLARIZED:
        fp = components[ref]
        anode = next(pad for pad in fp.Pads() if pad.GetNumber() == "A")
        cathode = next(pad for pad in fp.Pads() if pad.GetNumber() == "K")
        kp = (mm(cathode.GetPosition().x), mm(cathode.GetPosition().y))
        ap = (mm(anode.GetPosition().x), mm(anode.GetPosition().y))
        marker = min(
            lines,
            key=lambda item: point_to_segment(
                kp,
                (mm(item.GetStart().x), mm(item.GetStart().y)),
                (mm(item.GetEnd().x), mm(item.GetEnd().y)),
            ),
        )
        start = (mm(marker.GetStart().x), mm(marker.GetStart().y))
        end = (mm(marker.GetEnd().x), mm(marker.GetEnd().y))
        assert point_to_segment(kp, start, end) < 1.0, (ref, "missing K mark")
        assert point_to_segment(kp, start, end) < point_to_segment(ap, start, end), (
            ref, "K mark is nearer A than K"
        )

    if args.native:
        verify_native(board)
    print("V5 silkscreen PASS: 13 references, 3 pin-1 marks, 10 K-side marks")


if __name__ == "__main__":
    main()
