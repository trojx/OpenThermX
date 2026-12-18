# V5 当前设计基准

当前按用户指定的原版与 newpcb 实用电路收敛，**简化方案为 36 颗＝34 SMT＋2 THT/混合**。额外加入的 TPS2553、TLV803E、INA190、TLV6700、TLVH431 五颗独立芯片及配套元件全部取消，恢复源板双光耦 OT 与 RC 复位，不为可靠性增强另增独立功能块。

- [本轮取舍、逐项删减与平替](research/source-baseline/README.md)
- [36 颗评估 BOM](research/source-baseline/candidate-bom.csv)
- [逐脚连接](research/source-baseline/candidate-parts.json)、[两份源工程证据](research/source-baseline/source-evidence.json)、[检查结果](research/source-baseline/results.json)

**工程状态：评估与简化清单完成，CAD 尚未同步。** 本目录根部的原理图、PCB、`bom-plan.csv` 及旧生成器仍属于未获认可的 47 颗草案，不对应上述 36 颗方案；不得用旧评估 gate 和生成器恢复已经取消的五颗芯片。此前 `power-assessment.md`、`single-side-assessment.md` 与 `necessity-review/` 保留作历史对照，当前选型取舍以 `source-baseline/README.md` 为准。

后续工程保留 50×35 mm、两层铜、顶面贴片、外置天线 ESP32-S3-WROOM-1U-N4、OT 双线口、单 USB 供电/下载、两按键、三灯、四孔。指定供电链为板端 4.75～5.25 V、至少 1 A；没有通用 USB 端口或 OT 全温协议认证声明。

V4、V3、`/home/pcb_0`、两份源 EPRU 均受保护；不生成制造交付、不上传、不下单。
