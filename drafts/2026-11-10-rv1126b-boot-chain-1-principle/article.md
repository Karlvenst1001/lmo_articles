---
post_id: null
title: "RV1126B 启动链路：五级引导从 BootROM 到 Rootfs"
date: 2026-11-11
updated: 2026-11-11
product: "EASY-EAI-Nano-TB"
labels: [底层开发, 硬件, 配置兼容]
status: draft
source: null
---

# RV1126B 启动链路：五级引导从 BootROM 到 Rootfs

### 简介

RV1126B 上电后，串口会连续吐出两百多行日志，它们来自四个不同的代码来源：芯片内固件、rkbin 闭源 blob、U-Boot、Linux 内核。分不清谁在说话，排障就只能靠猜。本文用一次冷启动（EASY-EAI-Nano-TB，串口 1500000 8N1）的实测日志，把五级引导逐级对到 SDK 里的文件和配置上。

| 级 | 起手日志特征 | 代码来源 | 开源 |
|---|---|---|---|
| BootROM | 无任何输出 | 芯片内固件 | 闭源 |
| idbloader | `DDR ... fwver: v1.09` | rkbin DDR bin + u-boot SPL | 半 |
| BL31 | `NOTICE: BL31: v2.12` | rkbin ATF blob | 闭源 |
| U-Boot | `U-Boot next-dev-...` | u-boot | 开源 |
| Kernel/Rootfs | `Booting Linux on physical CPU` | kernel + Ubuntu 24.04 | 开源 |

### 级 1：BootROM，全程静默

上电后 BootROM 只做四件事：采样启动介质（SPI NOR / eMMC / SD / Maskrom）→ 从介质固定偏移读 idbloader → 校验 → 载入片内 SRAM 执行。RV1126B 在这段没有任何串口输出，**所以"串口完全没反应"不能判定板子没启动**，这是后面排障的前提。

偏移是写死的：GPT 占前 17KiB，idbloader 从 **32KiB**（0x40 扇区）开始，所以烧 loader 时地址永远填 `0x40`。也正因为偏移固定，任意介质只要按同样布局写入 idbloader 就能引导——这是 SD 卡救援能成立的原因。

### 级 2：idbloader = DDR 初始化 + SPL

这两段被打包成同一个文件（`MiniLoaderAll.bin`），烧在 eMMC 32KiB 处，不是分区。先跑 DDR：

```
DDR 6d04c3b809 wesley.yao 25/11/27-14:41:46,fwver: v1.09
DDR4, 324MHz
BW=32 Col=10 Bk=4 BG=2 CS0_Row=16 CS=1 Die BW=16 Size=2048MB
Change to: 630MHz
...
Change to: 1332MHz
Read train CS0 result:
```

三个要点：banner 里**没有 "DDR Version" 字样**（和老平台不同），排障按 `fwver:` 抓；频率按 324 → 630 → 780 → 1332MHz 逐档升，每档打 clk skew 和 vref；`ddrconf 12` 说明用的是通用 bin（`rv1126b_ddr_1332MHz_v1.09.bin`），DDR 颗粒类型**运行时自动识别**，不是一料一 bin。

紧接 SPL：

```
U-Boot SPL next-dev-g4613569edb-250929
Trying to boot from MMC2
spl: mmc init failed with error: -123
Trying to boot from MMC1
SPL: A/B-slot: _a, successful: 0, tries-remain: 7
Trying fit image at 0x4000 sector
```

`-123` 是 `-ENOMEDIUM`，MMC2（SD 槽）没插卡而已。**启动顺序是先 SD 后 eMMC**，插一张带系统的 SD 卡会优先从 SD 起——"换了板子行为不一致"多半来自这里。`0x4000 sector` × 512B = 8MiB，与分区表 `uboot 0x00002000@0x00004000` 完全对得上，日志和分区表可以互相验证。

### 级 3：BL31，那句 ERROR 是正常的

SPL 校验完 FIT 里的六个子项后，不是直接跳 U-Boot，而是先跳 BL31：

```
NOTICE:  BL31: v2.12(release):v2.12.0-84-gbe86983f3, fwver: v1.13
INFO:    Using opteed sec cpu_context!
WARNING: No OPTEE provided by BL2 boot loader
ERROR:   Error initializing runtime service opteed_fast
INFO:    Entry point address = 0x40200000
INFO:    SPSR = 0x3c9
```

`Entry point 0x40200000` 与 SPL 的 `Jumping to U-Boot(0x40200000) via ARM Trusted Firmware(0x40000000)` 一致；`SPSR = 0x3c9` 表示跳到 EL2，U-Boot 在 EL2 运行。**那句 opteed ERROR 属正常**：`RV1126BTRUST.ini` 里 `[BL32_OPTION] SEC=0`，本来就没让 OP-TEE 参与，BL31 找不到 tee.bin 就报这行。同理 `SEC=1` 的 BL31 走的是签名容器。

### 级 4：U-Boot，Model 会打印两次

```
U-Boot next-dev-g4613569edb-250929
Model: Rockchip RV1126B Evaluation board
DRAM:  2 GiB
PartType: EFI
...
Model: Rockchip RV1126B NANO V10 Board
Hit key to stop autoboot('CTRL+C'):  0
```

第一次 Model 来自 U-Boot 自带的 DT（通用名），载入 `rk-kernel.dtb` 后为显示初始化再打印一次，**以第二次为准**——它和内核的 `Machine model` 一致。`PartType: EFI` 说明用 GPT；`Using default environment` 说明没存过 U-Boot 环境变量。

随后 `boot_fit` 从 boot 分区读内核。boot 分区是 **RAW FIT（无文件系统）**，内含三个子镜像：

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

kernel 未压缩 15.8MiB、ramdisk 8.2MiB、fdt 74.6KiB，三者 sha256 全部校验通过。注意 bootargs 也是这一步由 `boot_fit` 按分区表拼出来的。

### 级 5：Kernel 与 Rootfs

```
Machine model: Rockchip RV1126B NANO V10 Board
Kernel command line: storagemedia=emmc ... console=ttyFIQ0 root=PARTUUID=614e0000-0000
  rootfstype=ext4 ... androidboot.fwver=ddr-v1.09-6d04c3b809,bl31-v1.13,uboot-g4613569ed-09/21/2026
[    3.999618] EXT4-fs (mmcblk0p5): mounted filesystem with ordered data mode
[    4.256722] systemd[1]: systemd 255.4-1ubuntu8.17 running in system mode
```

`console=ttyFIQ0`——RV1126B 的调试串口是 FIQ debugger，**不是 ttyS2**。`root=PARTUUID=614e0000-0000` 落在 mmcblk0p5。最值钱的是 `androidboot.fwver`：U-Boot 把实际运行的 DDR/BL31/U-Boot 版本拼进内核命令行，进系统后 `cat /proc/cmdline` 就能对账"烧进去的到底是不是这版固件"，不用靠猜。

时间上：SPL 自计 200ms，U-Boot 660ms（含 DRM logo），内核起算 0.93s，rootfs 挂载 4.0s，systemd 4.26s 接手。

### 构建链路与闭源边界

```
make.sh --spl-new
 ├─ mk-spl.sh --ini RV1126BMINIALL.ini --tpl <ddr.bin> --spl u-boot-spl.bin → MiniLoaderAll.bin
 ├─ atf --ini RV1126BTRUST.ini          → trust.img（BL31 SEC=1 / BL32 SEC=0）
 └─ mkimage -f u-boot.its -E u-boot.itb → uboot.img（atf-1..4 + uboot + fdt）
```

闭源边界很清楚：BootROM 在芯片内部，DDR bin、BL31、BL32 在 `rkbin/` 下只有 blob，顶层没有 ATF/OP-TEE 源码。**能改的是 SPL、U-Boot、kernel**；DDR 参数想调只能换 bin 或改 ini。

顺带解释两个"为什么打包成一个文件"：idbloader 把 DDR bin 和 SPL 合在一起，是因为 BootROM 只认一个连续镜像；`uboot.img` 用 FIT 把 BL31（atf-1..4）、U-Boot、fdt 装进同一个带哈希清单的容器，SPL 读一次就能校验全部六项，不必依赖文件系统。uboot 分区 4MiB 里放了 A/B 两份（A 在 0x4000、B 在 0x5000 扇区），单份坏了 SPL 会自动回退。

### 总结

- 五个阶段、四个来源，先认清楚是"谁"在打印，再判断正常与否。
- 三句"看似报错实为正常"：`mmc init failed with error: -123`（SD 槽没卡）、`Error initializing runtime service opteed_fast`（BL32 未启用）、`Could not find baseparameter partition`（logo 用默认）。
- 想确认板上跑的是哪版固件，看 `cat /proc/cmdline` 里的 `androidboot.fwver`。
- 卡住了怎么定位，见下一篇《RV1126B 启动排障：串口日志定位卡死级》。
