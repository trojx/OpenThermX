"""Produce a desktop-importable archive and the corresponding unpacked project."""

import io
import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import easy_pcb
import easy_sch
import pcbnew
import pymupdf
from layout import PROJECT
from PIL import Image

TITLE = "OTGateway-V5"
ROOT = PROJECT / "嘉立创EDA"
FOLDER = ROOT / TITLE
IMAGES = FOLDER / "IMAGE"
PACKAGE = ROOT / (TITLE + ".epro2")
PCB = PROJECT / "OTGateway.kicad_pcb"


def previews():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "pdf",
                "-o",
                tmp / "P1.pdf",
                PCB.with_suffix(".kicad_sch"),
            ],
            check=True,
        )
        shutil.copyfile(tmp / "P1.pdf", PROJECT / "preview/schematic.pdf")
        with pymupdf.open(tmp / "P1.pdf") as pdf:
            pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(2.6, 2.6))
            preview = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            preview.save(PROJECT / "preview/schematic.webp", lossless=True)
            preview.save(
                IMAGES / (easy_sch.eid("page") + ".webp"), lossless=True
            )
        # Subtractive mask and legend rendered independently from the actual board.
        for prefix, mirror in [("F", False), ("B", True)]:
            image = None
            for layer, color in [
                ("Cu", "#1b6756"),
                ("Mask", "#f0c675"),
                ("Silkscreen", "#fcf9df"),
            ]:
                path = tmp / "layer.svg"
                subprocess.run(
                    [
                        "kicad-cli",
                        "pcb",
                        "export",
                        "svg",
                        "--black-and-white",
                        "--mode-single",
                        "--exclude-drawing-sheet",
                        "--page-size-mode",
                        "2",
                        "-l",
                        f"{prefix}.{layer}",
                        "-o",
                        path,
                        PCB,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                with pymupdf.open(path) as svg:
                    pix = svg[0].get_pixmap(matrix=pymupdf.Matrix(14, 14), alpha=True)
                shade = Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)
                if image is None:
                    image = Image.new("RGB", shade.size, "#104238")
                image.paste(color, (0, 0, *image.size), shade.getchannel("A"))
                if layer == "Mask":
                    image.paste("#172b30", (0, 0, *image.size), shade.getchannel("R"))
            if mirror:
                image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            image.save(PROJECT / f"preview/pcb-{prefix}.webp", quality=95)
            if not mirror:
                image.save(IMAGES / (easy_sch.eid("pcb") + ".webp"), quality=95)


def build():
    IMAGES.mkdir(exist_ok=True, parents=True)
    (PROJECT / "preview").mkdir(parents=True, exist_ok=True)
    board = pcbnew.LoadBoard(str(PCB))
    schematic = easy_sch.export()
    pcb = easy_pcb.export(board)

    def docs(text):
        return [
            ("DOCHEAD" in ln and json.loads(ln.split("||", 1)[1][:-1])["docType"], ln)
            for ln in text.splitlines()
        ]

    groups = {}
    for text in [pcb, schematic]:
        for kind, line in docs(text):
            if kind:
                current = kind
            groups.setdefault(current, []).append(line)
    order = [
        "FOOTPRINT",
        "SYMBOL",
        "DEVICE",
        "BOARD",
        "SCH",
        "SCH_PAGE",
        "PCB",
        "CONFIG",
    ]
    assert set(order) == set(groups)
    content = "".join(line + "\n" for k in order for line in groups[k])
    print(easy_sch.verify(content))
    print(easy_pcb.verify(content, board))
    (FOLDER / (TITLE + ".epru")).write_text(content, encoding="utf-8")
    metadata = {
        "title": TITLE,
        "cbb_project": False,
        "editorVersion": "4.1.128",
        "introduction": "OpenTherm Gateway V5，50 × 35 mm 两层板，单USB 5V输入，ESP32-S3-WROOM-1U-N4，外接天线。",
        "description": """<h2>OpenTherm Gateway V5</h2><p>单USB-C 5V入口，TPS62162转3V3。36颗：34颗正面SMT、2颗正面THT或混合，PCB仍为两层。</p><p>指定5V至少1A供电链，普通USB2端口不承诺满负载。GPIO35高为OT高电流，GPIO36高为低电压。未进行样板通电、制造、上传或下单。</p>""",
        "custom_tags": "[]",
    }
    (FOLDER / "project2.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    previews()
    entries = [
        "project2.json",
        TITLE + ".epru",
        *[f"IMAGE/{easy_sch.eid(k)}.webp" for k in ["page", "pcb"]],
    ]
    with ZipFile(PACKAGE, "w", ZIP_DEFLATED) as z:
        for entry in entries:
            z.write(FOLDER / entry, entry)
    with ZipFile(PACKAGE) as z:
        assert z.testzip() is None and z.namelist() == entries
        for item in entries:
            assert z.read(item) == (FOLDER / item).read_bytes()
            if item.endswith(".webp"):
                Image.open(io.BytesIO(z.read(item))).verify()
    print(PACKAGE)


if __name__ == "__main__":
    build()
