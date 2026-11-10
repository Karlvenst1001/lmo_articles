---
post_id: 670
title: "嵌入式板端 U 盘自动挂载：桌面环境自动挂载完整优化实现"
date: 2026-11-07
updated: 2026-11-07
product: "EASY-EAI-Monster"
labels: [硬件, 文件系统, 配置兼容, 底层开发]
status: published
views: 14
likes: 0
images: 12
source: https://developer.easy-eai.com/othersInfo/410
url: https://developer.easy-eai.com/blog-content/670
---

# 嵌入式板端 U 盘自动挂载：桌面环境自动挂载完整优化实现

### 前言

许多板端都自带 XFCE 桌面，但 U 盘插上后不会自动挂载，每次都要手动 `mkdir` + `mount`，使用很不方便。本文以 EASY-EAI-Monster（RK3588，Ubuntu 22.04 / kernel 6.1.141 / systemd 249）为例分析原因，并用 udev + systemd 实现自动挂载，零新增软件包，插盘即挂、拔盘即卸。

### 一、优化目的

手动挂载的流程大概是这样的：

```c
# 目标板，root
mkdir -p /media/udisk
mount /dev/sda1 /media/udisk
```

这三行在演示时没问题，落到真实使用场景里全是坑：

**设备名不固定**。这次是 `sda1`，下次插另一个口变 `sdb1`，同时插两块盘还会互换。用户不可能每次都去 `lsblk` 看一眼。

**文件系统要自己判断**。FAT32、exFAT、NTFS、ext4 的挂载参数完全不同，敲错了直接报 `wrong fs type`。

**权限归 root**。FAT 类文件系统没有 Unix 权限位，`mount` 之后文件属主是 root，桌面用户 `lmo` 只能读不能写——这一点最容易被忽略，用户会以为是"U 盘坏了"。

**多盘冲突**。写死一个挂载点，第二块盘必然挂不上。

**拔盘靠自觉**。忘了 `umount` 直接拔，FAT 分区的"未正常卸载"标志会被置上，下次挂载提示 `Volume was not properly unmounted`，严重时直接进只读。

本文的目标很明确：**插上即挂到 `/media/<卷标>`，拔掉自动卸载，不引入任何桌面依赖**。方案要能直接进量产镜像，而不是只在这台调试机上有效。

### 二、问题现象

#### 现象一：内核认了盘，用户态毫无反应。

插盘后 `lsblk` 能看到分区，但挂载点是空的，`df -h` 里也找不到，文件管理器的设备栏同样没有任何变化：

![image](./images/01.png)

```c
lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,UUID,MOUNTPOINT
```

![image](./images/02.png)

#### 现象二：会冒出一个 `/media/usb0` 目录，里面是U盘的文件

更迷惑的是：`df` 看不到它，可只要 `cd` 进去一次，`mount` 里就突然多了一条记录。

![image](./images/03.png)

![image](./images/04.png)

#### 现象三：插入第二块盘完全没反应

journal 里只留下一行：

```c
journalctl -n 20 --no-paper
```

![image](./images/05.png)

只能通过继续手动挂载的方式：

```c
mkdir -p /media/usb1
mount /dev/sdb1 /media/usb1
```

![image](./images/06.png)

#### 现象四：手动挂载成功了，桌面用户还是写不进

由于现象三，基础手动挂新盘操作，导致挂载参数**没有 `uid=1000,gid=1000`**，所以**全部文件**默认模拟为 `root:root`，普通用户 lmo 只有读权限，无法写入。

```c
mount | grep /media/usb1
```

![image](./images/07.png)

![image](./images/08.png)

### 三、原因分析

#### 1. 桌面挂载栈没有安装

XFCE 的"插盘自动挂载"由 thunar-volman → gvfs → udisks2 三级协作完成，最终由 udisksd 以 root 执行 mount。板上检查：

```c
dpkg -l | grep -E 'udisks|gvfs|thunar-volman'
（无输出——三个组件一个都没装）
```

内核识别到 /dev/sda1 后，用户态没有任何程序接手。

#### 2. 镜像内自动挂载逻辑不全

现象二和三说明板上并非完全没有自动挂载逻辑。翻 udev 规则目录能找到元凶：

```c
ls -l /lib/udev/rules.d/61-removable-disk-auto-mount.rules
-rw-rw-r-- 1 root root 2897  5月 31 17:32 /lib/udev/rules.d/61-removable-disk-auto-mount.rules

dpkg -S /lib/udev/rules.d/61-removable-disk-auto-mount.rules
dpkg-query: 没有找到与 ... 相匹配的软件包
```

规则逻辑问题分析如下：

（1）挂载点写死 `/media/usb0`，实测插第二块盘时，`systemd-mount` 直接退出码 1（就是现象三那行日志）——不是盘的问题，是挂载点已经被第一块盘的 autofs 单元占住了。

（2）`--automount=yes` 是惰性挂载，不是"自动挂载"。要等有进程访问 `/media/usb0` 才触发，所以 `lsblk` 里看不到，"感觉没挂载"。

（3）ext 分支在 udev 的 `RUN+=` 里直接调 `/bin/mount` 是不正确的，`systemd-udevd.service` 的 seccomp 白名单（`SystemCallFilter=@system-service ...`）不含 `mount`/`umount2`，调用直接返回 EPERM；就算放开 seccomp，worker 还跑在 `PrivateMounts=yes` 的私有挂载命名空间里，挂了主机也看不见（两层限制的复现脚本见 `exp_worker_caps.sh`）。厂商 vfat 分支"能用"，是因为 `systemd-mount` 走 D-Bus 委托 PID 1 挂载，绕开了这两个限制

### 四、解决步骤

共 4 个文件，各司其职：

****
****
****

``

``

``

``

``

| 文件 | 安装位置 | 作用 |
| --- | --- | --- |
| 99-usb-automount.rules | /etc/udev/rules.d/ | 匹配 USB 存储分区，请求 systemd 拉起服务 |
| usb-automount@.service | /etc/systemd/system/ | 模板服务，%i 为内核设备名 |
| usb-automount.sh | /usr/local/sbin/usb-automount | 挂载/卸载主逻辑 |
| install.sh | 不安装 | 一键安装、卸载、对已插入设备补发事件 |

#### 1. udev 规则

```c
# /etc/udev/rules.d/99-usb-automount.rules
# 只发请求，不执行 mount（原因见第二节）
ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="partition", \
    IMPORT{parent}="ID_BUS", ENV{ID_BUS}=="usb", ENV{ID_FS_TYPE}!="", \
    TAG+="systemd", ENV{SYSTEMD_WANTS}+="usb-automount@%k.service"

# 兼容"整盘直接格式化"的 U 盘（无分区表）
ACTION=="add", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", \
    ENV{ID_BUS}=="usb", ENV{ID_FS_TYPE}!="", \
    TAG+="systemd", ENV{SYSTEMD_WANTS}+="usb-automount@%k.service"
```

说明：分区设备本身不带 `ID_BUS`，需要 `IMPORT{parent}` 从父设备继承；本文件按字母序在 `60-persistent-storage.rules` 之后执行，此时 `ID_FS_TYPE` 等属性已由 blkid 填好。

#### 2. systemd 模板服务

```c
# /etc/systemd/system/usb-automount@.service
[Unit]
Description=U 盘自动挂载 /dev/%I
BindsTo=dev-%i.device        # 关键：生命周期绑定设备单元
After=dev-%i.device

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/usb-automount mount %i
ExecStop=/usr/local/sbin/usb-automount umount %i
TimeoutStartSec=30
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
```

`BindsTo=dev-%i.device` 是自动卸载的关键：设备从内核消失（拔出、异常掉线）时 systemd 自动停掉服务，触发 `ExecStop` 完成卸载——**不需要再写 `ACTION=="remove"` 的 udev 规则**。

#### 3. 挂载脚本

```c
#!/bin/bash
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

MOUNT_ROOT="/media"
DESKTOP_USER="lmo"                   # 按实际桌面用户修改
STATE_DIR="/run/usb-automount"       # 记录 设备名->挂载点，重启即清空
TAG="usb-automount"

DESKTOP_UID="$(id -u "$DESKTOP_USER" 2>/dev/null || echo 1000)"
DESKTOP_GID="$(id -g "$DESKTOP_USER" 2>/dev/null || echo 1000)"

log()  { logger -t "$TAG" -- "$*"; }   # 只走 logger，避免 journal 重复
warn() { logger -t "$TAG" -p user.warning -- "$*"; echo "[$TAG][warn] $*" >&2; }

udev_prop() {   # 从 udev 数据库取属性，与规则里的 ENV{} 同源
    udevadm info --query=property --name="$1" 2>/dev/null | sed -n "s/^$2=//p"
}

safe_name() {   # 卷标 -> 目录名：替换空白和特殊字符，保留中文
    local name="$1"
    name="${name//[[:space:]]/_}"; name="${name//\//_}"
    name="${name//:/_}"; name="${name//\"/_}"
    printf '%s' "${name:0:32}"
}

is_usb_device() {   # 只挂 USB 总线上的设备，防止误挂 eMMC
    local syspath
    syspath="$(readlink -f "/sys/class/block/$1" 2>/dev/null)" || return 1
    case "$syspath" in */usb*) return 0 ;; *) return 1 ;; esac
}

do_mount() {
    local kname="$1" dev="/dev/$1"
    local fstype label uuid name target i opts

    [ -b "$dev" ] || { warn "$dev 不存在，跳过"; return 0; }
    is_usb_device "$kname" || { warn "$kname 不是 USB 设备，跳过"; return 0; }

    grep -q "^$dev " /proc/mounts && { log "$dev 已挂载，跳过"; return 0; }

    fstype="$(udev_prop "$dev" ID_FS_TYPE)"
    label="$(udev_prop "$dev" ID_FS_LABEL)"
    uuid="$(udev_prop "$dev" ID_FS_UUID)"
    [ -n "$fstype" ] || { warn "$dev 无文件系统，跳过"; return 0; }

    case "$fstype" in   # 这几类不该由桌面自动挂载
        swap|crypto_LUKS|LVM2_member|linux_raid_member|iso9660|udf)
            warn "$dev 类型为 $fstype，跳过"; return 0 ;;
    esac

    # 挂载点命名：卷标优先，其次 UUID 前 6 位；重名依次加 -1、-2
    if [ -n "$label" ]; then name="$(safe_name "$label")"
    elif [ -n "$uuid" ]; then name="${uuid:0:6}"
    else name="$kname"; fi

    target="$MOUNT_ROOT/$name"; i=1
    while mountpoint -q "$target"; do
        target="$MOUNT_ROOT/$name-$i"; i=$((i + 1))
    done
    mkdir -p "$target" || { warn "创建 $target 失败"; return 1; }

    # FAT/exFAT/NTFS 无 Unix 权限位，用 uid/gid/umask 交给桌面用户
    case "$fstype" in
        vfat|msdos) opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000,shortname=mixed,utf8=1" ;;
        exfat)      opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000" ;;
        ntfs|ntfs3) opts="rw,uid=$DESKTOP_UID,gid=$DESKTOP_GID,umask=000,windows_names" ;;
        *)          opts="rw" ;;
    esac

    if ! mount -t "$fstype" -o "$opts" "$dev" "$target" 2>/dev/null; then
        # 常见于异常掉电后的脏分区，退一步只读挂载，至少能取数据
        warn "$dev 读写挂载失败，尝试只读"
        mount -t "$fstype" -o ro "$dev" "$target" 2>/dev/null \
            || { warn "$dev 挂载失败"; rmdir "$target" 2>/dev/null; return 1; }
    fi

    mkdir -p "$STATE_DIR"
    printf '%s\n' "$target" > "$STATE_DIR/$kname"
    log "已挂载 $dev($fstype, 卷标=${label:-无}) -> $target"
}

do_umount() {
    local kname="$1" state="$STATE_DIR/$1" target

    if [ -f "$state" ]; then
        target="$(cat "$state")"
    else
        # 无状态记录时按设备名在挂载表里兜底找一次
        target="$(awk -v d="/dev/$kname" '$1==d {print $2; exit}' /proc/mounts)"
        [ -n "$target" ] || { log "$kname 无挂载记录，跳过"; return 0; }
    fi

    if mountpoint -q "$target"; then
        umount "$target" 2>/dev/null || {
            # 设备已拔掉或有进程占用时，延迟卸载兜底
            warn "$target 正常卸载失败，改用延迟卸载"
            umount -l "$target" 2>/dev/null
        }
    fi
    rmdir "$target" 2>/dev/null
    rm -f "$state"
    log "已卸载 $kname ($target)"
}

case "${1:-}" in
    mount)  do_mount  "${2:-}" ;;
    umount) do_umount "${2:-}" ;;
    *) echo "用法: $0 mount|umount <设备名>" >&2; exit 2 ;;
esac
```

#### 4. 一键安装

```c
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

### 四、实测验证

```c
# HOST：把 4 个文件传到板卡同一目录
scp usb-automount.sh 99-usb-automount.rules usb-automount@.service install.sh \
    lmo@<板卡IP>:/userdata

# TARGET：一键安装（三个文件落位 + daemon-reload + 重载 udev 规则  + 把厂商规则改名为 .disabled 停用）
sudo bash ./install.sh

# TARGET：对已经插着的 U 盘立即生效（可选）
sudo bash ./install.sh --trigger
```

![image](./images/09.png)

安装完成后，插上 U 盘（USB 3.0、2.0 口各一块）：

```c
lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT | grep -v zram
```

![image](./images/10.png)

```c
systemctl status 'usb-automount@*' --no-pag
```

![image](./images/11.png)

```c
journalctl -t usb-automount -n 2 --no-pag
```

![image](./images/12.png)

### 五、总结

**udev 的 `RUN+=` 里不要做挂载这类重活**：seccomp 白名单和 `PrivateMounts=yes` 两道拦截，注定失败。正确姿势是 `ENV{SYSTEMD_WANTS}` 交给 systemd 服务

**自动卸载不用写 remove 规则**：服务用 `BindsTo=dev-%i.device` 绑定设备单元，设备消失时 systemd 自动触发 `ExecStop`

**FAT 类文件系统必须做用户映射**：`uid/gid/umask` 缺了，桌面用户就对挂载点只读

本文方案零新增依赖，其他 RK 系列 Linux 平台同样适用（需 systemd + 内核带对应文件系统驱动）。
