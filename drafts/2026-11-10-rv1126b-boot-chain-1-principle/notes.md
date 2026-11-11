# RV1126B 启动链路（一）：原理型 — 素材笔记

## SDK 静态摸底（mjy-jammy:~/data/rv1126b/ubuntu，2026-11-10 实录）

- 构建系统：`build.sh`（自定义），`.config -> configs/easy-eai-nano-tb_rockit-2404-cfg.sh`
  （注意：gstreamer-2204 与 rockit-2404 两个 nano-tb 配置，写文时确认以哪个为准）
- 内核 6.1.141，交叉编译 gcc-arm-10.3-2021.07
- U-Boot 目标 `rv1126b-nano-b`，构建参数 `--spl-new`（SPL 流程）
- Kernel DTS：`rv1126b-nano`；KERNEL_FMT=FIT（boot.img 为 FIT 镜像）

## 五级链路组件位置（文章骨架）

| 级 | 组件 | SDK 位置 | 开源性 |
|---|---|---|---|
| 0 | BootROM | 芯片内固化，SDK 中无 | 闭源，只讲职责 |
| 1 | DDR init | `rkbin/bin/rv11/rv1126b_ddr_1332MHz_v1.09.bin`（MINIALL.ini 实际引用 v1.09；bin 目录另有 v1.10/eyescan 等变体） | 闭源 blob |
| 2 | SPL | u-boot 构建 `spl/u-boot-spl.bin`（ini 中为 rv1126b_spl_v1.05.bin）；`make.sh --spl-new` 打包 idbloader（FlashData=DDR, FlashBoot=SPL） | 开源 |
| 3 | U-Boot proper | `u-boot/configs/rv1126b-nano-b_defconfig`；产物 uboot.img（FIT）；trust.img 由 `RKTRUST/RV1126BTRUST.ini` 组合：BL31=rv1126b_bl31_v1.13.elf，BL32=rv1126b_bl32_v1.04.bin（SEC=0，TEE 是否参与待板端日志确认） | U-Boot 开源；BL31/BL32 闭源 |
| 4 | Kernel | `kernel/`，DTS `rv1126b-nano`，boot.img=FIT(Image+DTB+resource+rootfs.cpio.gz)，mk-fitimage.sh | 开源 |
| 5 | Rootfs | Ubuntu jammy（non-desktop 包列表），rootfs.img | 开源 |

- MINIALL.ini 里 CHIP_NAME=RV110F —— RV1126B 内部代号，BootROM 阶段日志/工具会见到
- 分区表 `configs/parameter-rv1126b-emmc.txt`（GPT）：uboot@0x4000(4MB) misc boot(128MB) recovery rootfs(grow)；
  idbloader 不在 GPT 分区内（固定扇区，烧写工具负责）——待确认具体偏移（常规 0x40）
- 分区单位：扇区 512B。uboot 分区起 0x4000 扇区=8MB 处

## 待验证（板端日志到位后）

- [ ] BootROM 阶段是否有可见输出（通常无，DDR Version 才是第一段可见日志）
- [ ] DDR init 完整打印（版本/频率/训练结果）
- [ ] SPL 打印与加载 uboot.img 的方式
- [ ] BL31/BL32 是否出现 NOTICE/OP-TEE 打印（确认 TEE 是否启用）
- [ ] U-Boot 版本行、FIT 加载 boot.img 的输出
- [ ] Kernel "Linux version" 与 dmesg 起始
- [ ] systemd/login 到达时间，各阶段耗时

## 串口抓取

- 工具：`~/serial/serial_capture.py`（pyserial 3.5，默认 1500000 波特率，自动按级标注命中）
- 用法：`sudo python3 ~/serial/serial_capture.py /dev/ttyUSB0`，上电前启动，抓到登录提示符后 Ctrl+C
