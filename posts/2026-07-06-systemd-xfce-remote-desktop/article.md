---
post_id: 514
title: "基于systemd的XFCE桌面底层接管与远程可视化教程"
date: 2026-07-06
updated: 2026-10-21
product: "EASY-EAI-Orin-Nano"
labels: [文件系统, 配置兼容]
status: published
views: 237
likes: 0
images: 23
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 基于systemd的XFCE桌面底层接管与远程可视化教程

### 一、 背景

在基于 RK3576 、RK3588平台的嵌入式 AI 开发中，Ubuntu 系统默认搭载了 XFCE 桌面环境，方便开发者进行早期的可视化操作。然而，当项目进入生产部署（Headless 模式）或进行极限性能压测时，图形化桌面（UI）及其底层的 X Server 会持续占用宝贵的内存（RAM）和 CPU 资源。为了将计算算力 100% 倾斜给核心的 AI 算法进程，我们需要掌握在命令行下安全、优雅地关闭和管理桌面系统的能力。

### 二、问题现象

在无屏幕（Headless）部署或远程 SSH 开发时，开发者通常面临以下三个痛点：

**（1）资源抢占**：通过 htop 观察到 Xorg、lightdm 或 xfdesktop 等进程常驻后台，白白消耗资源。

**（2）状态切换繁琐**：不知道如何根据需求，在“临时关闭桌面（测完即开）”和“永久禁用桌面（产线发货）”之间灵活切换。

**（3）无头管理困难**：关闭 HDMI 物理显示后，不知道如何调整系统分辨率，或者如何配置仅供远程调试的纯虚拟 VNC 桌面。

### 三、原因分析

在深入敲命令之前，我们需要理清 Linux 桌面环境的底层调用逻辑： XFCE 并不是一个可以直接通过 kill 命令干掉的单一进程，它依赖于**显示管理器（Display Manager, DM）**。在我们的固件中，这个 DM 就是 lightdm。lightdm 负责拉起底层的 X Server（Xorg）并提供登录界面。现代 Linux 采用 systemd 作为初始化系统。systemd 通过目标（Target）来管理系统的运行级别：

• graphical.target：图形化多用户模式（默认加载 lightdm）。

• multi-user.target：纯命令行多用户模式（不加载 UI）。 因此，掌控 XFCE 的本质，就是通过 systemctl 来接管 lightdm 服务和 systemd 的运行目标。

![image](./images/01.png)

### 四、XFCE启停操作

#### 核心操作：关闭与恢复 XFCE 桌面

**

![image](./images/02.png)

**

本文以RK3576举例，请通过[SSH](https://www.easy-eai.com/document_details/25/886)或[串口调试](https://www.easy-eai.com/document_details/25/885)终端执行以下操作。

**场景一：临时关闭（重启后失效，适用于单次性能压测）** 直接停止当前正在运行的 lightdm 服务。执行后，若接了物理屏幕，画面会立刻黑屏或退回终端登录符。

```c
# 立即终止桌面环境，释放资源
sudo systemctl stop lightdm

# 测试完毕后，想再次唤醒桌面
sudo systemctl start lightdm
```

**场景二：永久禁用（重启生效，适用于产品最终量产发货）** 通过修改 systemd 的默认启动目标，让内核启动完毕后直接停留在纯命令行模式，彻底阻断 UI 层的加载。

```c
# 方案 A：更改系统默认启动级别为纯命令行（推荐，最优雅安全）
sudo systemctl set-default multi-user.target

# 方案 B：直接禁用 lightdm 开机自启（备选）
sudo systemctl disable lightdm

# 【撤销操作】：如果产线需要返修排障，需要恢复开机进桌面
sudo systemctl set-default graphical.target
sudo systemctl enable lightdm
```

### 五、桌面远程显示拓展

![image](./images/03.png)

#### 拓展一、系统级显示控制与自启动屏蔽

当桌面环境存在或被屏蔽时，我们需要掌握底层显示参数的控制权。

**1. 命令行动态修改物理输出分辨率 (****xrandr****)**在不连接鼠标的情况下，如果物理屏幕显示比例异常，可以通过 SSH 强制修改。由于 SSH 终端本身没有附加显示器，**必须先指定****环境变量 ****DISPLAY=:0**，让命令指向本机的物理 HDMI 接口。

```c
# 指向本地主机的物理 HDMI 接口
export DISPLAY=:0

# 查看当前连接的显示设备及其支持的分辨率（注意：轻量级固件需先 apt install x11-xserver-utils）
xrandr

# 假设查看到的接口名为 HDMI-1，强制设置为 1080p，刷新率 60Hz
xrandr --output HDMI-1 --mode 1920x1080 --rate 60.00
```

![image](./images/04.png)

**2. 纯净的底层开机自启动（绕过 XFCE）**如果已经永久禁用了桌面，那么原本放在 ~/.config/autostart/下的 .desktop 脚本将不再执行。我们需要将 AI 业务程序注册为 systemd 服务。

```c
# 创建一个新的 systemd 服务文件
sudo vim /etc/systemd/system/easy_eai_app.service
```

写入以下内容（确保在系统网络和基础环境就绪后拉起你的程序）：

```c
[Unit]
Description=Easy-EAI Core AI Application
After=network.target

[Service]
Type=simple
User=root
# 替换为你的实际可执行文件路径
ExecStart=/home/rock/easy_eai_app
Restart=on-failure
RestartSec=5

[Install]
# 绑定到命令行运行级别，确保即使没有桌面也能自启
WantedBy=multi-user.target
```

![image](./images/05.png)

使其生效：

```c
sudo systemctl daemon-reload

sudo systemctl enable easy_eai_app.service
```

![image](./images/06.png)

清理xfce4进程：

```c
pkill -f xfce4
pkill -f startxfce4
```

*（注意：一定要执行，不然后续启动 MobaXterm 的 Session 会出现黑屏状态）*

打开MobaXterm，Remote environment选择Xfce4 desktop，即可直接在PC端控制板卡桌面系统

**

![image](./images/07.png)

**

**

![image](./images/08.png)

**

**

![image](./images/09.png)

**

此时，就已经成功在PC端远程到板卡的桌面系统啦！

#### 拓展二、无头模式下的远程调试机制

在 `lightdm` 被彻底关闭、HDMI 处于休眠状态时，如果我们仍需要进行图像算法的可视化调试，最优雅的方案是利用 MobaXterm 直连 RK3576 内存中的**虚拟VNC桌面**。这里我们采用**单行命令内联启动**的高阶技巧，直接绕过繁琐的配置文件。

**1. 板卡端（RK3576）配置与拉起虚拟服务** 通过[SSH](https://www.easy-eai.com/document_details/25/886)或[串口调试](https://www.easy-eai.com/document_details/25/885)登录板卡，执行以下操作：

（1）安装基础服务并设置密码

```c
# 更新apt
sudo apt update

# 安装AT-SPI 与 XFCE 全套依赖
sudo apt install -y at-spi2-core dbus-x11 xfce4-session xfce4-goodies

# 安装 TigerVNC 服务端
sudo apt install -y tigervnc-standalone-server

# 初始化 VNC 密码（仅首次运行需要，输入时密码不可见，View-only 建议选 n）
vncpasswd
```

**

![image](./images/10.png)

**

**（2）一键拉起 XFCE 虚拟桌面** 我们直接使用 `-xstartup` 参数强制指定启动 `/usr/bin/startxfce4`，免去手动配置脚本的烦恼：

启动 VNC 服务前需设置HOME环境变量：

```c
# 环境变量设置为 lmo 普通用户，不建议设置为 root 
export HOME=/home/lmo
```

![image](./images/11.png)

```c
# 启动 VNC 服务，端口设为 :1，分辨率锁定 720p 节省带宽
tigervncserver :1 -xstartup /usr/bin/startxfce4 -geometry 1280x720 -depth 24

# 关闭 VNC 服务
vncserver -kill :1
```

*

![image](./images/12.png)

*

*(极客提示：如果你连 XFCE 桌面都不想要，只想弹出一个极简的命令行终端用来显示 `cv::imshow`，可以将上面的 `/usr/bin/startxfce4` 替换为 `/usr/bin/xterm`，资源占用会降到最低！若启动VNC服务出现报错，跳转至《六、常见问题》中参考解决方案)*

至此，板卡端的 `5901` 端口（端口号 = 5900 + 显示端口号 1）已经开始持续对外广播桌面数据流。

**2. PC 端（MobaXterm）Tunneling配置**

板卡端配置好后，在你的 **Windows 宿主机**上打开 **MobaXterm**：

（1）打开 Tunneling 面板：点击上方 Tunneling 按钮

![image](./images/13.png)

（2）新建 Tunneling 配置：New SSH tunnel

![image](./images/14.png)

（3）配置 Tunneling 设置：

| 参数 | 含义 |
| --- | --- |
| <Forwarded port>（本地转发端口）：5901 | 本地PC用5091端口访问VNC |
| <Remote server>（远程机器内部地址）：localhost | 板卡的本地回环地址，指向本机 VNC 服务 |
| <Remote port>（远端 VNC 端口）：5901 | 你开的:1 VNC 对应 5901 端口 |
| <SSH server>（开发板局域网 IP）：板卡IP，例如（192.168.3.160） | 开发板局域网IP |
| <SSH login>（登录开发板用户名）：lmo | 开发板用户名 |
| <SSH port>（SSH 端口，默认不变）：22 | SSH端口号 |

****
****


****



****



****
``


****



****



****

完整填写示例

- Forwarded port：`5901`

- Remote server：`localhost`

- Remote port：`5901`

- SSH server：`192.168.1.160`（替换成你自己的 IP）

- SSH login：`lmo`

- SSH port：`22`

![image](./images/15.png)

配置完成后点击下方 Save 保存隧道规则

![image](./images/16.png)

（4）启动 Tunneling 隧道：

![image](./images/17.png)

*注：若想了解更多有关于 MobaXterm Tunneling 隧道的信息，请查阅博客[《MobaXterm Tunneling隧道功能详解》](https://developer.easy-eai.com/blog-content/525)*

**3. PC 端（MobaXterm）Session配置**

（1）新建会话：点击左上角的 Session 按钮

![image](./images/18.png)

（2）选择协议：在弹出的窗口顶部，选择 VNC 标签

![image](./images/19.png)

（3）填写网络参数：

- Remote hostname or IP address：填入 localhost

- Port：填入 5901（严格对应板卡上启动的 :1 桌面）

![image](./images/20.png)

（4）直连验证：点击 OK。在弹出的密码框中输入刚才 vncpasswd 设置的密码

![image](./images/21.png)

瞬间，一个完整、流畅的 RK3576 XFCE 桌面就会呈现在 MobaXterm 的窗口中！此时，你可以打开终端，输入 export DISPLAY=:1 后运行图像推理代码，画面会完美渲染在这个远程窗口中，而板卡物理层面依然保持最高效的“无屏省电”状态

![image](./images/22.png)

### 六、常见问题

#### 1. 执行 cv::imshow 或 xrandr 报错 "Can't open display" ?

因为纯命令行的 SSH 会话默认没有挂载显示器上下文。你必须在执行图像相关命令前声明环境变量

**解决方法：**

- 如果要输出到**物理 HDMI 屏幕**，先执行：`export DISPLAY=:0`

- 如果要输出到**虚拟 VNC 桌面**，先执行：`export DISPLAY=:1`

#### 2. VNC 连接时提示 "Connection refused" 或连接超时？

**解决方法：**

- 首先检查 PC 与 RK3576 是否在同一局域网（互相 ping 通）。

- 其次，在板卡端执行 `ps -ef | grep vnc` 确认虚拟桌面是否真的在运行。

- 最后，确认 MobaXterm 中填写的 Port 是 `5901`（对应 `:1`）而不是 5900。

#### 3. MobaXterm 连上 VNC 后只有灰屏/黑屏带个鼠标十字，看不到桌面？

**解决方法：**

- 通常是因为 `startxfce4` 启动失败或系统缺失组件。

- 请先在板卡端通过 `tigervncserver -kill :1` 杀掉异常进程，确保板卡上确已安装完整 XFCE 环境。

- 另外，确保没有其他物理桌面的残留进程卡死了底层的 X11 资源。

#### 4. 启动 VNC服务报段错误

![image](./images/23.png)

**解决方法：**

**步骤1：彻底清理残留进程 + 锁文件**

```c
# 1. 关闭占用:1的VNC服务
vncserver -kill :1

# 2. 强制杀死残留VNC/XFCE进程
pkill -f Xtigervnc
pkill -f xfce4
pkill -f startxfce4

# 3. 删除X显示锁文件（解决X server already running报错）
rm -rf /tmp/.X1-lock /tmp/.X11-unix/X1

# 4. 清理VNC旧日志pid文件
rm -rf ~/.vnc/*.log ~/.vnc/*.pid
```

**步骤2：安装缺失的依赖**

```c
# 安装无障碍总线、dbus、完整XFCE桌面
sudo apt install -y at-spi2-core dbus-x11 xfce4-session xfce4-goodies

# 修复可能损坏的XFCE组件
sudo apt reinstall xfce4-panel xfce4-session
```

### 七、总结

本文针对RK3576、RK3588嵌入式AI开发场景，解决Ubuntu系统XFCE桌面占用CPU、内存资源，挤占AI算法算力的问题，梳理了桌面启停管控、无头部署与远程调试的全套方案。系统依托lightdm显示管理器与systemd运行目标管控桌面，图形模式依赖graphical.target，纯命令行无头模式对应multi-user.target。

方案区分两类使用场景：临时停止lightdm服务可单次释放资源，适配性能压测，重启后恢复桌面；修改系统默认启动目标可永久禁用桌面，满足量产部署需求，且支持反向恢复操作。同时支持通过xrandr命令调整物理屏分辨率，配置systemd服务可实现无桌面状态下AI程序开机自启。

文章还介绍了无头模式下基于TigerVNC搭建虚拟桌面、搭配MobaXterm远程调试的方法，并针对性解决显示打开失败、VNC连接异常、桌面黑屏、服务段错误等常见问题，兼顾了设备极致性能释放与开发调试便利性。
