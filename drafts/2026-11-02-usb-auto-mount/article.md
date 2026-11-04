---
post_id: null
title: "U 盘插上就能用：EASY-EAI-Monster 桌面环境自动挂载完整实现"
date: 2026-11-03
updated: 2026-11-03
product: "EASY-EAI-Monster"
labels: [文件系统, 配置兼容]
status: review
views: 0
images: 0
source: https://developer.easy-eai.com/othersInfo/410
url: ""
---

# U 盘插上就能用：EASY-EAI-Monster 桌面环境自动挂载完整实现

### 一、背景

我司多个平台的出厂镜像都带 XFCE 桌面环境，交付到客户手里就是一台"小电脑"。但有个体验上的硬伤一直被反复提：**插上 U 盘不会自动挂载**，得自己开终端敲命令。

手动挂载的流程大概是这样的：

```bash
# 目标板，root
mkdir -p /media/udisk
mount /dev/sda1 /media/udisk
```

这三行在演示时没问题，落到真实使用场景里全是坑：

1. **设备名不固定**。这次是 `sda1`，下次插另一个口变 `sdb1`，同时插两块盘还会互换。用户不可能每次都去 `lsblk` 看一眼。
2. **文件系统要自己判断**。FAT32、exFAT、NTFS、ext4 的挂载参数完全不同，敲错了直接报 `wrong fs type`。
3. **权限归 root**。FAT 类文件系统没有 Unix 权限位，`mount` 之后文件属主是 root，桌面用户 `lmo` 只能读不能写——这一点最容易被忽略，用户会以为是"U 盘坏了"。
4. **多盘冲突**。写死一个挂载点，第二块盘必然挂不上。
5. **拔盘靠自觉**。忘了 `umount` 直接拔，FAT 分区的"未正常卸载"标志会被置上，下次挂载提示 `Volume was not properly unmounted`，严重时直接进只读。

本文的目标很明确：**插上即挂到 `/media/<卷标>`，拔掉自动卸载，不引入任何桌面依赖**。方案要能直接进量产镜像，而不是只在我这台调试机上有效。

**测试环境**（本文所有数据均来自真机实测，非推演）：

| 项目 | 值 |
|---|---|
| 整机 | EASY-EAI-Monster（RK3588） |
| 设备树 compatible | `rockchip,rk3588-monster`、`rockchip,rk3588` |
| 系统 | Ubuntu 22.04.5 LTS (jammy)，aarch64 |
| 内核 | 6.1.141 |
| init | systemd 249 (249.11-0ubuntu3.21) |
| 桌面 | XFCE 4.16 + LightDM + Xorg |
| 测试盘 | USB 3.0 29.3G (vfat, UUID `9B25-CAB7`)、USB 2.0 97.7G (vfat, UUID `7096-532F`)，两块均无卷标 |

### 二、问题现象

**现象一：内核认了盘，用户态毫无反应。**

插盘后 `lsblk` 能看到分区，但挂载点是空的，`df -h` 里也找不到，文件管理器的设备栏同样没有任何变化：

```bash
# 目标板
$ lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT
NAME        SIZE TYPE FSTYPE LABEL UUID      MOUNTPOINT
sda        29.3G disk
└─sda1     29.3G part vfat         9B25-CAB7

$ ls /media
（空）
```

**现象二：偶尔会冒出一个 `/media/usb0` 空目录，但里面什么都没有。**

更迷惑的是：`df` 看不到它，可只要 `cd` 进去一次，`mount` 里就突然多了一条记录。同一个操作，有时"挂上了"，有时"没挂上"——这就是用户口中"时好时坏"的来源。

**现象三：插第二块盘，完全没反应。**

journal 里只留下一行：

```
systemd-udevd[2583]: sdb1: Process '/usr/bin/systemd-mount -o rw,uid=1000,gid=1000,dmask=022,fmask=133,noatime --no-block --automount=yes --collect /dev/sdb1 '/media/usb0'' failed with exit code 1.
```

**现象四：手动挂载成功了，桌面用户还是写不进。**

挂载后 `stat` 一看，属主是 `root:root`、权限 0755——桌面用户 `lmo` 只能读。执行 `touch` 直接 `Permission denied`。用户以为盘有问题，实际上是挂载参数没做用户映射。

### 三、原因分析

#### 1. 桌面"自动挂载"从来不是内核的活

很多人以为插上 U 盘内核会自动挂载，这是个常见误解。内核只做两件事：识别设备、生成 `/dev/sda1` 并发出 uevent。**挂载是用户态的决定**。

Linux 桌面上的完整链路是这样的：

```
U 盘插入
  → 内核识别，生成 /dev/sda1，发 uevent
  → udev 处理事件，填好 ID_FS_TYPE / ID_FS_LABEL 等属性
  → thunar-volman（XFCE 的卷管理器，监听 udisks 的 D-Bus 信号）
  → gvfs-udisks2-volume-monitor
  → udisksd（以 root 身份真正执行 mount，挂到 /media/<user>/<label>）
```

这条链上**任何一环缺失，插盘后就没有人接手**。查一下板上到底装了什么：

```bash
# 目标板
$ dpkg -l | grep -E 'udisks2|gvfs|thunar-volman'
（无输出）
```

三个组件一个都没装。所以现象一的原因很干脆：不是配置错了，是**这套机制压根不存在**。内核兢兢业业地把设备识别出来了，用户态没有程序去响应。

本机的现象也印证了这一点：**修好之前插盘，文件管理器侧边栏毫无反应**——因为压根没有人去执行挂载；方案生效之后，侧边栏才随插拔实时出现条目。换句话说，"能看到设备"和"能自动挂载设备"是两件事，后者需要有人主动 `mount`。

#### 2. 但镜像里其实藏着一套"半成品"

现象二和三说明板上并非完全没有自动挂载逻辑。翻 udev 规则目录能找到元凶：

```bash
# 目标板
$ ls -l /lib/udev/rules.d/61-removable-disk-auto-mount.rules
-rw-rw-r-- 1 root root 2897  5月 31 17:32 /lib/udev/rules.d/61-removable-disk-auto-mount.rules

$ dpkg -S /lib/udev/rules.d/61-removable-disk-auto-mount.rules
dpkg-query: 没有找到与 ... 相匹配的软件包
```

**这个规则不属于任何软件包**，是镜像制作时人工放进去的。内容节选：

```udev
# /lib/udev/rules.d/61-removable-disk-auto-mount.rules（厂商原始版本，节选）
SUBSYSTEM!="block", GOTO="sd_cards_auto_mount_end"
ACTION=="add", PROGRAM!="/sbin/blkid %N", GOTO="sd_cards_auto_mount_end"
ATTRS{type}=="MMC", GOTO="sd_cards_auto_mount_end"
IMPORT{program}="/sbin/blkid -o udev -p %N"

# vfat：走 systemd-mount + autofs，挂载点写死 /media/usb0
ACTION=="add", ENV{mount_options_vfat}="rw,uid=1000,gid=1000,dmask=022,fmask=133,noatime"
ACTION=="add", ENV{ID_FS_TYPE}=="vfat", KERNEL=="sd?[0-9]", RUN+="/usr/bin/systemd-mount -o %E{mount_options_vfat} --no-block --automount=yes --collect /dev/%k '/media/usb0'"

# ext4：直接调 /bin/mount，仍然是写死的 /media/usb0
ACTION=="add", ENV{mount_options_ext4}="exec,noatime"
ACTION=="add", ENV{ID_FS_TYPE}=="ext4", KERNEL=="sd?[0-9]", RUN+="/bin/mount -t ext4 -o %E{mount_options_ext4} /dev/%k '/media/usb0'"
```

这段规则想做的事情是对的，但有三处设计缺陷，而且**每一处都能在 journal 里找到实锤**。

**缺陷一：挂载点写死 `/media/usb0`。**

一块盘能挂，第二块必然冲突。实测插第二块盘时，`systemd-mount` 直接退出码 1（就是现象三那行日志）——不是盘的问题，是挂载点已经被第一块盘的 autofs 单元占住了。

**缺陷二：`--automount=yes` 是惰性挂载，不是"自动挂载"。**

这是最坑的一点，也是现象二"时好时坏"的根源。`systemd-mount --automount=yes` 创建的是 **autofs 自动挂载单元**：插盘时它只建一个"陷阱"，不真正挂载；**必须有进程访问那个路径，才会触发真正的 mount**。

journal 里记着触发的瞬间：

```
systemd[1]: Set up automount media-usb0.automount.
systemd[1]: media-usb0.automount: Got automount request for /media/usb0, triggered by 2968 (ls)
```

`triggered by 2968 (ls)`——是我手动 `ls` 了一下目录才触发挂载的。这就解释了一切：

- 用户插上盘，`df` / `lsblk` 看不到挂载点 → 体感"没挂载"；
- 用户用文件管理器点进 `/media/usb0` 逛了一圈 → 挂上了，有文件；
- 但换台机器、换个顺序，行为又不一样 → "时好时坏"。

**缺陷三：ext 分支在 udev 的 `RUN+=` 里直接调 `mount`，在这套系统上不可能成功。**

这条最值得展开，因为它涉及 udev 与 systemd 的职责边界，而网上大量教程还在这么写。

`RUN+=` 里的命令由 udev 的 event worker 执行。**很多资料（包括我最初的判断）会说"udev worker 没有 `CAP_SYS_ADMIN`，所以 mount 失败"——实测下来这个说法是错的**，至少在这台机器的 systemd 249 上不成立：worker 里 `cap_sys_admin` 明明在。

真正的原因得测。写个诊断脚本（`files/exp_worker_caps.sh`），让 worker 把自己的现场打到文件里。脚本自包含，一条命令跑完全程——它自己造 loop 测试设备、自己挂临时 udev 规则（规则里的 `KERNEL` 自动匹配实际分配到的 loop 名）、触发 add 事件、打印 worker 现场，最后自动清理：

```bash
# 目标板，root
$ sudo sh exp_worker_caps.sh
[1/4] 造 loop 测试设备
      实际设备: /dev/loop0（规则将使用 KERNEL=="loop0"）
[2/4] 写 worker 现场采集脚本 + 临时 udev 规则
[3/4] 触发 add 事件，等 worker 执行
[4/4] worker 眼里看到的世界（/tmp/capdump.txt）
================================================
```

**两个实现细节说一下**，自己动手写这类脚本时容易踩：

- **规则里的 `KERNEL` 必须等于 `losetup` 实际分配的名字**（可能是 `loop0` 也可能是 `loop2`），硬编码示例里的名字直接抄会匹配不上；
- **udev 的 `RUN+=` 执行失败是静默的**——worker 执行不了脚本、脚本不存在，都不会报错给用户，只进 journal。如果 `/tmp/capdump.txt` 没生成，第一反应应该是：

```bash
# 目标板
$ journalctl -t systemd-udevd -n 20 --no-pager
```

脚本打印出来的现场如下：

```
== 身份/能力 ==
Uid:	0	0	0	0
CapEff:	000001f7fdffffff        ← cap_sys_admin 在里面
Seccomp:	2
Seccomp_filters:	16
worker_mnt_ns=mnt:[4026533382]
host_mnt_ns=mnt:[4026531841]      ← 和主机不是一个挂载命名空间
== 测试1：普通挂载 ext4 ==
mount: /media/captest: permission denied.
rc=32
== 测试2：挂 tmpfs（不涉及块设备）==
mount: /media/tmptest: permission denied.
rc=32
== 测试3：bind 挂载（只改挂载表）==
mount: /media/bindtest: permission denied.
rc=32
```

三个测试全挂——**包括不碰块设备的 tmpfs，和只改挂载表的 bind**。这就排除了"设备权限"和"能力不足"两种猜测：问题出在 `mount(2)` 这个系统调用本身被拒。

**第一层：seccomp 白名单里没有 `mount`。**

`systemd-udevd.service` 里有这么一行：

```ini
SystemCallFilter=@system-service @module @raw-io bpf
```

`@system-service` 覆盖的是"普通系统服务需要的那批系统调用"，而 `mount` / `umount2` / `move_mount` 属于特权操作，**不在白名单内**。核对一下：

```bash
# 目标板
$ systemctl show systemd-udevd -p SystemCallFilter | tr ' ' '\n' | grep -cxE 'mount|umount2'
0
```

被 seccomp 拦下的调用返回 `EPERM`，`mount` 于是报 `permission denied`，退出码 32。

**第二层：私有挂载命名空间。**

把过滤临时放开（drop-in 里 `SystemCallFilter=` 置空，重启 udevd），再跑同一套测试：

```
== 测试1：普通挂载 ext4 ==
rc=0
== 测试2：挂 tmpfs ==
rc=0
== 测试3：bind 挂载 ==
rc=0
=== 主机挂载表 ===
主机看不到任何一项
```

`rc=0`，worker 里挂载"成功"了，但主机 `/proc/mounts` 里干干净净。因为 `PrivateMounts=yes` 让 worker 跑在独立的挂载命名空间（`4026533382` vs 主机 `4026531841`），**里面的挂载不会传播出去**。

所以是两层叠加：seccomp 先挡一道；就算把 seccomp 放开，私有命名空间接着挡。`RUN+="/bin/mount ..."` 在这套系统上没有任何成功路径——厂商规则里 ext2/3/4 三个分支等于死代码，插 ext4 格式的 U 盘永远不会出现挂载点。

顺带解释一个反直觉的对比：厂商规则里 vfat 分支用 `systemd-mount`，ext 分支用 `/bin/mount`，结果是前者至少还建出了 autofs 单元，后者彻底没动静。区别在于 **`systemd-mount` 并不在 worker 里自己挂载**——它通过 D-Bus 请求 PID 1 创建一个 transient mount unit，真正的 `mount(2)` 由 systemd 主进程在主机命名空间里执行；而 `/bin/mount` 是 worker 子进程自己发系统调用，正好撞在 seccomp 上。**同一件事，走"委托"就能成，走"自己干"就必死**——这也从侧面说明了我们下面为什么要让 udev 只发请求。

> 这里多说一句：**"udev worker 没有 `CAP_SYS_ADMIN`"这个流传很广的结论，至少不能当成通例。**
> 各发行版、各 systemd 版本的沙箱配置差异很大，能力集可能被裁也可能完整，但 seccomp 过滤和命名空间隔离是默认开的。要下结论就自己 dump 一次 worker 的 `/proc/self/status`，比抄博客可靠。

**另外还有两个隐含问题：**

- 规则用 `KERNEL=="sd?[0-9]"` 匹配，**没有判断总线类型**。任何 SCSI 磁盘（SATA 硬盘、某些 NVMe 转接、USB 移动硬盘）都会命中，把系统盘也纳入了自动挂载范围，风险不小。正确做法是判断 `ENV{ID_BUS}=="usb"`。
- `umask` 用的是 `dmask=022,fmask=133`，文件权限 0644、目录 0755，属主虽然是 `uid=1000`，但同组用户不可写。多用户场景下会出问题。

#### 3. 那正确的位置在哪？

结论很清楚：**udev 只该负责"发请求"，不该负责"改系统状态"。**

`RUN+=` 的设计定位是短小的辅助动作（改权限、建符号链接、触发一次通知），不能阻塞、不能长时间运行。真正需要"执行一个动作并保持状态"的事情，应该交给 systemd 的 service——它有独立命名空间策略、有生命周期管理、有日志、能重试。

而 systemd 恰好提供了现成的桥梁：udev 规则里设置 `ENV{SYSTEMD_WANTS}`，systemd 就会在设备出现时拉起对应服务，设备消失时按依赖关系自动停掉服务。**这套机制把"设备事件"和"挂载状态"绑在了一起**，正是我们需要的。

#### 4. 顺带解释现象四：FAT 的权限问题

vfat/exFAT/NTFS 这些文件系统**没有 Unix 权限位**，文件属主和权限完全由挂载参数决定：

- `uid=` / `gid=` 决定所有文件的属主；
- `umask=`（或 `dmask`/`fmask`）决定权限位。

不指定就默认归 root，桌面用户自然写不进。所以挂载脚本里必须显式传 `uid=$(id -u lmo),gid=$(id -g lmo),umask=000`。

### 四、解决步骤

#### 1. 设计原则

动手之前先把边界划清楚，后面所有代码都是这四条的落实：

| 原则 | 具体做法 |
|---|---|
| 职责分离 | udev 规则只设 `SYSTEMD_WANTS`，不执行 mount |
| 生命周期绑定 | 服务用 `BindsTo=dev-%i.device`，设备消失则服务停止，`ExecStop` 卸载 |
| 挂载点可预期 | `/media/<卷标>`，无卷标用 UUID 前 6 位，重名追加 `-1`、`-2` |
| 权限跟着桌面用户 | FAT 类按 `uid/gid/umask` 挂载，普通用户可直接读写 |

#### 2. 文件清单

四个文件，全部放进 `files/` 目录随镜像发布：

| 文件 | 安装位置 | 作用 |
|---|---|---|
| `99-usb-automount.rules` | `/etc/udev/rules.d/` | 匹配 USB 存储分区，请求 systemd 拉起服务 |
| `usb-automount@.service` | `/etc/systemd/system/` | 模板服务，`%i` 为内核设备名 |
| `usb-automount.sh` | `/usr/local/sbin/usb-automount` | 挂载/卸载主逻辑 |
| `install.sh` | 不安装 | 一键安装、卸载、对已插入设备补发事件 |

#### 3. udev 规则

```udev
# /etc/udev/rules.d/99-usb-automount.rules
#
# 作用：U 盘（含移动硬盘）分区出现时，请求 systemd 拉起 usb-automount@.service 完成挂载。
#
# 为什么不在 udev 里直接 RUN+="/bin/mount ..."：
#   systemd-udevd.service 带 PrivateMounts=yes，udev 的 event worker 跑在私有挂载命名空间里，
#   在里面执行 mount 不会传播到主机命名空间——设备和挂载点看上去"什么都没发生"。
#   因此这里只负责"发请求"，真正 mount 的动作交给 systemd 的 service 做。
#
# 匹配顺序说明：本文件按字母序在 60-persistent-storage.rules 之后执行，
# 此时 ID_BUS / ID_FS_TYPE / ID_FS_LABEL 已由 blkid、usb_id 两个 builtin 填好。
# 分区设备本身不带 ID_BUS，需要用 IMPORT{parent} 从父设备（整盘）继承。

ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="partition", \
    IMPORT{parent}="ID_BUS", ENV{ID_BUS}=="usb", ENV{ID_FS_TYPE}!="", \
    TAG+="systemd", ENV{SYSTEMD_WANTS}+="usb-automount@%k.service"

# 兼容"整盘直接格式化"的 U 盘（无分区表，superfloppy 格式）
ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", \
    ENV{ID_BUS}=="usb", ENV{ID_FS_TYPE}!="", \
    TAG+="systemd", ENV{SYSTEMD_WANTS}+="usb-automount@%k.service"
```

几个关键点：

- **`IMPORT{parent}="ID_BUS"`**：`ID_BUS=usb` 这个属性只打在整盘设备（`/dev/sda`）上，分区（`/dev/sda1`）自己没有。不继承就永远匹配不到分区，这是最容易漏的一步。
- **`ENV{ID_FS_TYPE}!=""`**：没格式化的裸设备、或者带分区表的整盘（`DEVTYPE=="disk"` 且无文件系统）不处理，避免挂一个空设备上去报错。
- **第二条规则**针对"整盘直接格式化"的 U 盘（没有分区表，文件系统直接写在 `/dev/sda` 上）：这种盘的文件系统属性落在 `DEVTYPE=="disk"` 上，第一条规则匹配不到。
- **`TAG+="systemd"`**：告诉 systemd 这个设备单元需要纳入管理，缺少它 `SYSTEMD_WANTS` 不会生效。
- **`%k`** 是内核设备名（`sda1`），直接成为服务实例名，也是脚本的入参。

顺带验证一下 eMMC 不会被误伤：

```bash
# 目标板
$ udevadm info --query=property --name=/dev/mmcblk0 | grep -E 'ID_BUS|DEVTYPE'
DEVTYPE=disk
```

`mmcblk0` 上根本没有 `ID_BUS` 属性，`ENV{ID_BUS}=="usb"` 不成立，规则不会命中。系统盘安全。

#### 4. systemd 模板服务

```ini
# /etc/systemd/system/usb-automount@.service
#
# 模板服务：@ 后面是内核设备名（如 sda1），由 udev 规则通过 SYSTEMD_WANTS 拉起。
#
# BindsTo=dev-%i.device 是关键：
#   把服务的生命周期绑到设备单元上，设备从内核消失（拔出 / 驱动 unbind）时，
#   systemd 会自动停掉本服务，从而触发 ExecStop 完成卸载——
#   不需要再单独写一条 ACTION=="remove" 的 udev 规则，也不会漏掉异常掉线的情况。

[Unit]
Description=U 盘自动挂载 /dev/%I
BindsTo=dev-%i.device
After=dev-%i.device

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/usb-automount mount %i
ExecStop=/usr/local/sbin/usb-automount umount %i
# mount 卡住（介质损坏、FUSE 无响应）时不要无限等待，避免拖住 systemd 关机流程
TimeoutStartSec=30
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
```

**为什么用 `BindsTo` 而不是写 `remove` 规则？**

`ACTION=="remove"` 的 udev 规则在"用户正常点击弹出"时能触发，但在**硬拔、USB 控制器异常复位、设备驱动 unbind** 这些场景下并不可靠——设备可能直接从内核消失，来不及跑规则，结果就是挂载点变僵尸，后台进程还在往已拔掉的盘里写。

`BindsTo=dev-sda1.device` 走的是 systemd 的设备单元机制：只要 `/sys` 里对应的设备消失，`.device` 单元就进入 inactive，依赖它的服务被强制停止，`ExecStop` 必然执行。**这比事件规则更可靠，因为它绑定的是"状态"而不是"事件"**。

`Type=oneshot` + `RemainAfterExit=yes` 的组合是为了让服务"跑完脚本仍保持 active"——否则脚本一退出服务就变成 inactive，`ExecStop` 也就不会在拔盘时被调用了。

#### 5. 挂载脚本

```bash
#!/bin/bash
# /usr/local/sbin/usb-automount
# ============================================================
# usb-automount.sh — U 盘插入自动挂载 / 拔出自动卸载
#
# 用法：
#   usb-automount.sh mount  <内核设备名>   例：usb-automount.sh mount sda1
#   usb-automount.sh umount <内核设备名>
#
# 挂载点规则：/media/<卷标>，无卷标用 UUID 前 6 位；重名依次加 -1、-2
# 挂载参数：FAT/exFAT/NTFS 按桌面用户 uid/gid 挂载，普通用户可直接读写
# 依赖：udevadm、blkid（e2fsprogs/util-linux，系统自带）
# ============================================================
set -u

MOUNT_ROOT="/media"          # 挂载根目录
DESKTOP_USER="lmo"           # 挂载后文件归属的桌面用户
STATE_DIR="/run/usb-automount"   # 记录「设备名 -> 挂载点」的映射，运行时目录，重启即清空
TAG="usb-automount"

DESKTOP_UID="$(id -u "$DESKTOP_USER" 2>/dev/null || echo 1000)"
DESKTOP_GID="$(id -g "$DESKTOP_USER" 2>/dev/null || echo 1000)"

# 注意：服务由 systemd 拉起，stderr 会被 journald 一并收走。
# 如果这里再调 logger，journal 里就会出现重复日志——所以 log() 只走 logger，
# warn() 同时走两边是为了手工在终端执行时也能看到告警。
log()  { logger -t "$TAG" -- "$*"; }
warn() { logger -t "$TAG" -p user.warning -- "$*"; echo "[$TAG][warn] $*" >&2; }

# 从 udev 数据库里取属性，和 udev 规则里用的 ENV{} 是同一份数据，保证两边判断一致
udev_prop() {
    udevadm info --query=property --name="$1" 2>/dev/null | sed -n "s/^$2=//p"
}

# 卷标 -> 目录名：替换空白和少量特殊字符，保留中文（卷标本身不允许含 /）
safe_name() {
    local name="$1"
    name="${name//[[:space:]]/_}"
    name="${name//\//_}"
    name="${name//:/_}"
    name="${name//\*/_}"
    name="${name//\?/_}"
    name="${name//\"/_}"
    name="${name//</_}"
    name="${name//>/_}"
    name="${name//|/_}"
    name="${name//\\/_}"
    name="${name#.}"          # 去掉开头的小圆点，避免生成隐藏目录
    printf '%s' "${name:0:32}"
}

# 判断块设备是否真的挂在 USB 总线上（防止误挂系统盘 / eMMC）
is_usb_device() {
    local syspath
    syspath="$(readlink -f "/sys/class/block/$1" 2>/dev/null)" || return 1
    case "$syspath" in
        */usb*) return 0 ;;
        *)      return 1 ;;
    esac
}

do_mount() {
    local kname="$1"
    local dev="/dev/$kname"
    local fstype label uuid name target i opts

    [ -b "$dev" ] || { warn "$dev 不存在，跳过"; return 0; }
    # 自测用：允许对 loop 设备做挂载/卸载验证，正式环境不要在服务里打开这个开关
    if [ "${USB_AUTOMOUNT_SKIP_USB_CHECK:-0}" != "1" ]; then
        is_usb_device "$kname" || { warn "$kname 不是 USB 设备，跳过"; return 0; }
    fi

    # 已经在挂载表里了就不要再挂一次
    if grep -q "^$dev " /proc/mounts; then
        log "$dev 已挂载，跳过"
        return 0
    fi

    fstype="$(udev_prop "$dev" ID_FS_TYPE)"
    label="$(udev_prop "$dev" ID_FS_LABEL)"
    uuid="$(udev_prop "$dev" ID_FS_UUID)"

    if [ -z "$fstype" ]; then
        warn "$dev 没有可识别的文件系统（未分区或未格式化），跳过"
        return 0
    fi

    # 这些类型不该由桌面自动挂载
    case "$fstype" in
        swap|crypto_LUKS|LVM2_member|linux_raid_member|zfs_member|iso9660|udf)
            warn "$dev 文件系统类型为 $fstype，跳过"
            return 0 ;;
    esac

    # 挂载点命名：卷标优先，其次 UUID 前 6 位
    if [ -n "$label" ]; then
        name="$(safe_name "$label")"
    elif [ -n "$uuid" ]; then
        name="${uuid:0:6}"
    else
        name="$kname"
    fi
    [ -n "$name" ] || name="$kname"

    # 同名卷标处理：/media/DATA 已被占用则用 /media/DATA-1、DATA-2…
    target="$MOUNT_ROOT/$name"
    i=1
    while mountpoint -q "$target"; do
        target="$MOUNT_ROOT/$name-$i"
        i=$((i + 1))
    done
    mkdir -p "$target" || { warn "创建挂载点 $target 失败"; return 1; }

    # 按文件系统类型给出挂载选项：
    # FAT/exFAT/NTFS 没有 Unix 权限位，必须靠 uid/gid/umask 把文件交给桌面用户
    case "$fstype" in
        vfat|msdos) opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000,shortname=mixed,utf8=1" ;;
        exfat)      opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000" ;;
        ntfs|ntfs3) opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000,windows_names" ;;
        *)          opts="rw" ;;
    esac

    if ! mount -t "$fstype" -o "$opts" "$dev" "$target" 2>/dev/null; then
        # 常见于 ext4 异常掉电后的脏分区，或 NTFS 上次未安全弹出；退一步只读挂载，至少能取数据
        warn "$dev 以读写方式挂载失败，尝试只读挂载"
        if ! mount -t "$fstype" -o ro "$dev" "$target" 2>/dev/null; then
            warn "$dev 挂载失败，清理挂载点"
            rmdir "$target" 2>/dev/null
            return 1
        fi
    fi

    mkdir -p "$STATE_DIR"
    printf '%s\n' "$target" > "$STATE_DIR/$kname"
    log "已挂载 $dev($fstype, 卷标=${label:-无}) -> $target"
    return 0
}

do_umount() {
    local kname="$1"
    local state="$STATE_DIR/$kname"
    local target

    if [ ! -f "$state" ]; then
        # 没有状态记录：可能是挂载脚本没跑成功，或服务被手工启动过。
        # 兜底按设备名在挂载表里找一次，避免残留挂载点。
        target="$(awk -v d="/dev/$kname" '$1==d {print $2; exit}' /proc/mounts)"
        [ -n "$target" ] || { log "$kname 无挂载记录，跳过"; return 0; }
    else
        target="$(cat "$state")"
    fi

    [ -n "$target" ] || return 0

    if mountpoint -q "$target"; then
        # 先正常卸载；设备已被拔掉或仍有进程占用时，退回延迟卸载（lazy umount）：
        # 立即解除挂载点占用，等最后一个持有者关闭文件后再真正释放
        umount "$target" 2>/dev/null || {
            warn "$target 正常卸载失败，改用延迟卸载"
            umount -l "$target" 2>/dev/null
        }
    fi

    rmdir "$target" 2>/dev/null
    rm -f "$state"
    log "已卸载 $kname ($target)"
    return 0
}

case "${1:-}" in
    mount)  do_mount  "${2:-}" ;;
    umount) do_umount "${2:-}" ;;
    *) echo "用法: $0 mount|umount <设备名>" >&2; exit 2 ;;
esac
```

几个设计取舍说明：

- **状态目录用 `/run`**：`/run` 是 tmpfs，重启自动清空，不会残留上一轮开机的映射；同时避开了在 `/var` 里维护状态文件的一致性问题。
- **卸载失败退回 `umount -l`**：设备已经拔掉、或者还有进程持有文件句柄时，普通 `umount` 会报 `target is busy`。延迟卸载先解除挂载点占用，等最后一个使用者关闭文件后再真正释放——**避免僵尸挂载点卡住整个目录**。
- **读写失败退只读**：ext4 异常掉电后经常带脏日志，`mount -t ext4` 在部分内核配置下会失败；退成 `ro` 至少能让用户把数据拷出来，比直接报错友好。
- **`safe_name` 保留中文**：卷标是中文（"我的U盘"）时，目录也用中文，用户看得懂。只替换了 `/`、空格等会破坏路径的字符。
- **日志只走 `logger`**：最初的版本我写成 `logger` + `echo >&2` 双写，结果 journal 里每条日志出现两次（service 的 stderr 本来就被 journald 收走了）。这个问题实测确认过：

```
# 目标板（修复前）
usb-automount[2573]: 已挂载 /dev/sda1(vfat, 卷标=无) -> /media/9B25-C
usb-automount[2551]: [usb-automount] 已挂载 /dev/sda1(vfat, 卷标=无) -> /media/9B25-C
```

#### 6. 一键安装

```bash
#!/bin/bash
# ============================================================
# install.sh — 一步安装 / 卸载 U 盘自动挂载
#
# 安装：sudo ./install.sh
# 卸载：sudo ./install.sh --uninstall
# 安装后对已插着的设备立即生效：sudo ./install.sh --trigger
# ============================================================
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BIN=/usr/local/sbin/usb-automount
RULE=/etc/udev/rules.d/99-usb-automount.rules
UNIT=/etc/systemd/system/usb-automount@.service

[ "$(id -u)" -eq 0 ] || { echo "请用 root 运行：sudo $0" >&2; exit 1; }

case "${1:-}" in
    --uninstall)
        # 先卸掉所有由本方案挂载的设备，再删文件，避免留下无人管理的挂载点
        for f in /run/usb-automount/*; do
            [ -f "$f" ] || continue
            kname="$(basename "$f")"
            "$BIN" umount "$kname" || true
        done
        systemctl stop 'usb-automount@*.service' 2>/dev/null || true
        rm -f "$RULE" "$UNIT" "$BIN"
        rmdir /run/usb-automount 2>/dev/null || true
        systemctl daemon-reload
        udevadm control --reload-rules
        echo "已卸载 U 盘自动挂载"
        exit 0
        ;;
esac

echo "[1/4] 安装挂载脚本 -> $BIN"
install -m 0755 "$HERE/usb-automount.sh" "$BIN"

echo "[2/4] 安装 udev 规则 -> $RULE"
install -m 0644 "$HERE/99-usb-automount.rules" "$RULE"

echo "[3/4] 安装 systemd 模板服务 -> $UNIT"
install -m 0644 "$HERE/usb-automount@.service" "$UNIT"

echo "[4/4] 重载配置"
systemctl daemon-reload
udevadm control --reload-rules

# 厂商镜像自带的挂载规则（若存在）与本方案冲突：写死 /media/usb0 单一挂载点、
# autofs 惰性挂载、多盘必冲突。改名停用而不是删除，随时可恢复。
VENDOR_RULE=/lib/udev/rules.d/61-removable-disk-auto-mount.rules
if [ -f "$VENDOR_RULE" ]; then
    mv "$VENDOR_RULE" "$VENDOR_RULE.disabled"
    udevadm control --reload-rules
    echo "已停用厂商规则 61-removable-disk-auto-mount.rules（.disabled 后缀，可恢复）"
fi

if [ "${1:-}" = "--trigger" ]; then
    # 对当前已插入的设备补发一次 add 事件（服务是按需启动的模板，不会开机自启）
    echo "对已插入的 USB 存储设备补发 add 事件"
    udevadm trigger --action=add --subsystem-match=block --property-match=ID_BUS=usb
fi

echo
echo "安装完成。插拔 U 盘验证："
echo "  lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT"
echo "  systemctl status 'usb-automount@*'"
echo "  journalctl -t usb-automount -n 20"
```

安装：

```bash
# 目标板，root
sudo ./install.sh
# 已经插着盘、不想拔插一次的话
sudo ./install.sh --trigger
```

**注意 `install.sh` 会主动停用厂商那条 `61-removable-disk-auto-mount.rules`**（改名为 `.disabled`，随时可恢复）。原因不是洁癖，而是两套机制会打架：厂商规则仍会去建 `/media/usb0` 的 autofs 单元，和我们的挂载点并存，同一块盘出现双挂载点。这一步必须做，否则"盘挂在两个地方"的诡异现象会一直存在。

#### 7. 实测验证

以下结果全部在真机上跑出，不是理论推导。

| # | 验证项 | 结果 |
|---|---|---|
| 1 | 双 U 盘同时插入（USB 3.0 + USB 2.0） | 两盘各自挂载，服务实例 `usb-automount@sda1.service`、`usb-automount@sdb1.service` 同时 active |
| 2 | 桌面用户 `lmo` 直接读写 | `touch` / `echo` / `rm` 均成功，`uid=1000,gid=1000` 生效 |
| 3 | 同名卷标冲突（loop 盘模拟） | `/media/TESTLOOP` 与 `/media/TESTLOOP-1`，互不干扰 |
| 4 | 模拟硬拔（`authorized=0`） | 3 秒内自动卸载，`/media` 下目录同步删除，另一块盘不受影响 |
| 5 | 重新插入 | 4 秒内重新挂到同一目录 |
| 6 | 换 USB 口 | 挂载点跟着 UUID 走，路径不变（见下） |
| 7 | 停用厂商规则后独立运行 | 拔插正常，`/media/usb0` 不再被创建 |
| 8 | 重复执行卸载 | 幂等，`无挂载记录，跳过`，不留残留 |
| 9 | 桌面侧边栏 | 插上出现对应条目、拔掉自动消失，点进可浏览（桌面端确认） |

**挂载结果（两块盘都无卷标，回退到 UUID 前 6 位）：**

```bash
$ lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT
NAME   SIZE FSTYPE LABEL MOUNTPOINT
sda   29.3G
└─sda1 29.3G vfat         /media/9B25-C
sdb   97.7G
└─sdb1 97.7G vfat         /media/7096-5
```

**实际挂载参数**（`mount` 输出）：

```
/dev/sda1 on /media/9B25-C type vfat (rw,relatime,uid=1000,gid=1000,fmask=0000,dmask=0000,
allow_utime=0022,codepage=936,iocharset=utf8,shortname=mixed,utf8,errors=remount-ro)
```

权限验证：桌面用户 `lmo` 在挂载点里新建文件，属主是 `lmo:lmo`、权限 0777（`umask=000` 生效），`touch` / `echo` / `rm` 全部正常——不再是 root 独占。

这里有个内核提示值得记一笔：

```
FAT-fs (sda1): utf8 is not a recommended IO charset for FAT filesystems, filesystem will be case sensitive!
```

`utf8=1` 能让中文卷标和中文文件名正常显示，代价是 **FAT 会变成区分大小写**。对桌面拷贝场景没影响，但如果有程序按固定文件名去匹配 U 盘里的文件（比如 `config.ini` / `CONFIG.INI`），要留意这一点。

**硬拔测试的方法**：真拔 U 盘不好复现，用 sysfs 把 USB 端口 `authorized` 置 0，等价于从集线器层面断开设备：

```bash
# 目标板，root
# 取 sdb 所在的 USB 端口（形如 1-1.2）
PORT=$(udevadm info -q path -n /dev/sdb | grep -oE "[0-9]+-[0-9]+(\.[0-9]+)*:[0-9.]+" | head -1 | cut -d: -f1)

echo 0 > /sys/bus/usb/devices/$PORT/authorized   # 模拟拔出
sleep 3
mount | grep /dev/sdb1 || echo "已自动卸载"

echo 1 > /sys/bus/usb/devices/$PORT/authorized   # 模拟重新插入
sleep 4
mount | grep /dev/sdb1
```

journal 实录（节选，保留原始时间戳）：

```
usb-automount[3646]: 已挂载 /dev/sda1(vfat, 卷标=无) -> /media/7096-5
usb-automount[3710]: 已挂载 /dev/sdb1(vfat, 卷标=无) -> /media/9B25-C
usb-automount[3740]: 已卸载 sda1 (/media/7096-5)
systemd[1]: usb-automount@sda1.service: Deactivated successfully.
usb-automount[3752]: 已卸载 sdb1 (/media/9B25-C)
systemd[1]: usb-automount@sdb1.service: Deactivated successfully.
```

这里有意思的地方：早期测试时 `sda1` 是 29.3G 那块（`9B25-C`），后来把两块盘换了口，变成 `sda1` 挂 `7096-5`、`sdb1` 挂 `9B25-C`——**设备名变了，挂载点没变**。这正是"按卷标/UUID 命名"相对"按插入顺序编号"（`/media/USB0`、`/media/USB1`）的价值：应用程序或配置文件里写死的路径不会因为换了个 USB 口就失效。

#### 8. 桌面侧的实际表现

插上 U 盘，桌面的文件管理器左侧设备栏会实时出现对应条目（名称就是挂载目录名，如 `9B25-C`），拔掉后自动消失；点进去就是 U 盘里的文件，复制、删除都正常。

这一点其实可以直接当作**判断自动挂载有没有真的生效**的土办法：

- 侧边栏多出一条、`/media` 下多出同名目录、`lsblk` 的 `MOUNTPOINT` 有值——三者同时成立，才是"真的挂上了"；
- 现象二里那种"`/media/usb0` 目录存在、但 `mount` / `df` 看不到"的状态，本质是 autofs 占了位却还没挂载，不看 `MOUNTPOINT` 很容易被目录骗过去。

如果还想在此基础上拿到"右键弹出""插入自动打开""多用户会话隔离"这类桌面深度集成，那是另一条路线：装回 `udisks2 + gvfs + thunar-volman`。实测这台机器上的安装体量：

```bash
# 目标板
$ sudo apt-get -s install -y udisks2 gvfs thunar-volman | tail -1
升级了 0 个软件包，新安装了 38 个软件包，要卸载 0 个软件包，有 131 个软件包未被升级。
# 38 个包的 Installed-Size 合计约 12 MB
```

注意：出厂镜像的 apt 索引是空的（`/var/lib/apt/lists/` 下 0 个文件），直接 `apt install` 会报"没有可安装候选"，必须先 `sudo apt-get update`（实测下载约 51.5 MB 索引）。

两条路线的取舍：

| 维度 | 本文方案（udev + systemd） | 桌面原生方案（udisks2 栈） |
|---|---|---|
| 新增依赖 | 0（只用 udev/systemd/util-linux 自带） | 38 个包，约 12 MB |
| 触发链路 | udev → systemd service | thunar-volman → gvfs → udisksd（经 D-Bus） |
| 挂载点 | `/media/<卷标>`，固定可预期 | `/media/<用户>/<卷标>`，与桌面会话绑定 |
| 是否需登录桌面 | 不需要，开机即生效 | 需要，依赖会话 D-Bus 和 polkit 授权 |
| 侧边栏设备条目 | 有（随插拔实时出现/消失） | 有 |
| 右键弹出 / 自动播放 | 无 | 有 |
| 无桌面（纯命令行/Kiosk）场景 | 可用 | 不可用 |
| 升级风险 | 脚本随镜像，不受包管理影响 | `apt upgrade` 可能覆盖配置 |
| 适合 | 量产固件、工控机、无人值守 | 通用桌面发行版 |

对我们的场景（出厂镜像、多数设备无人值守、部分平台甚至不启动桌面），**前者更合适**：行为可预期、零依赖、出问题看一条 `journalctl -t usb-automount` 就能定位。真需要"右键弹出"这类桌面交互，再单独叠 udisks2 也不冲突——只是要记得把 `/media/usb0` 那套厂商规则停掉。

### 五、总结

**这次排查最有价值的收获，不是写出了能用的脚本，而是搞清楚了"为什么原来那套不行"。**

三条可以直接复用到其他项目的经验：

1. **`udev` 的 `RUN+=` 不是万能钩子，尤其不要在里面改系统状态。**
   这台机器上实测：worker 有 `cap_sys_admin`，但 `mount` 仍被 seccomp 白名单挡掉（`rc=32`）；把 seccomp 放开后能在 worker 里挂成功，可 `PrivateMounts=yes` 的私有命名空间又让主机完全看不到。**两道机制叠加，`RUN+` 里做挂载没有成功路径。** 正确姿势是 `ENV{SYSTEMD_WANTS}` 交给 service 做。凡是看到教程在 `RUN+=` 里调 `mount` 这类重量级命令，基本可以判定没在新系统上验证过。

2. **设备生命周期用 `BindsTo` 绑定，比 `ACTION=="remove"` 规则可靠。**
   硬拔、控制器复位、驱动 unbind 这些场景下，remove 事件可能来不及跑；而 `.device` 单元消失是内核层面的状态变化，systemd 一定会响应。我们实测硬拔 3 秒内完成卸载、无残留，靠的就是这一条。

3. **FAT/exFAT/NTFS 的权限必须在挂载参数里显式指定。**
   `uid`/`gid`/`umask` 三件套缺一不可。这类文件系统根本没有 Unix 权限位，"挂载成功但用户写不进"是最高频的误判，用户往往第一反应是"U 盘坏了"。

**本文的验证范围**（下面这些都是真机上跑过的，没跑过的不写）：

- **文件系统**：vfat 实盘两块（29.3G USB 3.0、97.7G USB 2.0）；ext4 用 loop 设备验证挂载、同名卷标去重、卸载幂等；
- **盘位组合**：两块盘同时插入、单盘拔插、换 USB 口重插；
- **异常路径**：硬拔（`authorized=0`）3 秒内自动卸载、重复卸载幂等、停用厂商规则后独立运行、日志无重复。

**两个使用上的限制，属于设计取舍而不是缺陷：**

- **加密盘 / LVM / RAID 成员主动跳过**：这类设备自动挂载没有实际意义，还有误操作风险，脚本里直接排除；
- **`DESKTOP_USER` 是写死的**：单用户设备够用；多用户机器需要按登录用户动态取值（可以从 `loginctl` 查当前活动的 seat），这是另一个话题。

**移植到其他平台**：udev 规则、systemd 服务、安装脚本都与 SoC 无关，需要改的只有 `DESKTOP_USER`——前提是目标系统也用 systemd，且内核带了对应文件系统的驱动。

最后留一份自查清单，方便在别的板子上照着重现：

```bash
# 1. 确认 udev 能识别到文件系统属性
udevadm info --query=property --name=/dev/sda1 | grep -E 'ID_BUS|ID_FS_TYPE|ID_FS_LABEL|ID_FS_UUID'
# 2. 确认服务被拉起（插盘后立即执行）
systemctl status 'usb-automount@*'
# 3. 确认挂载点与参数
lsblk -o NAME,FSTYPE,LABEL,MOUNTPOINT; mount | grep /media
# 4. 确认权限归属
ls -l /media/<卷标>
# 5. 拔盘后确认无残留
mount | grep /media; ls /media
```
