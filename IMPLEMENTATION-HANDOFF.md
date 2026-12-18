# V5 实施后接续说明

2026-12-17。本轮已按用户确认的原版/newpcb **36 颗方案**完成原理图、50×35 mm 两层顶面布局布线和可编辑 `.epro2`，并完成 KiCad 与嘉立创EDA专业版的离线检查。当前结果见 [实施记录](IMPLEMENTATION-RESULTS.md)，打开入口见 [README](README.md)。本文件替代“CAD 尚未生成”的旧交接；原始交接保存在 [输入存档](history/approved-inputs-before-implementation/IMPLEMENTATION-HANDOFF.md)。

权威输入继续为 [采购 BOM](bom-plan.csv)、[逐脚连接](design/parts.json)、[设计状态](design-state.json)；[布局](design/placement.json)和工具已同步到 36 颗。`research/source-baseline` 保留两份源 EPRU 的提取证据与 2026-12-17 免换料清单快照，31/36 命中；它不是实时库存或订单报价，不需要重新扩大选型。

原生采购属性另由 [23 种物料映射](design/assembly-metadata.json)统一维护，物理焊盘继续由原封装数据定义。当前 epro2 的封装名和同料号分组已修正，并完成客户端实际 BOM 导出检查，见 [报告](checks/assembly.json)。纯采购属性修复使用工具说明中的局部重建步骤，不运行完整布局/路由重建。

36＝34 SMT 全顶面＋CN1/U11 两个顶面 THT/混合接口，四机械孔另计。单 USB-C 供电和下载，无 24 V 输入或前级电源；U8 TPS62162＋L2/C8/C9 四颗后级保留，C6/C7 在模组附近。保留外置天线 ESP32-S3-WROOM-1U-N4、双光耦 OT、R11/C5 两颗 RC 复位、RESET/BOOT、三黄色灯和四孔。

旧 U9/U12/U13/U14/U15 及其配套新增位置已经取消，ZD1/R5 已恢复。不增加 TPS2553、TLV803E、INA190、TLV6700、TLVH431 或替代独立芯片，不凑回 47。旧门禁保持 false，旧 CAD/工具已经在 V5/history/47-part-draft 归档，不能用于覆盖当前工程。

容易误改的接口约定：

| 项目 | 当前连接/方向 |
|---|---|
| USB | 全部 VBUS 直接到 5V_SYS；CC1/CC2 分别独立 5.1kΩ 到 GND |
| USB 数据 | 模组 13/14＝GPIO19/20＝D−/D＋ |
| U8 | 1 PGND 接 GND；2 VIN/3 EN 接 5V_SYS；4/5/9 接 GND；6 VOS 单独取样输出；7 SW 接 L2；8 PG 未使用并接 GND |
| 模组电源/复位 | 2 接 3V3；3 EN 由 R11=10kΩ 上拉，C5=1µF 到 GND，SW1 拉低 |
| BOOT | 模组 27＝GPIO0，SW2 下拉 |
| OT IO | 模组 28＝GPIO35 接收，高＝高总线电流；29＝GPIO36 发射，高＝低总线电压 |
| OT 空闲 | GPIO36 初始化及空闲沿用原低电压方向；不启用 Smart Power 新模式 |
| 三灯 | PWR 接 3V3；模组 18/19＝GPIO10/11 驱动 LED2/3，各有 330Ω |
| OT 桥 | D1/D2 阴极接 OT_P；D3/D4 阳极接 OT_N；OT_N 与数字 GND 分隔 |
| OT 五电阻 | R1/R2/R3/R4/R5＝330Ω/220Ω/100Ω/330Ω/1.5kΩ |
| 稳压管 | ZD1/2/3＝4.7/4.3/15V，阴极接 OT_C/OT_E1/OT_B，阳极到 OT_N |
| 两光耦 | LTV-817S-TA1-C，1A/2K/3E/4C；U2 不是带电源的逻辑光耦 |
| Q1 | BCP53-16，1B→OT_B，2C/4TAB→OT_C，3E→OT_P |

GPIO35/36 依赖 N4 模组，不得静默换成占用这两个脚的 Octal PSRAM 型号。固件不是本轮软件成果；后续软件必须遵守上述极性。

机械基准为下左原点：孔心 (4,4)/(46,4)/(46,31)/(4,31) mm，Ø2.2 NPTH、Ø6 禁铜/器件；生成器内部为上左原点、Y 向下。所有 SMT 顶面，底面有走线、铺铜、插件焊点和过孔。保留外置天线连接及馈线、USB 插头、OT 插线的工程操作包络；未提供机壳，未进行实体装配验证。Q1 散热铜是 OT_C 网，不是数字地。

如需改版，使用 [工具说明](tools/README.md)的新生成顺序；变更后重新运行可用 ERC/DRC、网表/BOM、实际几何和原生离线读回，并更新对应包散列。不能将旧结果附给新文件。当前 KiCad 报告与原生报告均为零错误/零未连接，完整范围和工具提示见实施记录。

指定板端 4.75～5.25V、至少 1A；不承诺任意普通 USB2 端口满负载取流。通电、OT 11.5～14.5mA 慢扫及实际通信、0～65℃温升、热插拔与负载瞬态仍需样板实测，不声称已经协议认证，不因此自动加回被取消的芯片。

不创建 Trellis 任务；后续工作只在 V5 内写入，保护 V4/V3、pcb_0、两份源 EPRU 和 V3 ZIP/HANDOFF。不得生成制造交付、上传、下单。
