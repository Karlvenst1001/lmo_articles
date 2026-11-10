#!/bin/bash
# exp_unplug.sh — 模拟硬拔 / 重新插入，验证 BindsTo 自动卸载与重新挂载
set -u

PORT=$(udevadm info -q path -n /dev/sda | sed -n 's#.*/\([0-9][0-9.-]*\):[0-9.]*\(/.*\)*#\1#p')
PORT=$(basename "$PORT")
[ -n "$PORT" ] || { echo "找不到 sda 的 USB 端口"; exit 1; }
DEVPATH="/sys/bus/usb/devices/$PORT"
echo "sda 对应 USB 端口: $PORT  ($DEVPATH)"

show() {
    echo "--- 当前挂载 ---"
    mount | grep -E '/dev/sd[ab]1' || echo "（无）"
    echo "--- usb-automount 服务 ---"
    systemctl list-units 'usb-automount@*' --no-legend || echo "（无）"
}

echo
echo "=== 第 1 步：模拟硬拔（authorized=0）==="
echo 0 > "$DEVPATH/authorized"
sleep 3
show

echo
echo "=== 第 2 步：重新插入（authorized=1）==="
echo 1 > "$DEVPATH/authorized"
sleep 4
show

echo
echo "=== 关键日志 ==="
journalctl -t usb-automount -n 6 --no-pager 2>/dev/null || journalctl --no-pager -n 30 | grep -E 'usb-automount'
