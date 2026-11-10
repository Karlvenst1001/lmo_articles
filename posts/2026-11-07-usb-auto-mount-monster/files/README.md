# USB 自动挂载 — 文件使用说明

## 文件清单

| 文件 | 用途 |
|---|---|
| `usb-automount.sh` | 挂载/卸载主逻辑。安装后位于 `/usr/local/sbin/usb-automount`，**不用手动运行**，由 systemd 服务调用 |
| `99-usb-automount.rules` | udev 规则。安装后位于 `/etc/udev/rules.d/`，负责在 U 盘插入时"喊"systemd 拉起服务 |
| `usb-automount@.service` | systemd 模板服务。安装后位于 `/etc/systemd/system/`，真正执行挂载；设备拔出时自动停止并卸载 |
| `install.sh` | 一键安装/卸载器。只在本目录运行，本身不安装到系统 |
| `exp_worker_caps.sh` | 诊断脚本（文章"原因分析"用）：验证 udev worker 里 mount 被拒的两层原因，可独立运行，与本方案无依赖 |
| `exp_runtest.sh` / `exp_unplug.sh` | 排查过程用的历史实验脚本，可忽略 |

## 使用方式（二选一）

### 方式一：一键安装（推荐）

```bash
# 1. 把本目录 4 个文件传到板卡同一目录
# 2. 在板卡上：
sudo bash install.sh              # 安装
sudo bash install.sh --trigger    # （可选）对已插着的 U 盘立即生效
sudo bash install.sh --uninstall  # 卸载，恢复原状
```

install.sh 会自动：安装 3 个文件到系统路径 → `daemon-reload` + 重载 udev 规则 → 把厂商自带的
`61-removable-disk-auto-mount.rules` 改名为 `.disabled`（避免其写死的 `/media/usb0` 与本方案冲突）。

### 方式二：手动安装

```bash
sudo install -m 0755 usb-automount.sh      /usr/local/sbin/usb-automount
sudo install -m 0644 99-usb-automount.rules /etc/udev/rules.d/
sudo install -m 0644 usb-automount@.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo udevadm control --reload-rules
# 别忘了停用厂商规则（若存在）：
sudo mv /lib/udev/rules.d/61-removable-disk-auto-mount.rules{,.disabled}
```

## 安装后

- 修改桌面用户：编辑 `/usr/local/sbin/usb-automount` 里的 `DESKTOP_USER="lmo"`
- 插上 U 盘即自动挂载到 `/media/<卷标>`（无卷标用 UUID 前 6 位，重名加 `-1`）
- 排查问题看日志：`journalctl -t usb-automount -n 20`
