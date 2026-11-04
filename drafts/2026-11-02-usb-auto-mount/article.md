---
post_id: null
title: "U 盘插上就能用：EASY-EAI-Monster 桌面环境自动挂载完整实现"
date: 2026-11-04
updated: 2026-11-04
product: "EASY-EAI-Monster"
labels: [文件系统, 配置兼容]
status: review
views: 0
images: 0
source: https://developer.easy-eai.com/othersInfo/410
url: ""
---

# U 盘插上就能用：EASY-EAI-Monster 桌面环境自动挂载完整实现

### 前言

公司多个平台的出厂镜像带 XFCE 桌面，但 U 盘插上后不会自动挂载，每次都要手动 `mkdir` + `mount`，使用很不方便。本文以 EASY-EAI-Monster（RK3588，Ubuntu 22.04 / kernel 6.1.141 / systemd 249）为例分析原因，并用 udev + systemd 实现自动挂载，**零新增软件包**，插盘即挂、拔盘即卸。

### 一、问题现象

1. 插上 U 盘，`lsblk` 能看到分区，但系统里没有任何挂载点，文件无法访问；
2. 出厂镜像其实自带一条挂载规则，但行为怪异：挂载点固定叫 `/media/usb0`，插第二块盘时直接失败：

```text
systemd-udevd[2583]: sdb1: Process '/usr/bin/systemd-mount ... /media/usb0'
    failed with exit code 1.
```

3. 手动挂载 FAT 格式的 U 盘后，文件属主是 root，桌面用户写不进去；
4. 拔盘全靠自觉，忘了 `umount` 容易给 FAT 分区留下脏标志。

### 二、原因分析

**1. 桌面挂载栈没有安装。** XFCE 的"插盘自动挂载"由 `thunar-volman` → `gvfs` → `udisks2` 三级协作完成，最终由 `udisksd` 以 root 执行 mount。板上检查：

```bash
$ dpkg -l | grep -E 'udisks|gvfs|thunar-volman'
（无输出——三个组件一个都没装）
```

内核识别到 `/dev/sda1` 后，用户态没有任何程序接手。

**2. 厂商规则是半成品。** `/lib/udev/rules.d/61-removable-disk-auto-mount.rules` 有三个缺陷：

- 挂载点写死 `/media/usb0`，多盘必冲突（现象 2 的报错就是它）；
- 用 `--automount=yes` 建 autofs，**惰性挂载**——插盘后不真正挂上，要等有进程访问 `/media/usb0` 才触发，所以 `lsblk` 里看不到，"感觉没挂载"；
- ext 分支在 udev 的 `RUN+=` 里直接调 `/bin/mount`，这条路是死的：`systemd-udevd.service` 的 seccomp 白名单（`SystemCallFilter=@system-service ...`）不含 `mount`/`umount2`，调用直接返回 EPERM；就算放开 seccomp，worker 还跑在 `PrivateMounts=yes` 的私有挂载命名空间里，挂了主机也看不见（两层限制的复现脚本见 `exp_worker_caps.sh`）。厂商 vfat 分支"能用"，是因为 `systemd-mount` 走 D-Bus 委托 PID 1 挂载，绕开了这两个限制。

**3. 正确做法。** udev 只负责"发请求"（`ENV{SYSTEMD_WANTS}` 拉起 systemd 服务），挂载动作由服务以 root 执行；FAT/exFAT/NTFS 没有 Unix 权限位，挂载时用 `uid/gid/umask` 把文件交给桌面用户。

### 三、实现步骤

共 4 个文件，各司其职：

| 文件 | 安装位置 | 作用 |
|---|---|---|
| `99-usb-automount.rules` | `/etc/udev/rules.d/` | U 盘分区出现时，请求 systemd 拉起挂载服务 |
| `usb-automount@.service` | `/etc/systemd/system/` | 模板服务，执行挂载/卸载，设备拔出时自动停止 |
| `usb-automount.sh` | `/usr/local/sbin/usb-automount` | 挂载/卸载主逻辑 |
| `install.sh` | 不安装 | 一键完成上面三步 + 重载配置 + 停用厂商规则 |

**1. udev 规则**

```bash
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

**2. systemd 模板服务**

```ini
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

**3. 挂载脚本**

```bash
#!/bin/bash
# /usr/local/sbin/usb-automount — 挂载点 /media/<卷标>，无卷标用 UUID 前 6 位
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

**4. 安装**

```bash
# HOST：把 4 个文件传到板卡同一目录
scp usb-automount.sh 99-usb-automount.rules usb-automount@.service install.sh \
    lmo@<板卡IP>:~/uam/

# TARGET：一键安装（三个文件落位 + daemon-reload + 重载 udev 规则
#         + 把厂商规则改名为 .disabled 停用）
sudo bash ~/uam/install.sh

# TARGET：对已经插着的 U 盘立即生效（可选）
sudo bash ~/uam/install.sh --trigger
```

### 四、验证

插上 U 盘（USB 3.0、2.0 口各一块）：

```bash
$ lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT | grep -v zram
sda1   29.3G  vfat         9B25-C  /media/9B25-C
sdb1   97.7G  vfat         7096-5  /media/7096-5

$ journalctl -t usb-automount -n 2 --no-pager
usb-automount: 已挂载 /dev/sda1(vfat, 卷标=无) -> /media/9B25-C
usb-automount: 已挂载 /dev/sdb1(vfat, 卷标=无) -> /media/7096-5
```

桌面文件管理器左侧设备栏实时出现对应条目，点进去可直接读写删除。

实测通过的项目：双 U 盘同时自动挂载；同名卷标自动变为 `<名字>-1`；桌面用户（uid=1000）直接读写 FAT 分区；**直接硬拔**，3 秒内自动卸载、不留挂载点，另一块盘不受影响；重新插入 4 秒内挂回同一目录。

### 五、总结

1. **udev 的 `RUN+=` 里不要做挂载这类重活**：seccomp 白名单和 `PrivateMounts=yes` 两道拦截，注定失败。正确姿势是 `ENV{SYSTEMD_WANTS}` 交给 systemd 服务；
2. **自动卸载不用写 remove 规则**：服务用 `BindsTo=dev-%i.device` 绑定设备单元，设备消失时 systemd 自动触发 `ExecStop`；
3. **FAT 类文件系统必须做用户映射**：`uid/gid/umask` 缺了，桌面用户就对挂载点只读。

本文方案零新增依赖，其他 RK 系列 Linux 平台同样适用（需 systemd + 内核带对应文件系统驱动）。
