import hashlib
from pathlib import Path

SOURCES = {
    "N": (
        "newpcb/boiler-controller.epru",
        "822106112976c60213e03d0449425a6243ff63429599c9110f7153c37e2bd4ba",
    )
}


def source_lines(key):
    name, digest = SOURCES[key]
    b = (Path(__file__).resolve().parents[2] / name).read_bytes()
    if hashlib.sha256(b).hexdigest() != digest:
        raise ValueError("Source changed")
    return b.decode().splitlines()
