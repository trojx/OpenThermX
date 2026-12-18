"""OTGateway V5 layout, dimensions in mm, top left origin. B mirrors local y before rotation."""

import json
from itertools import combinations
from pathlib import Path

from shapely.geometry import Point, box

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
foot = json.loads((HERE / "footprints.json").read_text())
parts = json.loads((HERE / "parts.json").read_text())
nets = {k: dict(s.split("=") for s in v["目标端点"].split()) for k, v in parts.items()}
holes = {"H1": (4, 31), "H2": (46, 31), "H3": (46, 4), "H4": (4, 4)}
loc = json.loads((PROJECT / 'design/placement.json').read_text())
assert set(loc) == set(parts) and all(v[3] == 0 for v in loc.values())


def trans(r, x, y):
    cx, cy, a, b = loc[r]
    if b:
        y = -y
    for _ in range(a % 360 // 90):
        x, y = y, -x
    return round(x + cx, 5), round(y + cy, 5)


def corners(r, b):
    x1, y1 = trans(r, *b[:2])
    x2, y2 = trans(r, *b[2:])
    return box(x1, y1, x2, y2)


def lands():
    for r, f in foot.items():
        for p in f["pads"]:
            pin = p["pin"]
            w, h = p["w"], p["h"]
            if loc[r][2] % 180:
                w, h = h, w
            yield (
                r,
                pin,
                nets[r].get(pin, ""),
                *trans(r, p["x"], p["y"]),
                w,
                h,
                (-1 if p["drill"][0] else loc[r][3]),
            )


def envelope(r):
    f = foot[r]
    x, y, u, v = f["body"]
    for p in f["pads"]:
        x = min(x, p["x"] - p["w"] / 2)
        u = max(u, p["x"] + p["w"] / 2)
        y = min(y, p["y"] - p["h"] / 2)
        v = max(v, p["y"] + p["h"] / 2)
    return x, y, u, v


def envelopes(side):
    objects = {}
    for r, (_, _, _, s) in loc.items():
        if s == side:
            objects[r] = corners(r, envelope(r))
        elif parts[r]["装配方式"] == "THT":
            objects[r] = box(
                *__import__("shapely")
                .union_all(
                    [
                        box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
                        for rr, p, n, x, y, w, h, z in lands()
                        if rr == r
                    ]
                )
                .bounds
            ).buffer(0.1)
    if side:
        for i, (x, y, d, _) in enumerate(foot["U10"]["vias"]):
            objects[f"EP{i}"] = Point(trans("U10", x, y)).buffer(d / 2)
    return objects


def check_geometry():
    results = {}
    for side in (0, 1):
        objects = envelopes(side)
        for ref, obj in objects.items():
            if not box(0.25, 0.25, 49.75, 34.75).contains(obj):
                raise ValueError(("edge", ref, obj.bounds))
        closest = min(
            (obj.distance(Point(xy)), ref, h)
            for ref, obj in objects.items()
            for h, xy in holes.items()
        )
        pair = min(
            (objects[r].distance(objects[t]), r, t)
            for r, t in combinations(objects, 2)
            if not (r.startswith("EP") and t.startswith("EP"))
        )
        if closest[0] < 3.2 - 1e-7 or pair[0] < 0.3 - 1e-7:
            raise ValueError((side, closest, pair))
        results["bottom" if side else "top"] = {
            "hole_to_envelope_mm": [round(closest[0], 5), *closest[1:]],
            "envelope_gap_mm": [round(pair[0], 5), *pair[1:]],
        }
    for r, t in combinations(loc, 2):
        if Point(loc[r][:2]).distance(Point(loc[t][:2])) < 0.21:
            raise ValueError(("same centre", r, t))
    return results


if __name__ == "__main__":
    print(check_geometry())
