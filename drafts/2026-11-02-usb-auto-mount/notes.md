# 素材笔记：U 盘自动挂载（EASY-EAI-Monster / RK3588）

## 实测环境（2026-11-02）
| 项目 | 值 |
|---|---|
| 设备树 compatible | `rockchip,rk3588-monster`、`rockchip,rk3588` |
| 主机名 | `EASY-EAI-MONSTER` |
| 系统 | Ubuntu 22.04.5 LTS (jammy) |
| 内核 | 6.1.141 aarch64 |
| PID1 | systemd 249 (249.11-0ubuntu3.21) |
| 桌面 | XFCE 4.16 + LightDM + Xorg |
| 访问方式 | ssh lmo@192.168.21.186（免交互：SSH_ASKPASS） |

测试 U 盘：
- aigo U210（USB 3.0，3535:6310）→ sda1，29.3G，vfat，无卷标，UUID 9B25-CAB7
- 另一块（USB 2.0，346d:5678）→ sdb1，97.7G，vfat，无卷标，UUID 7096-532F

## 根因之一：桌面挂载栈缺失
```
dpkg -l：udisks2 / gvfs / thunar-volman 全部未安装
```
XFCE 自动挂载链路：thunar-volman → gvfs-udisks2-volume-monitor → udisksd（root 执行 mount）。
缺失时内核只生成 /dev/sda1，无人接手。

## 根因之二：厂商自带规则是半成品（重大发现）
`/lib/udev/rules.d/61-removable-disk-auto-mount.rules`（2026-05-31 放置，非任何 dpkg 包所有）：
- vfat/exfat/ntfs → `RUN+="/usr/bin/systemd-mount -o ... --no-block --automount=yes --collect /dev/%k '/media/usb0'"`
- ext2/3/4 → `RUN+="/bin/mount -t ext4 ... /media/usb0"`（纯 mount！）
- remove → `systemd-umount '/media/usb0'`

三个缺陷（均已实测坐实）：
1. **写死单一挂载点 /media/usb0**：第二块盘 systemd-mount 退出码 1（journal 实录），
   `sdb1: Process '/usr/bin/systemd-mount ... /media/usb0' failed with exit code 1`
2. **--automount=yes 是惰性 autofs**：插盘后不真正挂载，要等有进程"踩进" /media/usb0 才触发
   （journal 实录：访问后出现 "Mounting /media/usb0..." → "Mounted /media/usb0"）。
   所以 lsblk/df 平时看不到挂载点 → 用户体感"没挂载"
3. **ext 分支在 RUN+= 里直接 mount**：实测 rc=32 permission denied。
   2026-11-03 分层复测（`files/exp_worker_caps.sh`）修正了此前的判断：
   - worker **有** cap_sys_admin（CapEff=0x1f7fdffffff），不是能力问题；
   - 第一道拦截是 seccomp：`SystemCallFilter=@system-service @module @raw-io bpf`，
     白名单里没有 mount/umount2（`systemctl show systemd-udevd -p SystemCallFilter | tr ' ' '\n' | grep -cxE 'mount|umount2'` → 0）；
     tmpfs、bind 挂载同样 rc=32，证明与块设备权限无关；
   - 第二道是命名空间：drop-in 置空 SystemCallFilter 后三个测试全 rc=0，
     但主机 /proc/mounts 无记录（worker mnt ns 4026533382 ≠ host 4026531841，PrivateMounts=yes）。
   结论：两层叠加，RUN+ 里做挂载无成功路径。此前"systemd 243 起剥 CAP_SYS_ADMIN"的说法不成立，已从文章删除。

## 我们的方案（files/ 目录）
- `99-usb-automount.rules`：匹配 ENV{ID_BUS}=="usb"（分区用 IMPORT{parent} 从父设备继承），
  设 `ENV{SYSTEMD_WANTS}+=usb-automount@%k.service`——udev 只发请求，不干活
- `usb-automount@.service`：模板服务，`BindsTo=dev-%i.device` 绑定设备生命周期，
  设备消失 → systemd 自动停服务 → ExecStop 卸载，无需单独 remove 规则
- `usb-automount.sh`：挂到 /media/<卷标>（无卷标用 UUID 前 6 位，重名加 -1/-2）；
  vfat/exfat/ntfs 按 uid/gid=1000 挂载；失败退只读；状态文件 /run/usb-automount/<kname>
- `install.sh`：一键安装，自动停用厂商规则（.disabled 后缀可恢复）

## 实验记录（全部在真机上完成）
| # | 实验 | 结果 |
|---|---|---|
| 0 | loop 盘逻辑验证（挂载/去重/卸载/幂等/模拟拔盘） | 全部通过 |
| 1 | 插入双 U 盘，端到端自动挂载 | sda1→/media/9B25-C，sdb1→/media/7096-5，服务 active |
| 2 | lmo 用户直接读写 U 盘文件 | 通过（uid=1000/gid=1000 生效，fmask/dmask 000） |
| 3 | RUN+=/bin/mount 命名空间实验 | rc=32 permission denied，主机无痕迹（坐实不能在 RUN 里 mount） |
| 4 | 厂商 autofs 行为 | 访问 /media/usb0 才挂载；同盘出现双挂载点 |
| 5 | authorized=0 模拟硬拔 | 3 秒内自动卸载、无残留；sdb1 不受影响 |
| 6 | authorized=1 重新插入 | 4 秒内重新挂到同一目录 |
| 7 | 停用厂商规则后独立运行 | 再次拔插正常，/media/usb0 不再生成 |
| 8 | 日志去重（log 只走 logger） | 通过 |
| 9 | udev worker 分层诊断（2026-11-03） | worker 有 cap_sys_admin；mount/tmpfs/bind 全 rc=32（seccomp）；放开 seccomp 后 rc=0 但主机不可见（PrivateMounts） |
| 10 | udisks2 方案体量（apt -s 模拟） | 38 个包、Installed-Size 合计约 12 MB；出厂镜像 apt 索引为空，update 下载 51.5 MB |
| 11 | eMMC 是否会被误挂 | `mmcblk0` 无 ID_BUS 属性，不匹配规则 |
| 12 | 换 USB 口后挂载点 | 跟 UUID 走，路径不变（sda1/sdb1 互换后仍分别挂 7096-5 / 9B25-C） |

journal 关键证据行：
```
systemd-udevd[2583]: sdb1: Process '/usr/bin/systemd-mount ... /media/usb0' failed with exit code 1.
usb-automount[3042]: 已卸载 sda1 (/media/9B25-C)          ← BindsTo 触发 ExecStop
usb-automount[3080]: 已挂载 /dev/sda1(vfat, 卷标=无) -> /media/9B25-C
```

## vfat 挂载实测选项（内核 6.1.141）
```
/dev/sda1 on /media/9B25-C type vfat (rw,relatime,uid=1000,gid=1000,fmask=0000,dmask=0000,
allow_utime=0022,codepage=936,iocharset=utf8,shortname=mixed,utf8,errors=remount-ro)
```
dmesg 提示：`FAT-fs: utf8 is not a recommended IO charset for FAT filesystems, filesystem will be case sensitive!`
—— utf8=1 可用但内核提示 FAT 将区分大小写，文章里值得展开一句（codepage=936 是内核默认）。

## 待办 / 可选验证
- [ ] exFAT / NTFS 实盘验证（内核驱动都在 /proc/filesystems，脚本逻辑同 vfat 分支，风险低）
- [ ] 整盘无分区（superfloppy）场景：规则已覆盖（DEVTYPE=="disk" 分支），无实物未测
- [ ] Thunar 桌面侧边栏显示（需 gvfs；无 gvfs 时只能手动浏览 /media）——文章对比节说明
- [ ] udisks2 方案的包体/依赖量化（apt-get -s install udisks2 gvfs 模拟）

## 文章结构备忘（实战型）
1. 背景：多平台带 XFCE 桌面，U 盘需手动 mkdir+mount
2. 现象：插盘 lsblk 有设备无挂载点；偶发 /media/usb0 空目录；第二块盘完全无反应
3. 原因分析：a) 桌面挂载栈缺失 b) 厂商规则三缺陷（重点：RUN+=/bin/mount 的命名空间+caps 问题）
4. 解决步骤：我们的方案（rules/service/script/install）+ 逐步验证记录
5. 对比：自研方案 vs udisks2 桌面栈
6. 总结：udev 与 systemd 的分工、事件驱动挂载的通用设计
