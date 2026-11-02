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
