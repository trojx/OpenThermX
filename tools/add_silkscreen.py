"""Add only user-facing polarity labels to the completed V5 PCB."""

from pathlib import Path

import pcbnew

PROJECT = Path(__file__).resolve().parents[1]
BOARD_PATH = PROJECT / "OTGateway.kicad_pcb"
ORIGIN = (100, 80)
LABELS = [
    ("U8", 19.0, 4.5, 0), ("U1", 36.7, 14.45, 0), ("U2", 36.7, 20.45, 0),
    ("D1", 44.9, 6.5, 0), ("D2", 47.8, 6.5, 0), ("D3", 43.9, 13.5, 90),
    ("D4", 49.0, 13.5, 90), ("ZD1", 44.5, 25.7, 0), ("ZD2", 38.5, 24.2, 0),
    ("ZD3", 48.3, 20.8, 0), ("LED1", 13.0, 33.7, 0),
]
PIN_DOTS = [(18.48, 1.32), (34.0, 9.2), (43.3, 17.9)]


def vector(x, y):
    return pcbnew.VECTOR2I(
        pcbnew.FromMM(x + ORIGIN[0]), pcbnew.FromMM(y + ORIGIN[1])
    )


def add_labels(board):
    existing = {}
    for item in board.GetDrawings():
        if isinstance(item, pcbnew.PCB_TEXT) and item.GetLayer() == pcbnew.F_SilkS:
            existing.setdefault(item.GetText(), []).append(item)
    for text, x, y, angle in LABELS:
        found = existing.get(text, [])
        if found:
            if len(found) != 1:
                raise ValueError(f"Expected one {text} silkscreen label, found {len(found)}")
            position = found[0].GetPosition()
            actual = (pcbnew.ToMM(position.x) - ORIGIN[0], pcbnew.ToMM(position.y) - ORIGIN[1])
            if (
                abs(actual[0] - x) > 0.01
                or abs(actual[1] - y) > 0.01
                or abs(found[0].GetTextAngleDegrees() - angle) > 0.01
            ):
                raise ValueError(f"Unexpected position or rotation for {text}: {actual}")
            continue
        item = pcbnew.PCB_TEXT(board)
        item.SetText(text)
        item.SetPosition(vector(x, y))
        item.SetLayer(pcbnew.F_SilkS)
        item.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
        item.SetTextThickness(pcbnew.FromMM(0.15))
        item.SetTextAngleDegrees(float(angle))
        board.Add(item)
        existing[text] = [item]


def add_pin_dots(board):
    circles = [
        item for item in board.GetDrawings()
        if item.GetClass() == "PCB_SHAPE"
        and item.GetLayer() == pcbnew.F_SilkS
        and item.GetShape() == pcbnew.SHAPE_T_CIRCLE
    ]
    for x, y in PIN_DOTS:
        center = vector(x, y)
        if any(
            ((pcbnew.ToMM(item.GetCenter().x) - (x + ORIGIN[0])) ** 2
             + (pcbnew.ToMM(item.GetCenter().y) - (y + ORIGIN[1])) ** 2) ** 0.5 < 0.04
            for item in circles
        ):
            continue
        item = pcbnew.PCB_SHAPE(board)
        item.SetShape(pcbnew.SHAPE_T_CIRCLE)
        item.SetCenter(center)
        item.SetEnd(vector(x + 0.15, y))
        item.SetLayer(pcbnew.F_SilkS)
        item.SetWidth(pcbnew.FromMM(0.12))
        item.SetFilled(True)
        board.Add(item)
        circles.append(item)


def main():
    board = pcbnew.LoadBoard(str(BOARD_PATH))
    add_labels(board)
    add_pin_dots(board)
    pcbnew.SaveBoard(str(BOARD_PATH), board, True)
    print("V5 polarity silkscreen added without changing placement or routing")


if __name__ == "__main__":
    main()
