# RV1126B 启动链路（二）：排障型 — 素材笔记

## 目标

"串口日志现象 → 卡死级判定 → 原因方向" 排障流程 + 可对照特征表。
所有特征条目以第（一）篇抓到的正常日志为基准，再逐项构造故障取异常日志。

## 实验环境（2026-11-11 实测）

- 板卡：EASY-EAI-NANO-TB（RV1126B），Ubuntu 24.04，kernel 6.1.141
- 串口：COM6 @1500000 8N1
- 登录：root，串口 shell 已登录；SSH 需手动 `systemctl start ssh`
- 网络：eth0 DHCP（IP 会变，本次 192.168.103.165 → .166）
- 备份：`D:\eaibak\nano-tb-head272m-20261111.img`（eMMC 前 272MiB，含 GPT/idbloader/uboot/boot/recovery）
  - sha256 `03c5dfa6390deb37aa0e0c2482f8b736bda8a69c4a55f4c714dffe857866f6a3`
  - boot 分区首 1MiB 单独提取：`boot-part-first1m.bin`（FIT magic d00dfeed）

## eMMC 分区实况（`part list mmc 0`，LBA 单位）

| 分区 | 起始 LBA | 范围 | 大小 | 内容 |
|---|---|---|---|---|
| （无分区） | 0x40 | 32KiB 起 | ~ | idbloader（DDR init + SPL，非分区） |
| p1 uboot | 0x4000 | 8–12MiB | 4MiB | **A/B 双槽 uboot.img**：A=0x4000、B=0x5000（偏移 2MiB） |
| p2 misc | 0x6000 | 12–16MiB | 4MiB | BCB |
| p3 boot | 0x8000 | 16–144MiB | 128MiB | **RAW FIT**（无文件系统，`mount` 会报 exFAT/NTFS 错误） |
| p4 recovery | 0x48000 | 144–272MiB | 128MiB | 实测全 0，未使用 |
| p5 rootfs | 0x88000 | 272MiB– | 58G | ext4，PARTUUID=614e0000-0000 |

- `RESC: 'boot', blk@0x000140ed`（82157 扇区 ≈ 40.1MiB）→ resource 位于 p3 内偏移
- U-Boot 环境：`bootcmd=boot_fit;boot_android ${devtype} ${devnum};`，`bootdelay=0`

## 实测结论 1：bootdelay=0 仍能中断 autoboot

- 串口打印 `Hit key to stop autoboot('CTRL+C'):  0  0` 后仍进入 `=>`
- 方法：reboot 后 0.5s 起持续注入 0x03，持续 6s（`serial_boot.py --keys ctrl-c`）
- 结论：RK U-Boot 的 abortboot 检测与 bootdelay 值无关，**卡在内核之前的故障都有 U-Boot 命令行可救**

## 实测结论 2：setenv bootargs 改 `root=` 无效

- U-Boot 下 `setenv bootargs '... root=PARTUUID=00000000-0000 ...'` → `printenv` 显示已改
- `boot` 后 kernel 实际 cmdline 仍为 `root=PARTUUID=614e0000-0000 ... rw rootfstype=ext4`
- 原因：`boot_fit` 按分区表重新生成 root/rootfstype 并追加，环境变量被覆盖
- 教训：**改 kernel 参数不能靠 U-Boot 环境变量**，得改 boot 分区里的 FIT/dtb

## 实测结论 3：boot 分区（p3）FIT 头损坏 → U-Boot 层报错

构造：系统内 `dd if=/dev/zero of=/dev/mmcblk0p3 bs=1M count=1`

日志（`log-bad-boot-partition.log`）：

```
boot mode: normal
Failed to load DTB, ret=-19          ← ENODEV，读不到 FIT 里的 dtb
No valid DTB, ret=-22
Failed to get kernel dtb, ret=-22
Model: Rockchip RV1126B Evaluation board    ← 退化为默认 model（正常应 NANO V10 Board）
...
Net:   No ethernet found.            ← 网卡也没初始化（dtb 缺失连带）
Hit key to stop autoboot('CTRL+C'):  0
## Booting FIT Image FIT: No fit blob
FIT: No FIT image
Unknown command 'boot_android' - try 'help'
=> 
```

- 判定：U-Boot 起来了但读不到 kernel ⇒ boot 分区/FIT 层
- 副产物：`Failed to load DTB` 时 Model 打印成 Evaluation board，可作为**快速判据**
- 注意：此状态下 **无网络**，tftp 救援不可用，只能 USB（ums/rockusb）或 Maskrom

## 实测结论 4：uboot 分区是 A/B 双槽，单槽坏会自动回退

构造：U-Boot 下 `mw.b 0x50000000 0 0x1000; mmc write 0x50000000 0x4000 0x8`（清 A 槽 FIT 头）

日志（`log-uboot-slot-a-bad.log`）：

```
SPL: A/B-slot: _a, successful: 0, tries-remain: 7
Trying fit image at 0x4000 sector
Not fit magic                        ← A 槽坏了
Trying fit image at 0x5000 sector    ← 自动回退 B 槽
## Checking atf-1 ... OK
Jumping to U-Boot(0x40200000)
```

- A=0x4000 sector，B=0x5000 sector（偏移 0x1000 扇区 = 2MiB），uboot.img 4MiB 装两份
- 结论：**单槽损坏不影响启动**，看到 `Not fit magic` 后紧跟 `Trying fit image at 0x5000` 就是回退

## 实测结论 5：A/B 双槽都坏 → SPL 层彻底失败

日志（`log-uboot-both-slots-bad.log`）：

```
No bootable slots found, use lastboot.
Trying fit image at 0x4000 sector
Not fit magic
Trying fit image at 0x5000 sector
Not fit magic
A/B: no bootable slot
（以上整套重试一次）
SPL: failed to boot from all boot devices
### ERROR ### Please RESET the board ###
# Reset the board to bootrom #
```

- 判定：DDR 正常（前面有完整 DDR 训练日志）⇒ idbloader 好的，问题在 uboot 分区
- SPL 自己跳回 BootROM，之后只能 Maskrom / 烧录恢复

## 实测结论 6：ums 可用（U-Boot 把 eMMC 暴露成 PC 磁盘）

- `ums 0 mmc 0` 后串口持续输出 `/ - \ |` 旋转符 = 正在等 USB 主机接入
- Ctrl+C 可退出：`CTRL+C - Operation aborted`
- 用途：boot 分区坏但 U-Boot 还活时，可把 eMMC 挂到 PC 直接 dd 写回，无需 Maskrom

## 实测结论 7：idbloader 被清零 → 完全无输出

构造：系统内 `dd if=/dev/zero of=/dev/mmcblk0 bs=1K seek=32 count=2048 conv=fsync`
（32KiB 处原为 `RKNS` 魔数 = idbloader 头，前面 0~17KiB 是 GPT 主表，不能碰）

日志（`log-idbloader-erased.log`）：`reboot: Restarting system` 之后 **50 秒零输出**
—— 无 DDR banner、无 SPL、无 U-Boot，串口完全静默。

- 判定：连 `DDR Version` 都没有 ⇒ BootROM 之后第一级就断了 ⇒ idbloader / 供电 / 波特率
- 对照：正常启动上电 2 秒内必出 `DDR 6d04c3b809 ... fwver: v1.09`
- 恢复：只能 Maskrom 烧 MiniLoaderAll.bin（地址 0x40）

## 实测结论 8：烧错版本的 loader 会让 Maskrom 下载中途掉线（重要教训）

现象：RKDevTool「下载Boot失败」，日志 `DeviceIoControl failed, Total(77826), Sended(61440), err(31)`
—— 固定传到 61440 字节、设备从 USB 消失，5 次全同。

- 错误定位：err(31)=ERROR_GEN_FAILURE，USB 设备消失 = loader 内 DDR init 执行时芯片跑挂
- 原因：**不是加密**（Secure Boot 校验发生在 loader 完整接收之后，不会中途掉线）
  而是 SDK `output/` 新编的 MiniLoaderAll.bin（571840B）与板上厂商固件（rockdev 版 453056B，差 118KB）
  的 DDR bin 版本不一致，DDR 参数与板卡不匹配 → DDR init 崩溃
- 证据：三件套 SHA256 全部不同；厂商 rockdev 有 `.bak`/`boot-超频.img`（厂商定制痕迹）
- **规范：恢复烧录一律用厂商固件包 rockdev/ 目录的文件，不要用 SDK output 直接烧量产板**

## Maskrom 恢复流程（已验证）

1. 板卡断电 → 按住 MASKROM 键 → 上电（或 SPL 失败自动 `# Reset the board to bootrom #`）
2. Windows 枚举 `VID_2207 PID_110F`（RV1126B Maskrom），RKDevTool 显示 MASKROM 设备
3. 「下载镜像」页：MiniLoaderAll.bin → 0x40（必烧）；uboot.img → 0x00004000；boot.img → 0x00008000（按需）
4. 权威恢复文件：`D:\eaibak\vendor-rockdev\`（= 厂商 rockdev/ 目录）

## 串口工具踩坑（工具已修）

1. 整行写入会丢字符（`ums 0 mmc 0` 被截成 `s 0 mmc 0`）→ 必须逐字符发，间隔 2ms
2. CH340 积压数 KB 未读数据（U-Boot `help` 长输出），单轮 drain 清不干净 → 需多轮读到静默
3. 串口标记必须带随机 nonce，否则会被历史残留里的旧标记命中

## 待办

- [x] 第（一）篇正常基线日志
- [x] boot 分区坏 / uboot 单槽 / 双槽坏 / idbloader 清零 四组异常日志
- [x] Maskrom 烧录恢复流程实测（用户操作，烧厂商初始固件成功）
- [x] idbloader 清零后的板卡恢复（用户 Maskrom 烧厂商 MiniLoaderAll.bin @0x40，重启后五级链路完整，`log-recovered-normal.log`）
- [x] 初稿 article.md 完成（约 1300 字，4 代码块，判定表 3 行）
