---
post_id: 582
title: "嵌入式指南：U-Boot 命令行下常用指令速查"
date: 2026-08-18
updated: 2026-08-20
product: "EASY-EAI-Nano-TB"
labels: [文件系统, UBOOT]
status: published
views: 65
likes: 0
images: 15
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 嵌入式指南：U-Boot 命令行下常用指令速查

### 一、背景

当嵌入式开发板上电，倒计时结束或被手动打断启动流程后，串口终端上会出现孤零零的 `=>` 提示符。对于许多刚接触底层的开发者来说，没有 UI，没有 `ls`，没有熟知的 Linux 文件系统，这往往会让人无法下手。

但实际上，**U-Boot（Universal Boot Loader）**不仅是拉起操作系统内核的桥梁，更是工程师验证硬件连通性（如点亮 RAM、连通网络、驱动 eMMC）的根本。 本文精选了在日常开发、排障和产线验证中最核心的 10 个 U-Boot 硬核指令。掌握它们，让你在面对任何“裸机”时都不再迷茫。

### 二、核心指令速查全景图

| 指令大类 | 核心指令 | 作用描述 | 常见场景 |
| --- | --- | --- | --- |
| 环境变量 | printenv | 打印当前系统所有环境变量 | 查看 IP 配置、审查内核启动参数 (bootargs) |
| 环境变量 | setenv | 设置、修改或删除特定变量 | 临时修改服务器 IP 或动态更改内核传参 |
| 环境变量 | saveenv | 将内存中的环境变量固化至介质 | 确保网络配置等参数重启后依然生效 |
| 内存硬件 | md | 读取特定物理内存或寄存器地址的值 | 验证 RAM 状态、直接读取 GPIO 寄存器引脚电平 |
| 内存硬件 | mw | 向特定物理内存或寄存器写入数值 | 强制拉高/拉低 GPIO 电平进行硬件短路排查 |
| 网络调试 | ping | 发送 ICMP 请求测试底层网络连通性 | 验证网口驱动挂载情况与网线物理连接 |
| 网络调试 | tftp | 通过 TFTP 协议将远程文件拉取至内存 | 无需频繁拔插 SD 卡烧录，实现网络秒传内核镜像 |
| 存储介质 | mmc info | 打印当前选中的 eMMC 或 SD 卡硬件参数 | 排查系统无法识别存储卡、容量识别缺损等异常 |
| 存储介质 | mmc part | 打印当前 eMMC 或 SD 卡的底层分区表 | 洞悉原厂分区架构，区分引导区与根文件系统 |
| 存储介质 | fatls | 打印特定介质 FAT 分区下的文件列表 | 确认设备树或内核文件是否真的存在于 Boot 分区 |
| 存储介质 | ext4ls | 打印特定 EXT4 分区下的文件列表 | 不启动内核，直接查看 Linux 目录结构 |
| 存储介质 | ext4load | 将 EXT4 分区中的特定文件读取到内存 | 将设备树或内核镜像从硬盘搬运到 RAM 中 |

****
****
****
****



``

``



``





``





``





``





``





``





``





``





``





``





``

### 三、指令详解与实战案例

#### 1. 环境变量

环境变量决定了 U-Boot 从哪里寻找内核、如何配置网络。

- **`printenv` (简写 `pri`)** 直接输入回车会刷出海量配置，通常我们需要指定变量名进行精准查询。

```c
# 查看最终传递给 Linux 内核的启动参数指令
=> printenv bootargs
bootargs=storagemedia=emmc androidboot.storagemedia=emmc androidboot.mode=normal
```

![image](./images/01.png)

（极客解析： 在 RV1126B 平台上，你会发现 Linux 参数里带有 `androidboot`。这是因为瑞芯微 SDK 底层复用了成熟的 Android 引导架构，上述输出明确锁定了主存储介质为 `emmc`。）

- **`setenv` (简写 `set`) 与 `saveenv` (简写 `save`)** 用于新建、修改或删除变量。修改后通常用 `saveenv` 固化。

```c
=> setenv ipaddr 192.168.3.100
=> setenv serverip 192.168.3.173
=> saveenv
Saving Environment to nowhere...
```

![image](./images/02.png)

**nowhere记录（Environment to nowhere）：** 看到 `nowhere` 不要慌，这是正常的。很多厂家的 U-Boot（包括瑞芯微）默认开启了 `CONFIG_ENV_IS_NOWHERE` 来保护 Flash 分区，防止用户误写覆盖 Bootloader。这意味着你 `setenv` 的 IP 地址**仅在本次不断电的情况下有效**。

#### 2. 硬件调试

在没有操作系统时，直接读写物理地址是排查硬件最快的方法。但这也是极其危险的操作！

- **`md` (Memory Display)** 按十六进制显示内存内容，通常搭配长度后缀 `.l`（长字，32位）。

- **`mw` (Memory Write)** 直接向安全的物理地址覆写数值。

```c
# 安全读取物理内存 0x40200000 连续 4 个长字的数据
=> md.l 0x40200000 4

# 向安全内存地址写入数据 0x12345678 
=> mw.l 0x40200000 0x12345678
```

**

![image](./images/03.png)

**

**实战踩坑记录（致命的 Data Abort）：** 如果你盲目输入 `md.l 0x00000000 4`，试图读取零地址。由于该地址未映射或被 TrustZone 严格保护，会直接触发 CPU 总线异常，出现如下报错并强制重启： `"Synchronous Abort" handler, esr 0x96000007...` `Exception from a Data abort...` `### ERROR ### Please RESET the board ###`

**正确姿势**：通过执行 `bdinfo` 或 `printenv kernel_addr_r` 可以查明，RV1126B 预留给用户的安全起始 DRAM 内存地址是 `0x40200000`。

```c
bdinfo
```

![image](./images/04.png)

```c
printenv kernel_addr_r
```

![image](./images/05.png)

#### 3. 网络调试

通过网络从 PC 宿主机拉取文件，能极大提升底层开发效率。

- **`ping`**

```c
=> ping 192.168.3.173
```

*注意：在 U-Boot 下通常只能由开发板主动发起 `ping` 去探测 PC，PC 宿主机往往无法 `ping` 通开发板。*

![image](./images/06.png)

- **`tftp` (等同于 `tftpboot`) **将**宿主机 TFTP 目录下**的文件，直接下载到**开发板指定的物理内存地址**。

```c
=> tftp 0x40200000 uboot.img
```

**

![image](./images/07.png)

**

**实战踩坑记录（运行显示 T T T T）：** 如果你看到 `Loading: T T T T T T T T T T` 并提示 `Retry count exceeded`，这代表**网络超时**。原因可能是 PC 端的 Windows 防火墙拦截了 UDP 69 端口，或者 PC 端的 TFTP 软件根本没开。

![image](./images/08.png)

报错解决方案：

（1）PC端（虚拟机）关掉电脑防火墙，确认 IP 正确后再次执行。

① 防火墙放行 UDP 69 端口

```c
sudo ufw allow 69/udp
sudo ufw reload
```

![image](./images/09.png)

![image](./images/10.png)

（2）虚拟机运行 TFTP 服务器（tftpd‑hpa）

① 安装软件

```c
sudo apt update
# tftpd‑hpa服务端，tftp‑hpa是本机测试客户端
sudo apt install -y tftpd-hpa tftp-hpa
```

② 设置权限

```c
sudo chmod 755 /srv/tftp
```

③ 修改配置文件

```c
sudo vim /etc/default/tftpd-hpa
```

完整配置复制下面覆盖：

```c
TFTP_USERNAME="tftp"
TFTP_DIRECTORY="/srv/tftp"
TFTP_ADDRESS=":69"
# --secure 锁定根目录；--create开启上传；-v打印日志排错
TFTP_OPTIONS="--secure -v"
```

④ 启动并开机自启服务

```c
sudo systemctl enable --now tftpd-hpa
# 查看运行状态
sudo systemctl status tftpd-hpa
```

⑤ 确认测试文件存放位置

把测试传输的文件放到 `/srv/tftp`

![image](./images/11.png)

#### 4. 存储探测与加载

找不到文件系统或无法挂载根目录，通过以下三步进行板载储存的排查。

**（1）`mmc info` (查物理硬件)**

显示当前激活的存储设备（如 eMMC）的物理容量、总线位宽、Block 长度与接口频率等底层指标。常用于排查 eMMC 虚焊或容量识别异常。

```c
=> mmc info
```

**

![image](./images/12.png)

**

**（2）`mmc part` (查逻辑分区)**

它是底层开发的“透视镜”，能直接打印出存储介质的真实分区表。

```c
=> mmc part
```

![image](./images/13.png)

**（3）`ext4ls` 与 `ext4load` (探查与搬运文件)**

```c
# 不启动内核，直接查看第 4 个分区 (rootfs) 下的根目录完整结构
=> ext4ls mmc 0:4

# 将 ext4 分区内的某个文件（例如设备树），安全读取到我们的 DRAM 内存中
=> ext4load mmc 0:4 0x40200000 /boot/rv1126-board.dtb
```

**

![image](./images/14.png)

**

**实战踩坑记录（认清裸分区）：** 很多开发者习惯执行 `fatls mmc 0:1`，然后遭遇 `** Unrecognized filesystem type **` 报错。从上面的 `mmc part` 结果可以清晰得知：第 1 个分区(`uboot`) 和第 3 个分区(`boot`) 是纯粹的 **Raw 裸数据分区**，并非文件系统。包含标准 Linux 目录树的，是第 4 个分区 `rootfs`。

![image](./images/15.png)

### 四、总结

U-Boot 命令行虽然缺乏绚丽的图形交互界面，但它遵循着极其严谨的底层硬件控制逻辑。 当你能够通过 `bdinfo` 探明安全内存，通过 `mmc part` 洞穿分区迷雾，并利用 `tftp` 跨越网络超时、行云流水地将固件拉取到 RAM 中时，你就不再是对着报错抓狂的新手，而是真正跨过了嵌入式底层大门的极客。
