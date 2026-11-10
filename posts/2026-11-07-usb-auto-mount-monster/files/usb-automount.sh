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
