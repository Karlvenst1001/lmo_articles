---
post_id: 458
title: "虚拟内存的创建与监测"
date: 2026-05-14
updated: 2026-07-27
product: "EASY-EAI-Nano-TB"
labels: [文件系统]
status: published
views: 204
likes: 0
images: 23
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 虚拟内存的创建与监测

### 前言

物理内存就是开发板自带的真实运行内存（一般只有 512M/1G/2G），容量小、速度快。虚拟内存（Swap）就是把开发板的eMMC/闪存空余硬盘空间，拿来模拟当成内存用。当真实物理内存不够（比如编译代码爆满）时，系统会自动把暂时不用的数据挪到虚拟内存里，腾出物理内存给程序继续跑。它不用你手动调用，Linux 内核自动调度，相当于给小内存开发板临时扩容内存，解决编译卡死、内存溢出问题。

一句话总结：虚拟内存就是拿硬盘空间当内存用，给物理内存不够的板子兜底续命。

### 一、前置准备

在开始操作前，先确认3个关键前提：

#### 1. 获取root权限

串口或SSH登录RV1126B开发板，切换到root用户（没有root权限会提示权限不足）：

```c
su root
```

![image](./images/01.png)

#### 2. 确认存储空间

虚拟内存需要占用闪存（eMMC/SPI NAND）空间，建议预留≥1GB（根据物理内存调整），执行命令查看可用空间：

```c
df -h # 查看各分区可用空间
```

![image](./images/02.png)

#### 3. 查看当前内存状态

先看看物理内存和是否已有虚拟内存，执行命令：

```c
free -h # 人类可读格式查看内存/虚拟内存
```

![image](./images/03.png)

### 二、创建虚拟内存（两种方式，按需选择）

虚拟内存分为「临时创建」和「永久创建」，临时创建适合偶尔编译使用（重启后失效），永久创建适合长期需要虚拟内存的场景。

#### 1. 临时创建（立即生效，重启生效）

适合临时编译任务，用完可删除，不占用长期空间：

**（1） 创建Swap文件：以创建1GB虚拟内存为例（物理内存512MB建议设1GB，1GB物理内存建议设1~2GB），执行命令：**

\# 方法1：fallocate（推荐，速度快）

```c
fallocate -l 1G /swapfile
```

![image](./images/04.png)

\# 方法2：dd（fallocate不可用时用，速度慢但兼容性好）

```c
dd if=/dev/zero of=/swapfile bs=1M count=1024
```

![image](./images/05.png)

**（2） 设置安全权限，防止其他用户读写，避免系统安全风险：**

```c
chmod 600 /swapfile
```

![image](./images/06.png)

**（3） 格式化为Swap分区：**

```c
mkswap /swapfile
```

![image](./images/07.png)

**（4） 启用虚拟内存：**

```c
swapon /swapfile
```

![image](./images/08.png)

**（5） 验证是否生效：**

```c
free -h  # 看到Swap项有1GB即成功

swapon --show # 查看已启用的swap
```

![image](./images/09.png)

#### 2. 永久创建（重启自动加载，长期使用）

**（1） 完成临时创建的前 4 步（创建→权限→格式化→启用）**

**（2） 写入/etc/fstab文件（确保系统重启后自动挂载）：**

```c
# 编辑fstab文件

vim /etc/fstab

# 添加以下内容（末尾换行添加）

/swapfile none swap sw 0 0
```

![image](./images/10.png)

**（3） 验证fstab配置（无报错即代表配置正常）：**

```c
mount -a
```

![image](./images/11.png)

### 三、虚拟内存Swap监测

只要把Swap创建并开启成功，Linux系统会全自动使用虚拟内存，不用你额外配置、不用改编译命令，物理内存不够时系统自动把数据挪到虚拟内存里跑编译。

##### 1. 用top命令查看（实时监控，推荐）

top命令默认不显示Swap列，需要手动添加，步骤如下：

（1）启动实时监控：

```c
top
```

![image](./images/12.png)

（2）按f键进入字段选择模式（Fields）

![image](./images/13.png)

（3）使用↑↓方向键控制到SWAP字段，按d或空格可选中字段（选中后会显示* 标记）

![image](./images/14.png)

（4）Esc保存退出即可查看到SWAP列

![image](./images/15.png)

![image](./images/16.png)

##### 2. 用命令查看整体Swap使用情况

如果不想用top，也可以用以下命令快速查看Swap整体使用：

```c
# 查看整体内存和Swap使用
free -h
```

![image](./images/17.png)

```c
# 查看详细Swap信息

swapon --show
```

![image](./images/18.png)

```c
# 查看内核级Swap信息

cat /proc/meminfo | grep Swap
```

![image](./images/19.png)

### 四、卸载Swap

#### 1. 关闭Swap

```c
swapoff /swapfile
```

![image](./images/20.png)

#### 2. 删除fstab中的配置

```c
vim /etc/fstab # 删除/swapfile那一行
```

![image](./images/21.png)

#### 3. 删除Swap文件

```c
rm -f /swapfile
```

![image](./images/22.png)

### 五、注意事项

#### 1. Swap 大小建议

物理内存 ≤ 1GB：Swap 设为1~2GB（如 512MB 内存→1GB Swap）

物理内存 ＞ 1GB：Swap 设为物理内存的 1/2~1 倍（如 2GB 内存→1GB Swap）

#### 2. 闪存寿命保护

避免频繁使用 Swap（嵌入式闪存写入次数有限），仅在编译 / 大内存任务时启用

完成任务后可关闭 Swap：swapoff /swapfile

#### 3. 编译优化配合

仅靠 Swap 不够时，需结合编译参数限制线程数（RV1126B 四核，建议 - j2 或 - j1）

```c
make -j2  # 双线程编译，内存占用适中

# 或

make -j1  # 单线程编译，内存占用最低
```

#### 4. 内存释放技巧

```c
# 释放系统缓存（临时提升可用内存）

sync && echo 3 > /proc/sys/vm/drop_caches
```

![image](./images/23.png)
