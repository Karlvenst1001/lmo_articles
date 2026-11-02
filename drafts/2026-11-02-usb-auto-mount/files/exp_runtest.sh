#!/bin/bash
# exp_runtest.sh — 验证：udev RUN+= 里执行的 mount 是否对主机可见
# 原理：systemd-udevd.service 带 PrivateMounts=yes，event worker 在私有挂载命名空间运行。
# 若 mount 真的对主机可见，/media/runtest 会出现在 /proc/mounts；反之只有 worker 自己"挂成功"。
set -u

RULE=/etc/udev/rules.d/98-exp-runmount-test.rules
LOG=/tmp/runtest-mount.log

echo "== [1] 准备 ext4 loop 设备 =="
dd if=/dev/zero of=/tmp/exp.img bs=1M count=100 status=none
mkfs.ext4 -q -L EXPTEST /tmp/exp.img
LOOPDEV=$(losetup -f --show /tmp/exp.img)
echo "loop 设备: $LOOPDEV"

echo "== [2] 写入临时 udev 规则（纯 RUN+ 挂载）=="
cat > "$RULE" <<EOF
ACTION=="add", KERNEL=="$(basename "$LOOPDEV")", RUN+="/bin/sh -c 'mkdir -p /media/runtest; /bin/mount /dev/$(basename "$LOOPDEV") /media/runtest > $LOG 2>&1; echo mount_rc=\$? >> $LOG'"
EOF
udevadm control --reload-rules

echo "== [3] 触发 add 事件 =="
udevadm trigger --action=add --sysname-match="$(basename "$LOOPDEV")"
sleep 3   # RUN+ 是异步的，等 worker 跑完

echo "== [4] 结果判定 =="
echo "--- worker 命名空间内的 mount 输出 ---"
cat "$LOG" 2>/dev/null || echo "(规则没被执行)"
echo "--- 主机命名空间挂载表 ---"
if grep -q "runtest" /proc/mounts; then
    grep runtest /proc/mounts
    echo "结论：主机可见（假设被推翻）"
elif grep -q "mount_rc=32" "$LOG" 2>/dev/null; then
    echo "结论：RUN+= 里的 mount 直接被拒绝（rc=32, permission denied）。"
    echo "原因：systemd 243 起 udev event worker 不再持有 CAP_SYS_ADMIN，"
    echo "且 systemd-udevd 带 PrivateMounts=yes —— 就算 caps 被放开，"
    echo "worker 里的挂载也只存在于私有命名空间，主机同样看不到。"
else
    echo "结论：worker 内 mount 成功但主机不可见 —— PrivateMounts 隔离坐实"
fi

echo "== [5] 清理 =="
rm -f "$RULE"
udevadm control --reload-rules
losetup -d "$LOOPDEV" 2>/dev/null
rm -f /tmp/exp.img "$LOG"
rmdir /media/runtest 2>/dev/null
echo "清理完成"
