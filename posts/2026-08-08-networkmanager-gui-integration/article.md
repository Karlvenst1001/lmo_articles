---
post_id: 572
title: "NetworkManager整合网络图形化界面"
date: 2026-08-08
updated: 2026-10-23
product: "EASY-EAI-Monster"
labels: [文件系统, 环境搭建, ETHERNET, 配置兼容]
status: published
views: 113
likes: 0
images: 5
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# NetworkManager整合网络图形化界面

### 一、背景

在基于 RK3588 平台的 Ubuntu 22.04 XFCE 桌面环境中，系统默认采用了基于 `netplan` 搭配 `systemd-networkd` 的网络管理架构。这种架构虽然在纯命令行（Server端）下极为轻量高效，但当我们需要在图形化桌面下进行网络调试或连接 WiFi 时，却面临着极大的不便。

### 二、问题现象

系统启动进入 XFCE 桌面后，右上角的系统托盘区域缺失网络状态图标。开发者无法通过鼠标点击来直观地查看当前 IP 地址、切换有线网络状态或扫描连接 WiFi，一切操作都被迫回到终端下通过命令执行，严重影响了图形化环境下的开发效率。

### 三、原因分析

在 Ubuntu 体系中，Netplan 只是一个配置前端，它可以在底层挂载不同的“渲染器（Renderer）”。 默认的 `networkd` 渲染器是没有图形前端守护进程的。要让桌面托盘显示出大家熟悉的网络管理图标（nm-applet），我们必须将 Netplan 的底层渲染器平滑切换为兼容桌面级的 `NetworkManager`。同时，由于底层的解析服务 `systemd-resolved` 也需要一并剥离，我们必须妥善处理 DNS 解析配置文件（`resolv.conf`）的软链接问题，否则极易引发“能 ping 通 IP 但无法解析域名”的断网 Bug。

### 四、解决步骤

以下是保姆级的完整切换流程，请在具备 `sudo` 权限的终端中按顺序执行：

#### 1. 安装 NetworkManager 与图形组件

首先更新软件包列表并安装图形化网络管理核心组件：

```c
sudo apt update

sudo apt install network-manager network-manager-gnome
```

**

![image](./images/01.png)

**

**注**：其中 `network-manager-gnome` 提供 XFCE 托盘图标的支持。

#### 2. 修改 Netplan 配置文件

```c
# 查看 netplan 目录下的配置文件
ls /etc/netplan
```

**

![image](./images/02.png)

**

我们需要逐个编辑位于 `/etc/netplan/` 目录下的硬件网络配置文件：

```c
sudo vim /etc/netplan/50-eth0-init.yaml

sudo vim /etc/netplan/51-eth1-init.yaml

sudo vim /etc/netplan/52-wlan0-init.yaml

sudo vim /etc/netplan/61-mobile0-init.yaml
```

在上述**每一个**文件中，找到 `renderer: networkd` 这一行，将其修改为 `renderer: NetworkManager`（保留原有的静态 IP 或 DHCP 配置不变，仅修改 renderer 字段即可）。

![image](./images/03.png)

![image](./images/04.png)

#### 3. 停止并禁用旧版网络服务

为了防止服务冲突，我们需要彻底停止并禁用旧网络服务：

```c
# 停止服务
sudo systemctl stop systemd-networkd systemd-resolved

# 禁用自启
sudo systemctl disable systemd-networkd systemd-resolved
```

#### 4. 启动新服务并应用配置

开机自启并立刻启动 NetworkManager 服务：

```c
sudo systemctl enable --now NetworkManager
```

随后应用 Netplan 配置使刚才的 YAML 修改生效：

```c
sudo netplan generate

sudo netplan apply
```

此时，请务必查看 NM 运行状态，必须显示 active (running)：

```c
systemctl status NetworkManager
```

#### 5. 重建 DNS 配置文件（极其关键）

由于我们禁用了 `systemd-resolved`，原本指向该服务的 `/etc/resolv.conf` 软链接已经失效。我们必须先将其物理删除，再重新建立静态配置：

```c
# 1. 删除旧的软链接 
sudo rm /etc/resolv.conf 

# 2. 新建并编辑静态配置文件 
sudo vim /etc/resolv.conf
```

在打开的文件中，填入以下公共 DNS 地址并保存退出：

```c
nameserver 114.114.115.115
nameserver 8.8.8.8
```

**

![image](./images/05.png)

**

#### 6. 安装 XFCE 面板指示器并重启

最后，为了确保网络图标能完美嵌入任务栏，安装 XFCE 的指示器插件：

```c
sudo apt install xfce4-indicator-plugin -y
```

执行 `sudo reboot` 重启开发板。重启进入系统后，熟悉的网络图标就会自动出现在右上角的系统托盘中了！

```c
sudo reboot
```

### 五、总结

网络后端的切换看似仅是一行 `renderer` 字段的修改，但其牵扯到系统服务状态更替和 DNS 解析的底层逻辑。在嵌入式 Linux 开发中，对于纯 Server 形态的部署，我们依然推荐保持轻量级的 `networkd`；但如果产品交付形态包含完整的桌面交互（如一体机、智能终端），那么迅速切回 `NetworkManager` 则是提升用户体验的最佳实践。
