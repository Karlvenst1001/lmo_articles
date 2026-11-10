#!/bin/sh
# ============================================================
# exp_worker_caps.sh — 一键诊断：udev event worker 里 mount 为什么失败
#
# 用法（目标板，root）：
#   sudo sh exp_worker_caps.sh
#
# 脚本自己完成：造 loop 设备 → 写临时 udev 规则（KERNEL 自动匹配实际
# loop 名）→ 触发 add 事件 → worker 把自己的现场（Uid/CapEff/Seccomp/
# 挂载命名空间 + 三种 mount 的结果）写到 /tmp/capdump.txt → 打印 → 清理。
#
# 结果解读：
#   - 默认配置下三个 mount 全部 rc=32 permission denied，而 CapEff 里含
#     cap_sys_admin
#     → 说明不是能力问题，是 seccomp 白名单（SystemCallFilter）里没有
#       mount/umount2
#   - 用 drop-in 把 SystemCallFilter= 置空并重启 udevd 后重跑，三个 mount
#     全部 rc=0，但主机 /proc/mounts 里看不到
#     → PrivateMounts=yes 的私有挂载命名空间隔离
#
# 排错提示：udev 的 RUN+ 执行失败不会报错给用户，只进 journal。
#   如果 /tmp/capdump.txt 没生成，查：journalctl -t systemd-udevd -n 20
# ============================================================
set -eu

[ "$(id -u)" = 0 ] || { echo "请用 root 运行：sudo sh exp_worker_caps.sh"; exit 1; }

DUMP=/tmp/capdump.txt
PROBE=/tmp/capdump_probe.sh
RULE=/etc/udev/rules.d/97-capdump.rules
LOOP=""

cleanup() {
    rm -f "$RULE"
    udevadm control --reload-rules 2>/dev/null || true
    [ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null || true
    rm -f /tmp/cap.img "$PROBE"
    rmdir /media/captest /media/tmptest /media/bindtest 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[1/4] 造 loop 测试设备"
dd if=/dev/zero of=/tmp/cap.img bs=1M count=20 status=none
mkfs.ext4 -q -L CAPTEST /tmp/cap.img
LOOP=$(losetup -f --show /tmp/cap.img)
NAME=${LOOP#/dev/}
echo "      实际设备: $LOOP（规则将使用 KERNEL==\"$NAME\"）"

echo "[2/4] 写 worker 现场采集脚本 + 临时 udev 规则"
cat > "$PROBE" <<'PROBE_EOF'
#!/bin/sh
DEV="$1"
{
    echo "== 身份/能力 =="
    grep -E 'Uid|Gid|CapEff|CapBnd|Seccomp|NoNewPrivs' /proc/self/status
    echo "worker_mnt_ns=$(readlink /proc/self/ns/mnt)"
    echo "host_mnt_ns=$(readlink /proc/1/ns/mnt)"

    echo "== 测试1：普通挂载 ext4 =="
    mkdir -p /media/captest
    mount -t ext4 "$DEV" /media/captest 2>&1
    echo "rc=$?"

    echo "== 测试2：挂 tmpfs（不涉及块设备）=="
    mkdir -p /media/tmptest
    mount -t tmpfs none /media/tmptest 2>&1
    echo "rc=$?"

    echo "== 测试3：bind 挂载（只改挂载表）=="
    mkdir -p /media/bindtest
    mount --bind /tmp /media/bindtest 2>&1
    echo "rc=$?"
} > /tmp/capdump.txt 2>&1
PROBE_EOF
chmod +x "$PROBE"

cat > "$RULE" <<RULE_EOF
ACTION=="add", KERNEL=="$NAME", RUN+="/bin/sh $PROBE /dev/$NAME"
RULE_EOF
udevadm control --reload-rules

echo "[3/4] 触发 add 事件，等 worker 执行"
udevadm trigger --action=add --sysname-match="$NAME"
sleep 3

echo "[4/4] worker 眼里看到的世界（$DUMP）"
echo "================================================"
cat "$DUMP"
echo "================================================"
echo "主机挂载表对照："
grep -E 'captest|tmptest|bindtest' /proc/mounts \
    || echo "  （主机看不到任何一项 —— worker 的挂载没有传播出来）"
echo
echo "现场已自动清理（规则/loop 设备/临时文件）。$DUMP 保留供查阅。"
