# V5 36 颗实施与检查记录

2026-12-17。按已确认的原版/newpcb 实用拓扑完成可编辑设计；采购型号、数量和电气边界保持 36 颗。工程位于 [嘉立创EDA原生包](嘉立创EDA/OTGateway-V5.epro2)及根目录 KiCad 文件；原始交接输入和旧 47 颗草案分别保存在 `history/approved-inputs-before-implementation`、`history/47-part-draft`。

| 检查 | 实际结果 | 证据 |
|---|---|---|
| KiCad 9.0.8 ERC | 0 未处理违规；1 项 PG 接地定点豁免，依据见下文 | [erc.json](checks/erc.json) |
| KiCad DRC | 0 违规、0 未连接、0 原理图差异，排除列表为空 | [drc.json](checks/drc.json) |
| 原生 4.1.128 格式 | 校验成功；epro2 导入为 P1/PCB1 | [format.json](checks/native/format.json) |
| 原生 ERC / DRC / 飞线 | 0 / 0 / 0 | [native.json](checks/native/native.json) |
| 原理图、PCB、BOM | 36 颗；34 SMT 顶面＋2 顶面 THT/混合 | [consistency.json](checks/consistency.json) |
| 原生 BOM 采购身份 | 36 个位置的 C 编码与根 BOM 一致；厂商型号按采购映射去除附加标称文字 | [BOM-readback.json](checks/native/BOM-readback.json) |
| 修正后的采购封装及 BOM 分组 | 原生原理图/PCB 默认及含器件名称的四份导出均 23 行、36 颗；七组同料号无拆行 | [assembly.json](checks/assembly.json)、[PCB 默认 BOM](checks/native/BOM-pcb-default.tsv) |
| 电气网表 | 26 个已命名网络、108 个已接逻辑脚；29 个模组 NC；KiCad/原生原理图/PCB 一致 | [netlist.xml](checks/netlist.xml)、[原生网表](checks/native/schematic-netlist.json) |
| 原生物理读回 | 148 个器件焊盘；四孔 NPTH、Ø2.2；客户端落盘板框 50×35；最大焊盘坐标差约 0.00167 mm | [原生几何](checks/native/geometry.json) |
| 旧版/源保护 | 541 个文件，0 改变、0 缺失 | [protection.json](checks/protection.json) |

原生检查由桌面嘉立创EDA专业版 **4.1.128.eafc08c8** 执行：`bwrap --unshare-all` 隔离网络、OFFLINE 模式、临时副本导入，实际打开 P1/PCB1 后调用 ERC、DRC、飞线、网表、层叠、器件与焊盘 API，关闭临时会话。不是仅检查 ZIP/JSON，也没有调用 CAM 或制造 API。报告记录当前 epro2 的 SHA-256；归档内为原生 DOCUMENT 记录、本地库和两张预览，解包文件内容逐字节一致。

本机原生 Polyline API 有一项明确限制：对板框图元 `e540`，`getState_Polygon()` / `getSource()` 返回了约 2×1.25 mm 的另一处几何，而客户端实际导入后写出的 `pcb/PCB1.epcb2` 中，同一个 `e540` 的 `BOARD_OUTLINE` 为 50×35 mm。该 API 板框几何检查**没有记为通过**。当前尺寸采用客户端实际落盘文件读取，另将该文件的 36 个器件、148 个器件焊盘、四孔、249 条线、57 个过孔和全部填充铜面积与 KiCad 逐项核对通过；原生 API 的焊盘、孔位、网表和层叠读回也分别通过。原生落盘工程和原始返回数据保存在 `checks/native/imported-project`、`checks/native/board.json`，便于复核。没有用改动 DRC 规则或豁免来掩盖这个 API 差异。

实际布局为 50×35 mm、两层铜、全部 34 SMT 顶面，CN1/U11 顶面装入。四孔下左原点 (4,4)/(46,4)/(46,31)/(4,31) mm，Ø2.2、Ø6 禁铜及器件；原生坐标读回分辨率为 0.1 mil，几何比对使用 0.002 mm 容差。最小封装包络间距 0.30 mm，孔心到器件包络最小 3.20066 mm，实际铜面距孔心均大于 3.0276 mm。

[实际几何检查](checks/geometry.json)读取填充后的铜、焊盘、走线和过孔：OT 与数字域最近铜间距顶层 1.35 mm、底层 0.90 mm；逻辑侧 OT_RX/OT_TX 没有归入总线铜域。Q1 顶层 OT_C 散热铜面积约 30.47 mm²。U8 输入 C8、SW/L2/C9 紧凑，SW 直接离开 7 脚；VOS 从 6 脚单独接输出，不再跨过相邻焊盘。

USB 两条主连接线各 6.85557 mm，连接器内部交叉/联接各 1.77279 mm，无额外数据过孔；其中 0.37 mm 等宽段各约 0.95 mm。从 x≥9 mm 的外接续主段投影均有连续底层 GND；连接器密集孔区的投影仍分别约有 2.6048/1.6891 mm 不在底层 GND 上。这里只记录实际铜面回流条件，不宣称全链路受控阻抗、眼图或 USB 合规认证。

封装已同步：U1/U2 为 LTV-817S-TA1-C 四脚光耦；ZD1/2/3 为 SOD-123，SW1/SW2 为 C720477 对应焊盘，三灯为 C2296/KT-0805Y 并保留 A/K；Q1 使用 BCP53 的 1B/2C/3E/4TAB。旧五颗独立芯片及新增配套网络已从当前工程移除，ZD1/R5 与原接收极性、RC 复位恢复。输入链为单 USB 5V_SYS→TPS62162 后级，没有旧限流开关或 FAULT GPIO4。

审计后修正 U8 TPS62162 的符号定义：1 脚为 PGND（电源输入型），8 脚为 PG（开漏输出型）；此前两脚的名称和电气类型有误。生成器、本地符号库、KiCad/原生原理图及预览同步修正。两脚仍各自接 GND，符合 TI 对未使用 PG 的连接说明；本次修正保持逐脚网络和 KiCad PCB 文件不变，并重新生成原生包及对应检查记录。引脚定义及未使用 PG 的接法见 [TI 数据手册第 4、10 页](https://www.ti.com/lit/ds/symlink/tps62162.pdf)。

PG 使用真实开漏脚型后，KiCad 会对 U8.8 与 GND 的 PWR_FLAG（#FLG00，电源输出型）报告 `pin_to_pin` 冲突。该接法由上述手册明确允许，因此只对这两个实例的这一项冲突记录局部 ERC 豁免，并在两种原理图中添加可见说明；全局规则及 DRC 排除列表保持原值。[原始诊断](checks/u8-pg-ground-erc-before-local-exclusion.json)和[定点豁免读回](checks/u8-pg-ground-erc-excluded.json)保留以供复核；后者仅含这一个 `excluded: true` 项。

固件接口：GPIO19/20 为 USB D−/D＋；GPIO35 高＝OT 高电流；GPIO36 高＝OT 低电压，初始化/空闲沿用原低电压方向；GPIO0 为 BOOT，GPIO10/11 驱动 LED2/3。模组保持 N4 变型。本轮没有实现固件。

KiCad 打包运行时会打印“找不到 /usr/share/kicad/schemas/api.v1.schema.json”和 libcurl 无版本信息提示：这是本机解包工具链路径/依赖提示。网表、ERC/DRC 和预览命令均完成并返回成功，ERC/DRC JSON 明确为零；另以原生客户端完成格式与电气读回，不将该提示隐藏或写成没有发生。工具版本与结果另见 [工具链记录](checks/toolchain.json)。

未进行样板通电、USB 枚举/眼图、OT 11.5～14.5 mA 慢扫与实际通信、热插拔、0～65℃温升、持续负载/瞬态、外置天线或机壳实装验证。保留板端 4.75～5.25 V、至少 1 A 的指定供电条件；不声称任意普通 USB2 端口满负载或协议认证。这些未实测项目不作为恢复被取消芯片的选型门禁。

采购元数据修复只写 V5，保留修改前备份，未重建 KiCad 布局/布线。原生包的文档 UUID、焊盘、网络和铜记录均与备份一致，仅封装/器件标题、采购属性及四个容量显示文字改变。默认 BOM 与包含 Device/Name 的分组导出均逐位号验证通过，六项反例回归及代码检查通过，见 [质量记录](checks/assembly-quality.json)。本地导出仅作为验证证据，嘉立创在线检查尚未执行。

本轮只写 V5，未创建 Trellis 任务，未生成制造/贴片/钻孔交付，未上传、下单。最终文件散列见 [artifact-sha256.json](checks/artifact-sha256.json)；完整重建和采购元数据局部重建分别见 [工具说明](tools/README.md)。

2026-12-19 增补顶层极性丝印：U8/U1/U2、D1–D4、ZD1–ZD3、LED1–LED3 均有可见位号；U8/U1/U2 的 1 脚用圆点标记，二极管/稳压管/LED 的阴极短线保留。此项只在现有 PCB 上加图形，焊盘、网络、走线、过孔和铺铜与改动前一致。KiCad 与嘉立创离线读回均为 0 DRC/未连接/飞线，13 个位号、3 个 1 脚圆点和 10 个 K 侧标记通过专项检查，见 [silkscreen.json](checks/silkscreen.json)；原生工程及预览已更新，BOM 仍为 23 行/36 颗，在线工厂复检尚未执行。
