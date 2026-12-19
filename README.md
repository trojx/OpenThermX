# V5：36 颗原版/newpcb 方案已实施

2026-12-17。已完成原理图、**50×35 mm 两层 PCB**的实际顶面布局布线及可编辑嘉立创EDA专业版工程。36 颗＝34 SMT 顶面＋CN1/U11 两个顶面 THT/混合接口；四个 Ø2.2 NPTH 安装孔另计。单 USB-C 5 V，外置天线 ESP32-S3-WROOM-1U-N4，保留双光耦 OT、RC 复位、RESET/BOOT 和三灯。2026-12-19 增加 U8/U1/U2、D1–D4、ZD1–ZD3、LED1–LED3 位号与关键极性标识，见 [丝印检查](checks/silkscreen.json)。

当前 epro2 已修正 `V5_位号` 封装名及同料号 BOM 拆行问题。客户端重新导入后的原理图/PCB 默认 BOM，以及包含器件名称的 BOM，均为 **23 行、36 颗**；C6/C8、U1/U2 等七组同料号正确汇总。封装名与采购映射一致，布局、焊盘和布线保持原样，见 [BOM 与改动边界检查](checks/assembly.json)。修改前原生包和生成器保存在 [备份](history/before-bom-metadata-fix/manifest.json)。尚未执行嘉立创在线复检。

- [原生可编辑 OTGateway-V5.epro2](嘉立创EDA/OTGateway-V5.epro2)：包含 P1、PCB1、本地符号/器件/封装及预览，已经桌面客户端离线导入和读回。
- [解包工程](嘉立创EDA/OTGateway-V5/OTGateway-V5.epru)、[工程元数据](嘉立创EDA/OTGateway-V5/project2.json)。
- [KiCad 原理图](OTGateway.kicad_sch)、[PCB](OTGateway.kicad_pcb)、[项目](OTGateway.kicad_pro)；本地库在 V5.kicad_sym / V5.pretty。
- [原理图预览](preview/schematic.pdf)、[PCB 顶面](preview/pcb-F.webp)、[底面](preview/pcb-B.webp)。
- [36 颗采购 BOM](bom-plan.csv)、[逐脚连接](design/parts.json)、[实际布局](design/placement.json)、[KiCad 网表](checks/netlist.xml)。
- [实施与检查记录](IMPLEMENTATION-RESULTS.md)、[接续说明](IMPLEMENTATION-HANDOFF.md)、[设计状态](design-state.json)。

KiCad ERC、DRC、未连接项均为 **0**；嘉立创EDA 4.1.128 原生 ERC、DRC、飞线均为 **0**。[一致性检查](checks/consistency.json)核对两种工程的器件、采购身份和网表；[原生报告](checks/native/native.json)绑定当前 epro2 散列；[几何检查](checks/geometry.json)读取实际铜面，[原生几何读回](checks/native/geometry.json)核对焊盘及四孔。

U8 已修正为 1＝PGND、8＝PG，并保留 PG 的开漏输出脚型。未使用 PG 按 TI 手册接地，KiCad 对这一连接记录了 **1 项定点 ERC 豁免**及可见说明，详见[实施记录](IMPLEMENTATION-RESULTS.md)；DRC 排除列表仍为空。

指定板端 4.75～5.25 V、至少 1 A 供电。GPIO35 高对应 OT 高电流，GPIO36 高对应 OT 低电压；固件未在本轮实现。USB 连接器内部扇出有参考铜中断，板外接续主段有连续底层 GND，不宣称全链路受控阻抗、眼图或 USB 认证。通电、OT 通信、温升和负载瞬态尚未实测，详见检查记录。

旧 47 颗 CAD/生成器保存在 [历史目录](history/47-part-draft/manifest.json)，旧评估门禁保持撤销；源板对照见 [研究基线](research/source-baseline/README.md)。可用 `bash tools/build.sh` 在 V5 内重建及离线复核，见 [工具说明](tools/README.md)。不需要创建 Trellis 任务。

[保护检查](checks/protection.json)：V4/V3、pcb_0、两份源 EPRU 及 V3 交付在内的 541 个文件未改变。本轮未生成制造交付，未上传、下单。
