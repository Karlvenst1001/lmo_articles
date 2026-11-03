#!/bin/sh
# ============================================================
# exp_worker_caps.sh — 查清 udev worker 里为什么 mount 不成立
#
# 用法（目标板，root）：
#   1) 把本脚本放到 /tmp/capdump.sh 并 chmod +x
#   2) 造一个 loop 设备：
#        dd if=/dev/zero of=/tmp/cap.img bs=1M count=20 status=none
#        mkfs.ext4 -q -L CAPTEST /tmp/cap.img
#        losetup -f --show /tmp/cap.img      # 假设输出 /dev/loop2
#   3) 写一条临时 udev 规则：
#        echo 'ACTION=="add", KERNEL=="loop2", RUN+="/bin/sh /tmp/capdump.sh /dev/%k"' \
#            > /etc/udev/rules.d/97-capdump.rules
#        udevadm control --reload-rules
#        udevadm trigger --action=add --sysname-match=loop2
#   4) sleep 2; cat /tmp/capdump.txt
#   5) 清理：删规则 + udevadm control --reload-rules + losetup -d
#
# 结果解读：
#   - 默认配置下三个 mount 全部 rc=32 permission denied，而 CapEff 里含 cap_sys_admin
#     → 说明不是能力问题，是 seccomp 白名单里没有 mount/umount2
#   - 用 drop-in 把 SystemCallFilter= 置空后，三个 mount 全部 rc=0，
#     但主机 /proc/mounts 里看不到 → PrivateMounts=yes 的命名空间隔离
# ============================================================
DEV="${1:-/dev/loop0}"

{
    echo "== 身份/能力 =="
    grep -E 'Uid|Gid|CapEff|CapBnd|Seccomp|NoNewPrivs' /proc/self/status
    echo "apparmor_label=$(cat /proc/self/attr/current 2>/dev/null)"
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
