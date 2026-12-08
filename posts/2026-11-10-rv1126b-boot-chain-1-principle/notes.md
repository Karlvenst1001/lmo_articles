# RV1126B 启动链路（一）：原理型 — 素材笔记

## 一、测试环境（2026-11-11 板端实测）

| 项目 | 实测值 | 来源 |
|---|---|---|
| 板卡 | EASY-EAI-Nano-TB（RV1126B） | 设备树 / U-Boot Model |
| Kernel model | `Rockchip RV1126B NANO V10 Board` | 内核打印 |
| DDR | DDR4，2048MB，BW=32，CS0_Row=16，Die BW=16，1332MHz | DDR bin 日志 |
| DRAM（U-Boot 视角） | 2 GiB | `DRAM:  2 GiB` |
| 系统 | Ubuntu 24.04 (noble)，systemd 255.4-1ubuntu8.17 | 内核/系统日志 |
| 内核 | 6.1.141，gcc-arm-10.3-2021.07 | `Linux version` |
| U-Boot | `next-dev-g4613569edb-250929 #zhangdexu (Sep 21 2026)` | U-Boot 版本行 |
| BL31 | ATF v2.12(release) `v2.12.0-84-gbe86983f3`，fwver **v1.13** | BL31 打印 |
| 串口 | COM6（CH340），**1500000** 8N1 | 本地抓取 |
| SDK 配置 | `BOARD_NANE=EASY-EAI-NANO-TB`、`CODENAME=noble`、`UBOOT_BUILD_TARGET=rv1126b-nano-b`、`UBOOT_BUILD_PARAMETER=--spl-new`、`KERNEL_DTS=rv1126b-nano`、`KERNEL_FMT=FIT` | `.config` |

## 二、五阶段实测日志（原始摘录）

### 阶段 0：BootROM —— 无输出
上电后串口静默，第一条可见字符即 DDR bin 的 banner。BootROM 只做：采样启动方式（SPI NOR / eMMC / SD / Maskrom）→ 从存储介质固定偏移读 idbloader → 校验 → 载入 SRAM 执行。全程无串口输出，**串口"完全没反应"不能判定板子没启动**（这是排障篇的关键前提）。

### 阶段 1：DDR init（rkbin 闭源 blob）
```
DDR 6d04c3b809 wesley.yao 25/11/27-14:41:46,fwver: v1.09
In
Derate1 tREFI1x SR93 PD13
rgef1
ddrconf 12
DDR4, 324MHz
BW=32 Col=10 Bk=4 BG=2 CS0_Row=16 CS=1 Die BW=16 Size=2048MB

Change to: 324MHz
clk skew: 0x84

Change to: 630MHz
...
Change to: 780MHz
...
Change to: 1332MHz
clk skew: 0x84
Read gate CS0 result: Byte0 0x283, Byte1 0x25a, Byte2 0x27f, Byte3 0x26b,
rx vref: 42.0%
Read train CS0 result:
DQS0: 0x31
min:   0x03 0x02 0x02 0x03 0x03 0x02 0x02 0x02
mid:   0x1E 0x1C 0x1C 0x1E 0x1D 0x1B 0x1C 0x1C
max:   0x39 0x37 0x36 0x3A 0x38 0x35 0x37 0x36
range: 0x36 0x35 0x34 0x37 0x35 0x33 0x35 0x34
...(DQS1/DQS2/DQS3 同格式)
tx vref: 73.7%
Write train CS0 result:
...(同格式)
out
```
要点：
- banner 格式 `DDR <git-hash> <作者> <yy/mm/dd-hh:mm:ss>,fwver: vX.XX`——**没有 "DDR Version" 字样**，与老平台（RK3399/RK3568）的 `DDR Version V1.xx` 不同，排障时按 `fwver:` 抓
- 频率阶梯 324 → 630 → 780 → 1332MHz，每档打印 clk skew / vref；最终 `Size=2048MB` 是**训练完成后**才打印的容量
- `ddrconf 12` 与 `DDR4` 说明：MINIALL 引用的是通用 bin `rv1126b_ddr_1332MHz_v1.09.bin`，**DDR 类型由颗粒侧自动识别**，不是"一料一 bin"
- 训练结果（Read gate / Read train / Write train 的 min/mid/max/range）是**换 DDR 颗粒、改板、降频后必须复看的数据**；range 过窄意味着时序裕量不足
- 这之后紧跟 `out` —— 表示 DDR 控制器已出训练态，把控制权交回

### 阶段 2：SPL（u-boot-spl，开源）
```
U-Boot SPL board init
U-Boot SPL next-dev-g4613569edb-250929 #zhangdexu (Sep 21 2026 - 03:22:45)
Ram size: 80000000
Trying to boot from MMC2
MMC: no card present
mmc_init: -123, time 1
spl: mmc init failed with error: -123
Trying to boot from MMC1
Best phase range 270-203 (27 len)
Successfully tuned phase to 57, used 1ms
SPL: A/B-slot: _a, successful: 0, tries-remain: 7
Trying fit image at 0x4000 sector
## Verified-boot: 0
## Checking atf-1 0x40000000 (lzma @0x40200000) ... sha256(d63d9bf6ba...) + sha256(b0f62cccba...) + OK
## Checking uboot 0x40200000 (lzma @0x40400000) ... sha256(a3e3bc91ff...) + sha256(533cf2bcbb...) + OK
## Checking fdt 0x40303528 ... sha256(c35b05800c...) + OK
## Checking atf-2 0x3ffbb000 ... sha256(43c0a8f55e...) + OK
## Checking atf-3 0x3ff1e000 ... sha256(96c0541dae...) + OK
## Checking atf-4 0x3ffbd000 ... sha256(8cb1ae2802...) + OK
Jumping to U-Boot(0x40200000) via ARM Trusted Firmware(0x40000000)
tsadc otp bias=0x0 offset=0x0, grf offset=0x0
tsadc width=0x20b8182d 14565 lo=6189 hi=8376, bias=0x4d
Total: 200.606/255.388 ms
```
要点：
- **启动顺序先 MMC2（SD 卡）后 MMC1（eMMC）**：`-123 = -ENOMEDIUM`。插了带系统的 SD 卡会**优先从 SD 启动**，这是"换了板子行为不一致"的常见来源
- `Best phase range / tuned phase` 是 eMMC 采样相位训练（HS200 需要）
- `A/B-slot: _a, successful: 0, tries-remain: 7`：SPL 里的 A/B 槽逻辑（misc 分区存元数据）
- `Trying fit image at 0x4000 sector` = 8MiB 偏移 = 分区表 `uboot@0x4000`，**两条信息可直接互相验证**
- `## Verified-boot: 0`：安全启动未启用
- FIT 内含 atf-1/atf-2/atf-3/atf-4 + uboot + fdt，逐项 sha256 校验；`atf-1 0x40000000 (lzma @0x40200000)` 即 BL31 解压到 0x40200000，最终 `via ARM Trusted Firmware(0x40000000)` 说明**跳转经过 BL31，不是直接跳 U-Boot**
- `Total: 200.606/255.388 ms` 为 SPL 自计时

### 阶段 3：BL31（ATF，闭源 blob）
```
INFO:    Preloader serial: 0
NOTICE:  BL31: v2.12(release):v2.12.0-84-gbe86983f3:derrick.huang, fwver: v1.13
NOTICE:  BL31: Built : 11:56:29, Dec 10 2025
INFO:    SOC (0x52561126)
INFO:    soc warm boot, reset status: 0x0
INFO:    ARM GICv2 driver initialized
INFO:    idle_st=0x0, pd_st=0x0
INFO:    dfs DDR fsp_param[0].freq_mhz= 1332MHz
INFO:    dfs DDR fsp_param[1].freq_mhz= 324MHz
INFO:    dfs DDR fsp_param[2].freq_mhz= 630MHz
INFO:    dfs DDR fsp_param[3].freq_mhz= 780MHz
INFO:    Using opteed sec cpu_context!
INFO:    boot cpu mask: 1
INFO:    BL31: Initializing runtime services
WARNING: No OPTEE provided by BL2 boot loader, Booting device without OPTEE initialization. SMC`s destined for OPTEE will return SMC_UNK
ERROR:   Error initializing runtime service opteed_fast
INFO:    BL31: Preparing for EL3 exit to normal world
INFO:    Entry point address = 0x40200000
INFO:    SPSR = 0x3c9
```
要点：
- `fwver: v1.13` ↔ `rkbin/bin/rv11/rv1126b_bl31_v1.13.elf`（RKTRUST.ini `[BL31_OPTION] SEC=1`）
- `No OPTEE provided by BL2` + `Error initializing runtime service opteed_fast`：**BL32 未参与**（TRUST.ini `[BL32_OPTION] SEC=0`）。BL31 本身带 OP-TEE 支持，但 BL2(SPL) 没给它传 tee.bin，于是报这行 **ERROR —— 属正常配置产物，不是故障**（排障篇重点澄清）
- `soc warm boot, reset status: 0x0`：区分冷启动/热复位（复位键 vs 断电上电在此有别）
- `SPSR = 0x3c9`：EL2h，即 U-Boot 在 EL2 运行
- `Entry point address = 0x40200000` 与 SPL 的 `Jumping to U-Boot(0x40200000)` 完全一致

### 阶段 4：U-Boot proper（开源）
```
U-Boot next-dev-g4613569edb-250929 #zhangdexu (Sep 21 2026 - 03:22:45 +0000)

Model: Rockchip RV1126B Evaluation board
MPIDR: 0x0
PreSerial: 0, raw, 0x20810000
DRAM:  2 GiB
Sysmem: init
Relocation Offset: 7d95d000
Relocation fdt: bb7fa208 - bb7fece0, kfdt: 40308000 - 40309591
CR: M/C/I
Using default environment

DM: v2
mmc@21470000: 0, mmc@21d60000: 1
Best phase range 270-203 (27 len)
Successfully tuned phase to 57, used 1ms
Bootdev(atags): mmc 0
MMC0: HS200, 200Mhz
PartType: EFI
boot mode: normal
RESC: 'boot', blk@0x000140ed
resource: sha256+
FIT: no signed, no conf required
DTB: rk-kernel.dtb
HASH(ce): OK
I2c0 speed: 100000Hz
PMIC:  RK8013 (on=0x20, off=0x00, req_dvs: 0, act: high)
vdd_npu 950000 uV
vdd_logic 900000 uV
vdd_cpu init 950000 uV
use 0xbde00000 as drm logo base memory
Can't get crtc id, default set to id = 0
Could not find baseparameter partition
Model: Rockchip RV1126B NANO V10 Board
Rockchip UBOOT DRM driver version: v1.0.1
...(DRM/MIPI 初始化，800x1280p60)...
CLK: (uboot. arm: enter 0 KHz, init 0 KHz, kernel 0N/A)
  gpll 1188000 KHz ...
Net:   eth0: ethernet@21c70000
Hit key to stop autoboot('CTRL+C'):  0 
## Booting FIT Image at 0xb9ddb7c0 with size 0x0181da00
Fdt Ramdisk skip relocation
## Loading kernel from FIT Image at b9ddb7c0 ...
   Using 'conf' configuration
## Verified-boot: 0
   Trying 'kernel' kernel subimage
     Data Size:    16607240 Bytes = 15.8 MiB
     Load Address: 0x40200000 / Entry Point: 0x40200000
     Hash algo:    sha256
     Hash value:   dac349aa6d17df4004a2928833445c775582847fc579c6e121a9c40377fd2934
   Verifying Hash Integrity ... sha256+ OK
## Loading ramdisk from FIT Image ...
   Trying 'ramdisk' ramdisk subimage
     Data Size:    8600487 Bytes = 8.2 MiB
     Load Address: 0x4a200000
     Hash value:   69388c3a7f2062389f3c2f7cedefc1ab2b47982b20f1fa068e4becbd6a05cc0f
   Verifying Hash Integrity ... sha256+ OK
## Loading fdt from FIT Image ...
     Data Size:    76405 Bytes = 74.6 KiB
     Load Address: 0x48300000
     Hash value:   cee5395d86a8320d0d4e2ba4776311695271287004ddd48dff4e3fdf3f332d71
   Verifying Hash Integrity ... sha256+ OK
   Booting using the fdt blob at 0x48300000
   Loading Kernel Image from 0xb9deebc0 to 0x40200000 ... OK
   kernel loaded at 0x40200000, end = 0x411d6808
   Using Device Tree in place at 0000000048300000, end 0000000048315a74
## reserved-memory:
  drm-logo@0: addr=bde00000 size=17c000
Adding bank: 0x40200000 - 0xc0000000 (size: 0x7fe00000)
Total: 660.440/926.184 ms

Starting kernel ...
```
要点：
- **Model 打印了两次且不同**：先 `Rockchip RV1126B Evaluation board`（U-Boot 自带 DT），后 `Rockchip RV1126B NANO V10 Board`（载入 `rk-kernel.dtb` 后为显示初始化再读一次）——**以第二次为准**（与内核 `Machine model` 一致）
- `Using default environment`：**没有存 env 分区/环境变量是默认值**；改过 bootargs 会失效的话先看这行
- `PartType: EFI` + `RESC: 'boot', blk@0x000140ed`（resource 分区定位）
- `Could not find baseparameter partition`：无 baseparam 分区 → 开机 logo 用默认（非故障）
- `Hit key to stop autoboot('CTRL+C'):  0`：**这里是进 U-Boot 命令行的唯一时机**，需在 0~2 秒内按 Ctrl+C
- boot.img 为 FIT：kernel 15.8MiB（未压缩）、ramdisk 8.2MiB、fdt 74.6KiB，三者 sha256 全部 OK；`## Verified-boot: 0` 再次表明未签名
- `Total: 660.440/926.184 ms`：U-Boot 阶段耗时（含 DRM logo）
- 内核加载地址/入口 `0x40200000`，与 BL31 `Entry point` 一致；`Adding bank 0x40200000-0xc0000000` 即 2GB 内存映射

### 阶段 5：Kernel
```
[    0.928883] Booting Linux on physical CPU 0x0000000000 [0x410fd034]
[    0.932764] Machine model: Rockchip RV1126B NANO V10 Board
[    0.993947] Kernel command line: storagemedia=emmc androidboot.storagemedia=emmc androidboot.mode=normal  rw rootwait earlycon=uart8250,mmio32,0x20810000 console=ttyFIQ0 root=PARTUUID=614e0000-0000 rootfstype=ext4 snd_soc_core.prealloc_buffer_size_kbytes=16 coherent_pool=32K net.ifnames=0 androidboot.fwver=ddr-v1.09-6d04c3b809,bl31-v1.13,uboot-g4613569ed-09/21/2026
[    1.033162] Memory: 1978564K/2095104K available (9408K kernel code, 1434K rwdata, 3608K rodata, 1664K init, 450K bss, 67388K reserved, 49152K cma-reserved)
[    3.999618] EXT4-fs (mmcblk0p5): mounted filesystem with ordered data mode. Quota mode: disabled.
```
要点（**本文最有价值的一条**）：
- `androidboot.fwver=ddr-v1.09-6d04c3b809,bl31-v1.13,uboot-g4613569ed-09/21/2026` —— **内核命令行里带着实际运行的 DDR/BL31/U-Boot 版本**，由 U-Boot 拼装注入。验证"烧进去的是不是我以为的固件"不必再靠猜，进系统 `cat /proc/cmdline` 即可对账
- `console=ttyFIQ0`：**RV1126B 的调试串口是 ttyFIQ0（FIQ debugger），不是 ttyS2**；`earlycon=uart8250,mmio32,0x20810000` 给出物理基址
- `root=PARTUUID=614e0000-0000` ↔ parameter 文件 `uuid:rootfs=614e0000-0000-4b53-8000-1d28000054a9`；实际落在 `mmcblk0p5`（rootfs 为第 5 分区）
- `storagemedia=emmc`：与 SPL 从 MMC1 启动对应
- 内核起算时刻 0.928s，rootfs 挂载 3.999s，systemd 4.25s 起，`graphical.target` 4.77s 排队

### 阶段 6：Rootfs / systemd
```
[    4.256722] systemd[1]: systemd 255.4-1ubuntu8.17 running in system mode ...
[    4.770683] systemd[1]: Queued start job for default target graphical.target.
```
`[  OK  ] Started serial-getty@ttyFIQ0.service` → 登录提示符走 ttyFIQ0。

## 三、日志 ↔ SDK 文件对应表（文章核心表）

| 日志特征 | 对应 SDK 文件 / 配置 | 验证方式 |
|---|---|---|
| `DDR ... fwver: v1.09` | `rkbin/bin/rv11/rv1126b_ddr_1332MHz_v1.09.bin`（MINIALL.ini `FlashData`） | 版本号一致 |
| `U-Boot SPL next-dev-g4613569edb` | `u-boot/`（`--spl-new` 编译产物），非 rkbin 预制 spl（ini 里 `FlashBoot=rv1126b_spl_v1.05.bin` 是打包模板默认值） | 版本串 = `git describe` |
| `Trying fit image at 0x4000 sector` | `configs/parameter-rv1126b-emmc.txt`：`uboot` 分区 `0x00002000@0x00004000` | 0x4000 扇区 × 512B = 8MiB |
| `BL31 ... fwver: v1.13` | `rkbin/RKTRUST/RV1126BTRUST.ini` → `rv1126b_bl31_v1.13.elf`（`SEC=1`） | 版本文本 |
| `No OPTEE provided by BL2` | 同上 `[BL32_OPTION] SEC=0` | 配置项 |
| `U-Boot next-dev-g4613569edb` | `u-boot/`，defconfig `rv1126b-nano-b` | 版本串 |
| `DTB: rk-kernel.dtb` / `Booting using the fdt blob` | `kernel/arch/arm64/boot/dts/rockchip/rv1126b-nano.dtb` | 文件名 + `Machine model` |
| `root=PARTUUID=614e0000-0000` | `parameter-rv1126b-emmc.txt` `uuid:rootfs=614e0000-0000-...` | UUID 前两段 |
| boot.img 15.8MiB+8.2MiB+74.6KiB | `mk-fitimage.sh boot.img ... Image rv1126b-nano.dtb resource.img rootfs.cpio.gz` | FIT 子镜像清单 |

## 四、构建打包链路（make.sh 实际逻辑）

```
scripts/build-uboot.sh
  └─ u-boot/make.sh CROSS_COMPILE=... rv1126b-nano-b --spl-new
       ├─ pack_spl_image():  scripts/mk-spl.sh --ini RKBOOT/RV1126BMINIALL.ini --tpl <ddr.bin> --spl <u-boot-spl.bin>
       │                     → 生成 *_loader_v1.09.105.bin（= DDR bin + SPL）
       ├─ pack_trust_image(): rkbin/tools/atf --ini RKTRUST/RV1126BTRUST.ini（lzma，SEC=1 的 BL31 + SEC=0 的 BL32）
       └─ pack_fit_image():   mkimage -f u-boot.its -E u-boot.itb → uboot.img
                              u-boot.its 内含 atf-1..4 + uboot + fdt（故 SPL 日志能看到 6 个 sha256）
  └─ cp *_loader_v*.bin → output/MiniLoaderAll.bin；cp uboot.img → output/
```
`Linux_Pack_Firmware/` 侧把 MiniLoaderAll.bin 烧到固定扇区（非 GPT），uboot.img 烧到 uboot 分区（8MiB）。

## 五、时间轴（单次冷启动实测）

| 阶段 | 起点 | 耗时 |
|---|---|---|
| BootROM → DDR 训练 | 上电 | 串口无输出，无法计时 |
| SPL | DDR `out` 后 | `Total: 200.6/255.4 ms`（SPL 自计） |
| BL31 | 跳转后 | 毫秒级（日志仅十余行） |
| U-Boot | BL31 exit 后 | `Total: 660.4/926.2 ms`（含 DRM logo） |
| Kernel | `Starting kernel` 0.000s | rootfs 挂载 3.999s |
| systemd → graphical | 4.25s | graphical.target 4.77s 排队，登录提示符约 7s 内 |

## 六、可直接用于排障篇的"看似报错、实为正常"

| 日志 | 真实含义 |
|---|---|
| `spl: mmc init failed with error: -123` | MMC2 无卡（-ENOMEDIUM），随后转 MMC1，正常 |
| `WARNING: No OPTEE provided by BL2` / `ERROR: Error initializing runtime service opteed_fast` | BL32 SEC=0，未启用 TEE，正常 |
| `Could not find baseparameter partition` | 无 baseparam 分区，logo 用默认，正常 |
| `Using default environment` | 未保存过 U-Boot env，正常 |
| `fiq_debugger ... IRQ fiq not found` | FIQ debugger 用轮询/其它 IRQ 路径，正常 |
| `dw-mipi-dsi ... failed to find panel or bridge: -517` | -EPROBE_DEFER，panel 后到，最终成功 |
| `gc2093 i2c read failed` | 摄像头未接/未供电，与启动无关 |
| `plat_soc:E]...` | 厂商平台驱动（hcc/pm_svc/wlan）自身日志通道，非内核错误 |

## 七、待办

- [ ] 关掉串口抓取任务（已停，日志存 `.workbuddy/bootlogs/boot_20261111_095715_6.log`，82KB，1209 行）
- [ ] 排障篇需要的故障场景：DDR bin 不匹配、uboot 分区破坏、DTB 不配套、boot.img 损坏，逐项构造并抓日志（恢复手段：Maskrom + upgrade_tool，板上已有 USB DFW VID 3277）
- [ ] 如需要，补一次"插入 SD 卡启动"对照（验证 MMC2 优先）
