# RV1126B 启动链路（二）：排障型 — 素材笔记

## 目标

"串口日志现象 → 卡死级判定 → 原因方向" 排障流程 + 可对照特征表。
所有特征条目以第（一）篇抓到的正常日志为基准，再逐项构造故障取异常日志。

## 计划构造的故障场景（需用户批准有害项）

| # | 场景 | 方法（草案） | 有害性 |
|---|---|---|---|
| 1 | 供电不足/不稳 | （首选）降压电源或限流；实际操作待与用户确认供电方案 | ⚠️ 有害，先讨论 |
| 2 | DDR bin 不匹配 | 烧写错误型号/频率的 DDR bin 组合的 idbloader（如 1332MHz bin 换成 DDR3-only 变体） | 可恢复（重新烧写正确 loader） |
| 3 | idbloader 损坏 | 用 dd 把 idbloader 区域写零/写错 | 可恢复（重烧） |
| 4 | U-Boot 损坏 | dd 破坏 uboot 分区头部 | 可恢复 |
| 5 | boot.img(FIT) 损坏 | 破坏 boot 分区首部 / 换错 DTB | 可恢复 |
| 6 | 分区表异常 | 破坏 GPT 头 / rootfs 起始错位 | 可恢复（重烧全镜像） |
| 7 | DTB 不配套 | kernel DTS 与板卡不符（如拿别的板 dts） | 可恢复 |

## 排障特征表骨架（等实测填充）

| 现象（串口最后输出） | 卡死级 | 首要方向 |
|---|---|---|
| （完全无输出） | BootROM/上电 | 供电、启动介质、波特率 |
| DDR Version... 后停 | DDR init | DDR bin 型号/频率、焊接 |
| SPL 后停 | SPL→U-Boot 加载 | uboot 分区/uboot.img |
| U-Boot 起、加载 kernel 停 | boot 分区/FIT | boot.img、DTB |
| Kernel 解压后 panic | kernel/DTB/rootfs | rootfs 分区、console 参数 |
| systemd 卡住 | rootfs 服务 | 挂载、服务依赖 |

## 待办

- [ ] 第（一）篇正常基线日志
- [ ] 逐场景异常日志 + dmesg/journal
- [ ] Maskrom 恢复流程确认（RKDevTool/upgrade_tool 在哪台机器可用）
