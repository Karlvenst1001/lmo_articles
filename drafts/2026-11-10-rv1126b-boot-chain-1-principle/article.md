\---  
post_id: null  
title: "RV1126B 启动链路：五级引导从 BootROM 到 Rootfs"  
date: 2026-11-11  
updated: 2026-11-12  
product: "EASY-EAI-Nano-TB"  
labels: [底层开发, 硬件, 配置兼容]  
status: draft  
source: null  
\---

# RV1126B 启动链路：五级引导从 BootROM 到 Rootfs

### 简介

RV1126B 上电后，串口会连续吐出两百多行日志。它们不是同一个程序打的，而是四拨"人"轮流说话：芯片内固化的启动代码、厂商提供的闭源内存初始化程序、U-Boot、Linux 内核。分不清谁在说话，看日志就只能靠猜。

本文用一次冷启动（EASY-EAI-Nano-TB，串口 1500000 8N1）的实测日志，把五级引导逐个拆开：每级在干什么、日志里哪一行是它的"开场白"、对应 SDK 里的哪个文件。

| 级               | 开场日志                            | 谁打的                      | 开源 |
| --------------- | ------------------------------- | ------------------------ | -- |
| BootROM         | 无任何输出                           | 芯片内固化                    | 闭源 |
| idbloader       | `DDR ... fwver: v1.09`          | DDR 初始化 bin + U-Boot SPL | 半  |
| BL31            | `NOTICE: BL31: v2.12`           | ARM 可信固件（ATF）            | 闭源 |
| U-Boot          | `U-Boot next-dev-...`           | U-Boot                   | 开源 |
| Kernel / Rootfs | `Booting Linux on physical CPU` | 内核 + Ubuntu 24.04        | 开源 |

### 先对齐几个名词

| 名词         | 是什么                                       |
| ---------- | ----------------------------------------- |
| BootROM    | 芯片出厂固化的第一段代码，只认一种固定格式的启动文件                |
| idbloader  | 烧在 eMMC 32KiB 处的一个文件，内容是"DDR 初始化 + SPL"两段 |
| SPL        | 跑在片内小内存里的搬运工，负责把 U-Boot 从 eMMC/SD 读进内存    |
| U-Boot     | 引导程序本体，负责读内核、准备启动参数，再交给内核                 |
| FIT        | 一种镜像容器格式，一个文件装多个组件，自带哈希校验清单               |
| ATF / BL31 | ARM 的"安全世界"固件，U-Boot 启动前必须由它转交一次          |

### 级 1：BootROM，全程静默

上电后 BootROM 只做四件事：判断从哪儿启动（SPI NOR / eMMC / SD / Maskrom）→ 去那个介质的固定位置读 idbloader → 校验 → 装进片内 SRAM 执行。这一段没有任何串口输出，**所以"串口完全没反应"不等于板子没启动**。

位置是写死的：GPT 分区表占前 17KiB，idbloader 从 **32KiB**（0x40 扇区）开始，所以烧录工具里 loader 的地址永远填 `0x40`。也正因为是固定位置，只要介质按同样布局写入 idbloader，就能用它引导——这是 SD 卡救援能成立的原理。

![eMMC 引导区布局：各区域与地址对应关系](images/03-emmc-layout.svg)

### 级 2-1：DDR 初始化，一段"内存自检记录"

**DDR 就是板子的运行内存（这块板是 2GB DDR4）。** 每次上电，内存控制器并不知道手上这颗颗粒的最佳时序参数，只能现场试：先用低频跑通，再逐档升频，每升一档都测一遍读写的采样窗口够不够宽。这段日志本质是"自检 + 调参记录"：

```
DDR 6d04c3b809 wesley.yao 25/11/27-14:41:46,fwver: v1.09
DDR4, 324MHz
BW=32 Col=10 Bk=4 BG=2 CS0_Row=16 CS=1 Die BW=16 Size=2048MB
Change to: 630MHz
...
Change to: 1332MHz
Read train CS0 result:
```

逐行看：

- 第一行是版本横幅，格式为 `DDR <git 短号> <作者> <日期>,fwver: v1.09`。**这代没有老平台的 "DDR Version V1.xx" 字样**，所以查版本要认 `fwver:`。
- 第二、三行是识别结果：DDR4、位宽 32bit、总容量 2048MB。容量是**训练完成后**才打印的，能打出来就说明芯片认到了颗粒。
- `Change to: 630MHz → 1332MHz` 是升频过程，中间夹着 `Read train / Write train` 的 min/mid/max 数据——那是每根数据线的采样窗口，窗口太窄，高频下就会出错。

合起来一句话：**DDR 参数不是每个板子各写死一份，而是同一个 bin 启动时自动认颗粒、现场训练。** 所以换颗粒、换板型通常不用换文件；但训练结果（窗口宽度）值得复看，它是硬件调试的入口。

### 级 2-2：SPL，先找 SD 卡再找 eMMC

DDR 训练完，第二段 SPL 接手，任务很单一：找到 U-Boot、读进内存、跳过去。

```
U-Boot SPL next-dev-g4613569edb-250929
Trying to boot from MMC2
spl: mmc init failed with error: -123
Trying to boot from MMC1
SPL: A/B-slot: _a, successful: 0, tries-remain: 7
Trying fit image at 0x4000 sector
```

- `MMC2` 是 SD 卡槽，`MMC1` 是 eMMC。SPL **先试 SD 再试 eMMC**，`-123` 不是故障，是 `-ENOMEDIUM`（没插卡）。反过来说，插一张带系统的 SD 卡会优先从 SD 启动——"同一块板换个人就启动行为不一样"，多半是这个原因。
- `A/B-slot: _a, tries-remain: 7` 表示 U-Boot 在 eMMC 里存了两份（A 槽、B 槽），现在用 A，失败还能重试 7 次。双保险，坏一份不影响开机。
- `Trying fit image at 0x4000 sector`：0x4000 扇区 × 512 字节 = 8MiB，正是 A 槽 U-Boot 的起点。这个数字和分区表里的 `uboot 0x00002000@0x00004000` 完全一致——**日志说的位置和分区表写的位置能互相验证**，排障时很好用。

![A/B 双槽回退流程：A 槽校验失败自动切 B 槽](images/05-ab-slot-fallback.svg)

### 级 3：BL31，那句 ERROR 是正常配置

SPL 校验完 U-Boot 镜像，并不直接跳 U-Boot，而是先把 CPU 交给 ATF（ARM 可信固件）的 BL31；BL31 做完安全初始化，再把控制权交给 U-Boot：

```
NOTICE:  BL31: v2.12(release):v2.12.0-84-gbe86983f3, fwver: v1.13
INFO:    Using opteed sec cpu_context!
WARNING: No OPTEE provided by BL2 boot loader
ERROR:   Error initializing runtime service opteed_fast
INFO:    Entry point address = 0x40200000
INFO:    SPSR = 0x3c9
```

- `Entry point 0x40200000` 与 SPL 那句 `Jumping to U-Boot(0x40200000) via ARM Trusted Firmware` 对得上，说明"先过 BL31 再进 U-Boot"这条路线。
- `SPSR = 0x3c9` 表示跳过去时 CPU 处于 EL2（一种特权等级），U-Boot 就跑在这一级。
- **那行 `ERROR` 不用管**：固件配置里没启用 OP-TEE（`RV1126BTRUST.ini` 中 `[BL32_OPTION] SEC=0`），BL31 找不到 TEE 镜像就报这一句。这块板每次启动都会打，正常。

### 级 4：U-Boot，Model 会打印两次

U-Boot 是真正干活的引导程序：初始化 eMMC、网卡、屏幕，然后读内核。

```
U-Boot next-dev-g4613569edb-250929
Model: Rockchip RV1126B Evaluation board
DRAM:  2 GiB
PartType: EFI
...
Model: Rockchip RV1126B NANO V10 Board
Hit key to stop autoboot('CTRL+C'):  0
```

- `Model` 打了两次且名字不同：第一次是 U-Boot 自带的通用设备树（Evaluation board），读入板级设备树 `rk-kernel.dtb` 后为点屏又打一次。**以第二次为准**，它和内核的 `Machine model` 一致。
- `PartType: EFI` 说明分区表是 GPT 格式；`Using default environment` 说明没改过 U-Boot 环境变量（改过 bootargs 却"不生效"，先看这行）。
- 最后一行是进 U-Boot 命令行的时机，按 Ctrl+C 就停在 `=>` 提示符。

随后 U-Boot 从 boot 分区读内核。boot 分区**没有文件系统**，直接是一个 FIT 容器：

```
## Loading kernel from FIT Image ...
     Data Size: 16607240 Bytes = 15.8 MiB
## Loading ramdisk from FIT Image ...
     Data Size: 8600487 Bytes = 8.2 MiB
## Loading fdt from FIT Image ...
     Data Size: 76405 Bytes = 74.6 KiB
   Verifying Hash Integrity ... sha256+ OK
Starting kernel ...
```

内核（未压缩 15.8MiB）、内存盘（8.2MiB）、设备树（74.6KiB）三样装在一个文件里，各带 sha256。校验全 OK 才往下走，任何一项不对就停在这里——这就是排障篇里"U-Boot 停住"那一级的由来。

![boot.img FIT 容器结构与 sha256 校验](images/04-fit-container.svg)

### 级 5：Kernel 与 Rootfs

```
Machine model: Rockchip RV1126B NANO V10 Board
Kernel command line: storagemedia=emmc ... console=ttyFIQ0 root=PARTUUID=614e0000-0000
  rootfstype=ext4 ... androidboot.fwver=ddr-v1.09-6d04c3b809,bl31-v1.13,uboot-g4613569ed-09/21/2026
[    3.999618] EXT4-fs (mmcblk0p5): mounted filesystem with ordered data mode
[    4.256722] systemd[1]: systemd 255.4-1ubuntu8.17 running in system mode
```

- `console=ttyFIQ0`：RV1126B 的调试串口走 FIQ debugger 这一路，**不是大家习惯的 ttyS2**，改串口配置时容易踩。
- `root=PARTUUID=614e0000-0000` 指向 rootfs（实际落在 mmcblk0p5），挂载成功后 systemd 接管，约 4.3 秒。
- 命令行末尾那串 `androidboot.fwver` 是 U-Boot 拼进去的实际引导固件版本，下面单独讲怎么看。

### 构建链路与闭源边界

```
make.sh --spl-new
 ├─ mk-spl.sh --ini RV1126BMINIALL.ini --tpl <ddr.bin> --spl u-boot-spl.bin → MiniLoaderAll.bin
 ├─ atf --ini RV1126BTRUST.ini          → trust.img（BL31 SEC=1 / BL32 SEC=0）
 └─ mkimage -f u-boot.its -E u-boot.itb → uboot.img（atf-1..4 + uboot + fdt）
```

![RV1126B 构建链路：构建步骤、产物镜像与 eMMC 落位](images/01-build-chain.svg)

闭源边界很清楚：BootROM 在芯片内部，DDR bin、BL31、BL32 在 SDK 的 `rkbin/` 下只有二进制，没有源码。**能改的是 SPL、U-Boot、内核**；想调 DDR 参数只能换 bin 或改 ini。

两个"为什么合成一个文件"也顺带说清：BootROM 只认一个连续镜像，所以 DDR 初始化程序和 SPL 被打包成 `MiniLoaderAll.bin`；`uboot.img` 用 FIT 把 BL31、U-Boot、设备树装进同一个带哈希清单的容器，SPL 读一次就能校验全部六项，不必依赖文件系统。uboot 分区 4MiB 里装了 A/B 两份（A 在 0x4000、B 在 0x5000 扇区），单份坏了 SPL 自动切另一份。

![五级引导的开源与闭源边界](images/02-open-closed-boundary.svg)

### 查"板上到底跑的是哪版固件"

`uname -a` 和 `lsb_release -a` 是日常最常用的两条，但它们只覆盖最上面一层。三条命令各管一段：

| 命令                  | 本板输出（节选）                                                                               | 能回答             |
| ------------------- | -------------------------------------------------------------------------------------- | --------------- |
| `uname -a`          | `Linux EASY-EAI-NANO-TB 6.1.141 #1 SMP Mon Sep 21 03:24:10 UTC 2026 aarch64 GNU/Linux` | 内核版本、架构、编译时间    |
| `lsb_release -a`    | `Ubuntu 24.04.5 LTS` / `noble`                                                         | 发行版（rootfs 用户态） |
| `cat /proc/cmdline` | `... androidboot.fwver=ddr-v1.09-6d04c3b809,bl31-v1.13,uboot-g4613569ed-09/21/2026`    | **引导固件三级版本**    |

为什么必须看最后一条：DDR 初始化、BL31、U-Boot 在系统起来之后都已不运行，内核没法报它们，`uname` 也看不到。U-Boot 在启动时把自己的版本拼进内核命令行，这是进系统后唯一的查询途径。

这串怎么读——逗号分三段，每段是"名字-版本-哈希/日期"：

- `ddr-v1.09-6d04c3b809` → 对应串口第一屏的 `DDR 6d04c3b809 ... fwver: v1.09`
- `bl31-v1.13` → 对应 `NOTICE: BL31: ... fwver: v1.13`
- `uboot-g4613569ed-09/21/2026` → 对应 `U-Boot next-dev-g4613569edb` 的 git 短号与编译日期

用途很直接：重烧 loader 或 U-Boot 后重启，这三段变了才算真生效；客户报"我烧的是 xx 版"，用这一行就能对账，不用再问"你确定烧进去了吗"。串口还在手上时，启动第一屏也有同样的信息，只是要往上翻。

上面这张表还有个隐藏彩蛋：`uname -a` 里的编译时间 `Sep 21 03:24:10 UTC 2026`，与 `fwver` 里 uboot 的 `09/21/2026` 是同一天——同一次固件构建的三样产物，版本号在这里互相印证。如果哪天只换了内核没换 loader，这两处日期就会错开，一眼能看出"改了哪一层"。

### 总结

- 五个阶段、四个来源，先认清是"谁"在打印，再判断正常与否。
- 三句"看着像报错、其实正常"：`mmc init failed with error: -123`（SD 槽没卡）、`Error initializing runtime service opteed_fast`（没启用 TEE）、`Could not find baseparameter partition`（开机 logo 用默认）。
- 版本对账分两层：内核和系统用 `uname -a`、`lsb_release -a`；引导固件（DDR / BL31 / U-Boot）看 `/proc/cmdline` 里的 `androidboot.fwver`。
- 卡住了怎么定位，见下一篇《RV1126B 启动排障：串口日志定位卡死级》。

### 结语

五级链路看着层级多，其实每一级的"台词"都是固定的：BootROM 不说话，DDR 报 `fwver`，SPL 数槽位，BL31 报 Entry，U-Boot 打两次 Model。记住这些开场白，两百行串口日志就只是五段重复的短剧，而不是一本天书。下一篇我们把这个剧本反过来用——从最后一句台词，倒推戏是在哪一幕断的。
