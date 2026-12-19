# V5 36 颗生成与复核工具

权威输入为根目录 `bom-plan.csv` 和 `design/parts.json`，布局为 `design/placement.json`。`prepare.py` 只读取已确认身份与连接，生成本地输入；不再读取旧 assessment 门禁，不会重写采购 BOM。兼容封装只读复用 V3/V4 的已保存数据，来源见 `checks/footprint-provenance.json`。

完整重建与复核，在 V5 内执行：

```bash
bash tools/build.sh
```

依赖当前本机 `/tmp/ot-kicad/env.sh`、KiCad 9.0.8、g++、pcbnew/Shapely/sexpdata/Pillow/PyMuPDF，以及 `/tmp/ot-fps/lceda-pro/lceda-pro` 4.1.128、bwrap、Xvfb。脚本生成可编辑设计、预览及检查记录；仅为校验调用本地 BOM 导出 API，不调用 CAM、上传或下单接口。原生导入副本保存在检查目录；原生客户端通过 `bwrap --unshare-all` 禁网，仅 V5 可写。

顺序是 prepare → layout → schematic → board/router → KiCad 网表/ERC/DRC → 实际铜面几何 → 原生打包 → 离线客户端读回 → 跨文件一致性及保护检查。`board.py` 读取生成后的原理图网表，给未用模组脚保留独立 NC 网络，不通过空网消除检查。ERC/DRC 使用 `--exit-code-violations`，一致性检查不接受过期的原生包散列。读取现有结果可单独运行：

`add_silkscreen.py` 在完成布线的板上增量添加 U8/U1/U2、D1–D4、ZD1–ZD3、LED1–LED3 位号，保留二极管阴极短线，并在 U8/U1/U2 的 1 脚旁加圆点；它不会改动焊盘、走线或铺铜。`verify_silkscreen.py` 检查这些位号、圆点与极性线；`--native` 还会核对 EPRO2 和客户端读回中的位号及 1 脚圆点。构建流程会在 KiCad 生成后、原生客户端读回后各检查一次。

```bash
source /tmp/ot-kicad/env.sh
python3 -B tools/verify_consistency.py
python3 -B tools/verify_geometry.py
python3 -B tools/check_handoff.py
```

纯封装名称/采购属性修复的局部重建（保留现有 KiCad 原理图、布局和路由）：

```bash
source /tmp/ot-kicad/env.sh
python3 -B tools/package_eda.py
bash tools/native_session.sh
python3 -B tools/verify_consistency.py
python3 -B tools/test_assembly.py
python3 -B tools/record_artifacts.py
```

`design/assembly-metadata.json` 按 23 个 C 料号保存采购封装、纯厂商型号、品牌、Value、Comment 及来源；`assembly.py` 同时供原理图、PCB 和校验读取。`design/parts.json` 的封装基准继续保存脚序/尺寸说明。原生 FOOTPRINT 的标题和 Footprint 属性使用采购封装名；DEVICE、PCB DeviceName 使用同物料统一的型号名，内部 UUID、引脚映射与实例位号保留。0805 电阻、电容、LED 的几何与引脚定义仍彼此独立。

`native_verify.py` 导入当前 epro2 后，用 `sch_ManufactureData.getBomFile` 和 `pcb_ManufactureData.getBomFile` 各导出默认列及包含 Device/Name 的分组列。保留客户端默认过滤行为；4.1.128 本轮显式 `includeValue:'yes'` 的试验返回空表，因此验证必须检查实际行数与位号覆盖，不能只判断文件存在。导出的 `.tsv` 使用带 BOM 的 UTF-16、制表符分隔。四份导出均须 23 行/36 颗、每个位号恰好一次、同料号不拆行、标准封装名一致；网表读回还逐项检查 Supplier Footprint、Manufacturer Part、Value、Comment。更改封装/器件显示名后必须验证导入未自动重命名，不能仅核对原始 epru 文本。

`verify_assembly.py` 将原生记录与 `history/before-bom-metadata-fix` 比较，仅允许本次采购元数据变化，焊盘、走线、过孔、铜面、网络与文档绑定变化均失败。`test_assembly.py` 回归覆盖旧封装名、拆行、漏位号、数量错误、焊盘变形与符号绑定变化。此基线检查针对当前修复；后续真实改板应建立新的审查基线。

`check_handoff.py` 现在核对当前输入、历史草案存档及 541 个旧版/源文件；不再要求当前 CAD 保持 47 颗。历史草案在 `history/47-part-draft`，原始 36 颗交接输入在 `history/approved-inputs-before-implementation`。`research/assessment-*` 和旧选型结果不参与生成。

最终状态与散列清单见 [实施记录](../IMPLEMENTATION-RESULTS.md)和 `checks/artifact-sha256.json`。原生实际 API 返回数据位于 `checks/native`，其中 `imported-project` 是客户端实际生成的文件夹工程读回证据；`runtime` 为离线客户端运行缓存。板框 Polyline API 的坐标返回差异见实施记录，板框尺寸用客户端实际落盘的 PCB1.epcb2 验证。
