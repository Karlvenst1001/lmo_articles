---
post_id: null
title: "RV1126B 启动排障：串口日志定位卡死级"
date: 2026-11-11
updated: 2026-11-18
planned: 2026-12
product: "EASY-EAI-Nano-TB"
labels: [底层开发, 硬件, 配置兼容]
status: draft
source: null
---

# RV1126B 启动排障：串口日志定位卡死级

### 一、背景

上一篇理清了 RV1126B 的五级启动链路：BootROM → idbloader（DDR+SPL）→ U-Boot → Kernel → Rootfs。板子启动不了时，第一件事不是怀疑固件坏了，而是看串口**最后一行输出**停在哪一级。本文所有现象均在 EASY-EAI-Nano-TB（Ubuntu 24.04，串口 1500000 8N1）上人为构造并实测，故障构造前先 `dd` 备份了 eMMC 前 272MiB。

![eMMC 引导区布局：备份 272MiB 覆盖的范围](images/02-emmc-layout.svg)

### 二、判定表

| 串口最后输出                                    | 卡死级       | 排查方向                 |
| ----------------------------------------- | --------- | -------------------- |
| 完全无输出（连 DDR 版本都没有）                        | idbloader | loader 损坏 / 供电 / 波特率 |
| `Not fit magic` ×N 后停                     | SPL       | uboot 分区             |
| `Failed to load DTB` / `FIT: No fit blob` | U-Boot    | boot 分区 FIT          |

![卡死级判定流程：从串口最后输出到排查方向](images/01-verdict-tree.svg)

### 三、完全无输出：idbloader 层

正常上电 2 秒内必出 `DDR 6d04c3b809 ... fwver: v1.09`。把 eMMC 32KiB 处的 idbloader（`RKNS` 魔数）清零 2MiB 后重启，串口 50 秒零输出——`reboot: Restarting system` 之后什么都没有。连 DDR banner 都没有，说明 BootROM 之后第一级就断了，只能走 Maskrom 烧录恢复。若确认 loader 没动过，先查供电和波特率。

### 四、SPL 后停：uboot 分区（注意 A/B 双槽）

uboot 分区只有 4MiB，但里面装了 **A/B 两份** U-Boot（A 在 0x4000 扇区、B 在 0x5000 扇区）。只清掉 A 槽后：

```
Trying fit image at 0x4000 sector
Not fit magic                      ← A 槽校验失败
Trying fit image at 0x5000 sector  ← 自动回退 B 槽
Jumping to U-Boot(0x40200000)
```

启动完全正常。所以**看到一条 `Not fit magic` 不等于板子坏了**，那是冗余在干活。两个槽都清掉才是真故障：

```
A/B: no bootable slot
SPL: failed to boot from all boot devices
### ERROR ### Please RESET the board ###
# Reset the board to bootrom #
```

SPL 自己跳回 BootROM 等烧录。此时前面的 DDR 日志是完整的，可确认 idbloader 没问题。

### 五、U-Boot 停：boot 分区 FIT 损坏

boot 分区是 RAW FIT（无文件系统）。清掉首 1MiB 后 U-Boot 能起来，但读不到内核：

```
Failed to load DTB, ret=-19
Model: Rockchip RV1126B Evaluation board
Net:   No ethernet found.
## Booting FIT Image FIT: No fit blob
=>
```

两个快速判据：`Model:` 退化成 **Evaluation board**（正常是 NANO V10 Board）；`No ethernet found`——网卡随 dtb 一起没了，**此时 tftp 救援不可用**，只能走 USB。

### 六、三个自救通道（逐条实测复现）

**① `bootdelay=0` 也能拦。** 这块板 `bootdelay` 是 0，reboot 后从串口持续按 Ctrl+C，autoboot 第 0 秒就被打断：

```
Hit key to stop autoboot('CTRL+C'):  0
=>
```

RK 的检测逻辑与 bootdelay 值无关。卡在内核之前的故障，都有命令行可救。

**② `ums 0 mmc 0`：eMMC 变成 PC 的一块磁盘。** 先把 boot 分区首 1MiB 清零复现故障。这里有个必须知道的坑：**U-Boot 命令行数字默认按十六进制解析**——`mmc erase 32768 2048` 里的 32768 被当成 0x32768（约 101MiB 处），擦到了别的地方；扇区号要换算成 hex 再敲，本例正确写法是 `mmc erase 8000 800`。复位后 U-Boot 停在 `=>`（现象同上一节），执行：

```
=> ums 0 mmc 0
UMS: LUN 0, dev 0, hwpart 0, sector 0x0, count 0x747c000
```

串口出现 `/ - \ |` 旋转符表示在等 USB 主机。USB 线把板卡 OTG 口连 PC 后，eMMC 整盘枚举成一块 58.2GiB 的裸磁盘（Windows 下是 "Linux UMS disk 0"/PhysicalDrive，Linux 下是 /dev/sdX），从 PC 侧把备份写回 16MiB 偏移即完成修复，全程不用 Maskrom，Ctrl+C 退出。注意：Windows 直写 PhysicalDrive 需要管理员权限的终端，普通 PowerShell 会被拒绝。

**③ U-Boot 活着就能进 Loader 模式，不用按 Maskrom 键。** `=>` 里执行 `rockusb 0 mmc 0`，芯片直接进下载模式，RKDevTool 显示「发现一个LOADER设备」——比 Maskrom 少了按键操作。本次实测就是走这条路恢复的：只烧厂商 `boot.img`（地址 0x8000），复位后完整启动链恢复，`Model:` 回到 NANO V10 Board，boot 分区 16MiB 处 FIT 魔数 `d00dfeed` 验证通过。

一个反面实测：在 U-Boot 里 `setenv bootargs` 改 `root=` 是**无效**的——RK 的 `boot_fit` 会按分区表重新生成并覆盖。想改内核参数得动 boot 分区，不是改环境变量。

### 七、一个烧录翻车案例

Maskrom 恢复时烧了 SDK 新编译的 `MiniLoaderAll.bin`，RKDevTool 报"下载Boot失败"，日志固定卡在 `Sended(61440), err(31)`，五次全同。这不是加密——Secure Boot 校验发生在 loader 完整接收之后，不会传到一半掉线。真因是 SDK 与厂商固件包的 **DDR bin 版本不一致**（两者相差 118KB），loader 里的 DDR 初始化一执行芯片就挂，USB 随之消失。**恢复烧录一律用厂商固件包 `rockdev/` 目录的文件**，不要拿 SDK `output/` 直接烧量产板。

### 八、附录：拿到日志别上下滑，三步定位

先分清日志的两个来源：板卡还能进系统时，所有日志都在 `/var/log` 下——rsyslog 负责分类生成，`syslog` 存全量，`kern.log`、`auth.log` 等各管一摊；`syslog.1`、`*.2.gz` 这些则是 logrotate 每日轮替的产物（由 cron 调用），不是 rsyslog 写的，分类和轮转的细节见社区文章《系统日志管理介绍》（developer.easy-eai.com/blog-content/297）。板卡起不来时，唯一线索才是串口。两个来源用同一套思路——"限范围 → 过滤 → 上下文"，代替逐段滚动：

**板卡侧和 PC 侧的分工，先说清楚再动手**：DDR、SPL、U-Boot 三个阶段都发生在内核起来**之前**，板上任何文件里都不会有它们的输出——只有串口这一条线能看到。所以涉及启动链路的命令全部在 **PC 侧**执行，`boot.log` 是串口抓取的产物，板上没有、也不会有：

```bash
# 第 0 步：把串口输出抓成文件。在哪台机器执行？——USB 转串口线插在哪台机器，就在哪台做
# ── 接法一：串口线插 Windows（本板常见接法）──
#   MobaXterm：Session → Serial，选 COM 口（设备管理器里看，如 COM6）、波特率 1500000，
#   在 Advanced settings 里把 Session logging 勾选为 Print to file 并指定保存路径；
#   复位板卡跑完一轮启动，日志文件就存好了（后续命令在 Git Bash 里对它执行）
# ── 接法二：串口线插 Linux 主机（或 VMware Ubuntu 已透传 USB 串口设备）──
picocom -b 1500000 /dev/ttyUSB0 | tee boot.log    # 复位板卡跑完整一轮，Ctrl+A 再按 X 退出
```

以下 1~4 在**日志文件所在的那台机器**上执行（Windows 抓的就开 Git Bash/WSL，Linux 抓的就在 Linux，对象都是抓出来的 `boot.log`）：

```bash
# 1. 阶段索引：每级引导从第几行开始
grep -anE '^(DDR|U-Boot |NOTICE:  BL31|Starting kernel)' boot.log
# 2. 按起止关键字只截取某一级（比按行号稳妥）
sed -n '/U-Boot SPL/,/Starting kernel/p' boot.log
# 3. 段内过滤异常，再带上下文细看
sed -n '/U-Boot SPL/,/Starting kernel/p' boot.log | grep -aniE 'magic|fail|-1[0-9]{2}'
grep -a -A8 'no bootable slot' boot.log
# 4. 手上有正常基线时，diff 是效率最高的一招（ok.log/bad.log = 正常与故障两次抓取的文件名）
diff -u ok.log bad.log | less -R
```

板卡能进系统时，同一套命令直接在**板上**对着 `/var/log` 里的文件用，不必抓串口：

```bash
lgc "usb" /var/log/kern.log             # 内核分组（USB 枚举、dwc3 报错在这）
grep -ac "usbdevice" /var/log/syslog    # 全量系统日志先数一遍，再决定细看哪段
zgrep -a "systemd" /var/log/syslog.2.gz # 轮替出的压缩包用 zgrep
```

几个关键参数：`-n` 给行号，`-E` 才支持"或"条件，`-C3` 显示匹配行前后 3 行，`--color=always` 让颜色在管道后保留、再交给 `less -R` 渲染。串口日志还有三个特有的坑：抓取常带 NUL 字节，grep 必须加 `-a`，否则只回一句 `Binary file matches`；Windows 抓取是 CRLF 行尾，匹配不上先 `tr -d '\r'`；关键词含 `-123`、`[  OK  ]` 这类正则元字符时改用 `grep -F`。

我把这套动作整理成四个函数，粘贴进 `~/.bashrc` 就能用：

```bash
lg()   { grep -an -i --color=always -E "$1" "$2" | less -R; }      # 关键词+行号+高亮+分页
lgc()  { grep -an -i -C 3 --color=always -E "$1" "$2" | less -R; } # 带前后 3 行上下文
seg()  { sed -n "/$1/,/$2/p" "$3"; }                               # 按起止关键字截段
phase(){ grep -anE '^(DDR|U-Boot |NOTICE:  BL31|Starting kernel)' "$1"; }  # 阶段索引
```

用起来就是：PC 上 `phase boot.log` 先拿各级行号，`lgc "magic" boot.log` 直接看 A/B 槽回退过程；板上则 `lgc "usb" /var/log/kern.log` 查内核报错——多数排障不再需要滚动阅读。

### 九、总结

- 排障入口是串口最后一行日志，对照判定表倒推卡死级，先别急着重烧。
- 动手前先备份：`dd if=/dev/mmcblk0 bs=1M count=272` 一条命令保住 GPT 到 recovery 的全部引导区。
- uboot 分区有 A/B 冗余，单槽报错可不管；boot 分区坏优先试 `ums` 写回，写不了就用 `rockusb` 进 Loader 模式重烧，都不用按 Maskrom 键。
- 烧录文件认准厂商 rockdev 版本。

### 十、结语

排障的全部思路，就是把"板子坏了"缩小成"哪一级坏了"：完全无输出查 idbloader，`Not fit magic` 查 uboot 分区，`No fit blob` 查 boot 分区。多数情况其实不用烧录——单槽报错是冗余在干活，boot 分区坏可以 `ums` 从 PC 侧写回；U-Boot 还活着时，`rockusb` 一条命令就进下载模式，连 Maskrom 键都不用按。真走到 Maskrom 那一步时，记住两件事：先有备份，再认准厂商 rockdev 版本的文件，就不会越救越坏。
