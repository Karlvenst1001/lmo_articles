---
post_id: 712
title: "板卡启动排障：串口日志定位卡死级"
date: 2026-11-11
updated: 2026-12-08
product: "EASY-EAI-Nano-TB"
labels: [文件系统, EMMC/SD-CARD/FLASH, UBOOT, 底层开发]
status: published
views: 13
likes: 0
images: 12
source: https://developer.easy-eai.com/othersInfo/410
url: https://developer.easy-eai.com/blog-content/712
---

# 板卡启动排障：串口日志定位卡死级
### 背景

上一篇理清了 RV1126B 的五级启动链路：BootROM → idbloader（DDR+SPL）→ U-Boot → Kernel → Rootfs。板子启动不了时，第一件事不是怀疑固件坏了，而是看串口**最后一行输出**停在哪一级。本文所有现象均在 EASY-EAI-Nano-TB（Ubuntu 24.04，串口 1500000 8N1）上人为构造并实测，故障构造前先 `dd` 备份了 eMMC 前 272MiB。

![eMMC_引导区布局](images/eMMC_引导区布局_20261116175836.png)

### 一、判定表

| 串口最后输出 | 卡死级 | 排查方向 |
|---|---|---|
| 完全无输出（连 DDR 版本都没有） | idbloader | loader 损坏 / 供电 / 波特率 |
| `Not fit magic` ×N 后停 | SPL | uboot 分区 |
| `Failed to load DTB` / `FIT: No fit blob` | U-Boot | boot 分区 FIT |

![卡死级判定流程](images/卡死级判定流程_20261116175630.png)

### 二、完全无输出：idbloader 层

正常上电 2 秒内必出 `DDR 6d04c3b809 ... fwver: v1.09`。把 eMMC 32KiB 处的 idbloader（`RKNS` 魔数）清零 2MiB 后重启，串口 50 秒零输出——`reboot: Restarting system` 之后什么都没有。连 DDR banner 都没有，说明 BootROM 之后第一级就断了，只能走 Maskrom 烧录恢复。若确认 loader 没动过，先查供电和波特率。

### 三、SPL 后停：uboot 分区（注意 A/B 双槽）

uboot 分区只有 4MiB，但里面装了 **A/B 两份** U-Boot（A 在 0x4000 扇区、B 在 0x5000 扇区）。只清掉 A 槽后：

```
Trying fit image at 0x4000 sector
Not fit magic                      ← A 槽校验失败
Trying fit image at 0x5000 sector  ← 自动回退 B 槽
Jumping to U-Boot(0x40200000)
```

启动完全正常。所以**看到一条 `Not fit magic` 不等于板子坏了，**两个槽都清掉才是真故障：

```
A/B: no bootable slot
SPL: failed to boot from all boot devices
### ERROR ### Please RESET the board ###
# Reset the board to bootrom #
```

SPL 自己跳回 BootROM 等烧录。此时前面的 DDR 日志是完整的，可确认 idbloader 没问题。

### 四、U-Boot 停：boot 分区 FIT 损坏

boot 分区是 RAW FIT（无文件系统）。清掉首 1MiB 后 U-Boot 能起来，但读不到内核：

```
Failed to load DTB, ret=-19
Model: Rockchip RV1126B Evaluation board
Net:   No ethernet found.
## Booting FIT Image FIT: No fit blob
=>
```

两个快速判据：`Model:` 退化成 **Evaluation board**（正常是 NANO V10 Board）；`No ethernet found`——网卡随 dtb 一起没了，**此时 tftp 救援不可用**，只能走 USB。

### 五、两个免烧录自救通道

**① `bootdelay=0` 也能拦。** 板卡的 `bootdelay` 是 0，reboot 后从串口持续按 Ctrl+C 依然能进 U-Boot 命令行，autoboot 第 0 秒就被打断：

```
Hit key to stop autoboot('CTRL+C'):  0
=>
```

RK 的检测逻辑与 bootdelay 值无关，卡在内核之前的故障，都有命令行可救。

**② `ums 0 mmc 0`。** 在 U-Boot 命令行执行后，串口出现 `/ - \ |` 旋转符表示在等 USB 主机；用 USB 线连 PC，eMMC 直接变成一块磁盘，可从 PC 侧 `dd` 写回损坏的分区，全程不用 Maskrom，Ctrl+C 退出。

```
=> ums 0 mmc 0
UMS: LUN 0, dev 0, hwpart 0, sector 0x0, count 0x747c000
```

一个反面实测：在 U-Boot 里 `setenv bootargs` 改 `root=` 是**无效**的——RK 的 `boot_fit` 会按分区表重新生成并覆盖。想改内核参数得动 boot 分区，不是改环境变量。

### 六、一个烧录翻车案例

Maskrom 恢复时烧了 SDK 新编译的 `MiniLoaderAll.bin`，RKDevTool 报“下载Boot失败”，日志固定卡在 `Sended(61440), err(31)`，五次全同。这不是加密——Secure Boot 校验发生在 loader 完整接收之后，不会传到一半掉线。真因是 SDK 与厂商固件包的 **DDR bin 版本不一致**（两者相差 118KB），loader 里的 DDR 初始化一执行芯片就挂，USB 随之消失。**恢复烧录一律用厂商固件包 `rockdev/` 目录的文件**，不要拿 SDK `output/` 直接烧量产板。

### 七、附录：拿到日志别上下滑，三步定位

先分清日志的两个来源：板卡还能进系统时，所有日志都在 `/var/log` 下 —— rsyslog 负责分类生成，`syslog` 存全量，`kern.log`、`auth.log` 等各管一摊；`syslog.1`、`*.2.gz` 这些则是 logrotate 每日轮替的产物（由 cron 调用），不是 rsyslog 写的，分类和轮转的细节见社区文章[《系统日志管理介绍》](https://developer.easy-eai.com/blog-content/297)。板卡起不来时，唯一线索才是串口，把输出存成文件再定位。两个来源用同一套思路 —— “限范围 → 过滤 → 上下文”，代替逐段滚动。

**板卡侧和 PC 侧的分工，先说清楚再动手**：DDR、SPL、U-Boot 三个阶段都发生在内核起来**之前**，板上任何文件里都不会有它们的输出——只有串口这一条线能看到。所以涉及启动链路的命令全部在 **PC 侧**执行，`boot.log` 是串口抓取的产物，板上没有、也不会有。

#### 1. 把串口输出抓成文件

有两种抓取方法：

##### （1）板卡串口连接 Windows

通过 MobaXterm ：Session -> Serial ，选 COM 口 （设备管理器，如 COM6）、波特率 1500000，在 Advanced settings 里把 Session logging 勾选上，并选择 Printable output 并指定保存路径。

![串口日志截图](images/19_20261118145454.png)

Session 配置完成后，去配置 Settings 设置：Settings -> Terminal，把 Log terminal output to the following directory 勾选上，并设置 log 文件命名与保存路径，Log type 选 Printable output。

Log type 选项卡中三个选项的区别：

- printable output：正常的日志导出

- output all session：类似第一个，不会可能出现字符编码问题

- printable output with timestamps：每一行日志都带上时间戳

![串口日志截图](images/13_20261118144543.png)

![串口日志截图](images/14_20261118144553.png)

上面配置都完成后，重新打开串口的 Session ，即可在对应目录得到日志 log。

![串口日志截图](images/12_20261118150909.png)

##### （2）板卡串口连接虚拟 Linux 主机

这里使用默认官方推荐的 VMware 软件，搭配 Ubuntu 系统来举例说明。打开虚拟机 -> 可移动设备 -> 串口名称 -> 连接，然后执行下列命令即可：

```
sudo picocom -b 1500000 /dev/ttyUSB0 | tee boot.log
```

![串口日志截图](images/17_20261118151033.png)

看到 Terminal ready ，直接 reset 开发板，即可看到串口日志刷新，并会在当前目录下生成 boot.log 日志文件。

![串口日志截图](images/16_20261118151539.png)

若有需要，可通过该 Terminal 直接进行串口调试，若想退出 Ctrl + A 后 Ctrl + X 即可退出。

![串口日志截图](images/18_20261118151039.png)

注意：若出现找不到 /dev/ttyUSB0 的报错，按以下步骤做：

查看是否有 'brltty' sets config #1 这一行：

```
sudo dmesg -w
```

![串口日志截图](images/15_20261118151013.png)

brltty 是盲文设备，若不需要，直接删除是最直接的解决办法：

```
sudo apt remove brltty -y
```

删除后重新执行 picocom 命令即可。

#### 2. 日志快速定位

以下 1~4 在**日志文件所在的那台机器**上执行（Windows 抓的就开 Git Bash/WSL，Linux 抓的就在 Linux，对象都是抓出来的 `boot.log`）

（1） 阶段索引：每级引导从第几行开始

```
grep -anE '^(DDR|U-Boot |NOTICE:  BL31|Starting kernel)' boot.log
```

![串口日志截图](images/20_20261118154850.png)

（2）按起止关键字只截取某一级（比按行号稳妥）

```
sed -n '/U-Boot SPL/,/Starting kernel/p' boot.log    # 下图只是节选部分
```

![串口日志截图](images/21_20261118154856.png)

（3）段内过滤异常，再带上下文细看

```
sed -n '/U-Boot SPL/,/Starting kernel/p' boot.log | grep -aniE 'magic|fail|-1[0-9]{2}'
grep -a -A8 'no bootable slot' boot.log
```

（4）手上有正常基线时，diff 是效率最高的一招，相当于交叉验证

```
diff -u ok.log bad.log | less -R
```

### 八、总结

- 排障入口是串口最后一行日志，对照判定表倒推卡死级，先别急着重烧。

- 动手前先备份：`dd if=/dev/mmcblk0 bs=1M count=272` 一条命令保住 GPT 到 recovery 的全部引导区。

- uboot 分区有 A/B 冗余，单槽报错可不管；boot 分区坏优先试 `ums` 自救，省一次烧录。

- 烧录文件认准厂商 rockdev 版本。

排障的全部思路，就是把"板子坏了"缩小成"哪一级坏了"：完全无输出查 idbloader，`Not fit magic` 查 uboot 分区，`No fit blob` 查 boot 分区。多数情况其实不用烧录——单槽报错是冗余在干活，boot 分区坏还能用 `ums` 从 PC 侧写回。真走到 Maskrom 那一步时，记住两件事：先有备份，再认准厂商 rockdev 版本的文件，就不会越救越坏。
