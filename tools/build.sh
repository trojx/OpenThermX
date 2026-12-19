#!/bin/bash
# Editable design and review artifacts only; no CAM, assembly or ordering exports.
set -euo pipefail
v5_project=$(cd "$(dirname "$0")/.." && pwd)
source /tmp/ot-kicad/env.sh
cd "$v5_project"
mkdir -p checks preview
python3 -B tools/prepare.py
python3 -B tools/layout.py
python3 -B tools/schematic.py
python3 -B tools/board.py
python3 -B tools/add_silkscreen.py
python3 -B tools/verify_silkscreen.py
kicad-cli sch export netlist --format kicadxml -o checks/netlist.xml OTGateway.kicad_sch
kicad-cli sch erc --format json --exit-code-violations -o checks/erc.json OTGateway.kicad_sch
kicad-cli pcb drc --format json --schematic-parity --exit-code-violations -o checks/drc.json OTGateway.kicad_pcb
python3 -B tools/verify_geometry.py
python3 -B tools/package_eda.py
bash tools/native_session.sh
python3 -B tools/verify_silkscreen.py --native
python3 -B tools/verify_consistency.py
python3 -B tools/record_artifacts.py
