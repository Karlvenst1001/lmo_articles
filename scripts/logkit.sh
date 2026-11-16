#!/usr/bin/env bash
# logkit.sh — 串口/内核日志快速检索工具集（Git Bash / Linux 通用）
# 用法见同目录 README.md。source 本文件后使用 lg / lgc / seg / phase 四个函数。

# 依赖：bash、grep、sed、less、diff（均为系统自带，无第三方依赖）。

# lg 关键词 文件 —— 带行号、忽略大小写、高亮、分页浏览
#   示例: lg "fit magic" boot.log
lg() {
    [ $# -lt 2 ] && { echo "用法: lg <关键词(支持-E正则)> <日志文件>"; return 2; }
    grep -an -i --color=always -E "$1" "$2" | less -R
}

# lgc 关键词 文件 —— 同 lg，额外显示匹配行前后各 3 行上下文
#   示例: lgc "no bootable slot" boot.log
lgc() {
    [ $# -lt 2 ] && { echo "用法: lgc <关键词> <日志文件>"; return 2; }
    grep -an -i -C 3 --color=always -E "$1" "$2" | less -R
}

# seg 起始关键字 结束关键字 文件 —— 按起止关键字截取日志段（含首尾行）
#   示例: seg "U-Boot SPL" "Starting kernel" boot.log
seg() {
    [ $# -lt 3 ] && { echo "用法: seg <起始关键字> <结束关键字> <日志文件>"; return 2; }
    sed -n "/$1/,/$2/p" "$3"
}

# phase 文件 —— 打印启动日志的阶段索引（每级引导的行号），用于确定 seg 的区间
#   示例: phase boot.log
phase() {
    [ $# -lt 1 ] && { echo "用法: phase <启动日志文件>"; return 2; }
    grep -anE '^(DDR|U-Boot |NOTICE:  BL31|Starting kernel)' "$1"
}

# 纯串口日志常见坑的预处理：NUL 字节 → 加 -a；CRLF → 先 tr -d '\r'
#   示例: grep -an "DDR" boot.log
#         tr -d '\r' < boot.log > boot-lf.log
