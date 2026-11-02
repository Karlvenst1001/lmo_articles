---
post_id: 377
title: "解密loop设备：Linux中的虚拟存储魔法"
date: 2025-12-06
updated: 2025-12-06
product: "EASY-EAI-Nano-TB"
labels: [驱动, 文件系统, EMMC/SD-CARD/FLASH, USB, 配置兼容]
status: published
views: 113
likes: 0
images: 7
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 解密loop设备：Linux中的虚拟存储魔法

## 1. 本文介绍

### 1.1 什么是 loop 设备？

在嵌入式开发或 Linux 系统管理中，你是否曾遇到过这样的命令：`sudo losetup /dev/loop7 /userdata/mydisk/udisk.img`，这个神秘的 `/dev/loop7`到底是什么？它在OTG 切换为U盘模式的过程中扮演着什么角色？让我们一探究竟。

loop 设备（循环设备）是Linux系统中的一种虚拟块设备，它能够将一个普通文件"伪装"成物理块设备。简单来说，就是让文件系统"认为"一个文件是一个真实的硬盘、U盘或其他存储设备。在使用之前，一个 loop 设备必须要和一个文件进行连接。这种结合方式给用户提供了一个替代块特殊文件的接口。因此，如果这个文件包含有一个完整的文件系统，那么这个文件就可以像一个磁盘设备一样被 mount 起来。之所以叫 loop 设备（回环），其实是从文件系统这一层来考虑的，因为这种被 mount 起来的镜像文件它本身也包含有文件系统，通过loop设备把它mount起来，它就像是文件系统之上再绕了一圈的文件系统，所以称为 loop。

### 1.2 loop 设备的工作原理

想象一下，你有一个1.6GB的镜像文件 `udisk.img`，它只是磁盘上的一个普通文件。当你执行：

`sudo losetup /dev/loop7 userdata/mydisk/udisk.img`

这时候：

1、Linux内核创建一个虚拟的块设备节点

2、将 `udisk.img`文件的内容映射到这个虚拟设备

3、之后所有对`/dev/loop7`的写读操作，都会透明的转换为对`udisk.img`文件的读写

![image](./images/01.png)

### 1.3 loop设备编号

Linux系统默认有8个预定义的loop设备（loop0-loop7），你可以在`/dev/`目录下看到它们：

`ls /dev/loop*`

![image](./images/02.png)

可能你会疑惑为什么通常都是使用 loop7 而不是 loop0 ？

1、避免冲突：系统可能已经使用了前几个 loop 设备

2、预留空间：loop7 通常是最后一个，使用它减少与系统其他部分的冲突

3、惯例：在一些嵌入式系统中，这是约定俗成的选择

### 1.4 检测已使用的loop设备

\# 查看当前使用的loop设备

`losetup -a` 或 `cat /proc/partitions | grep loop`

![image](./images/03.png)

![image](./images/04.png)

## 2. loop设备的应用

\# 创建镜像文件

`dd if=/dev/zero of=/userdata/mydisk/udisk.img bs=1M count=100`

![image](./images/05.png)

\# 格式化为 ext4 或 vfat

`mkfs.ext4 udisk.img` 或 `mkfs.vfat udisk.img`

![image](./images/06.png)

\# 挂载到 loop 设备

`sudo losetup /dev/loop7 /userdata/mydisk/udisk.img`

`sudo mount /dev/loop7 /mnt/udisk`

## 3. 常见问题

### 3.1 如何释放loop设备？

\# 1. 卸载文件系统

`sudo umount /mnt/udisk`

\# 2. 解除loop设备绑定

`sudo losetup -d /dev/loop7`

\# 3. 确认已释放

`losetup -a | grep loop7`

![image](./images/07.png)

### 3.2 "ioctl: LOOP_CLR_FD: 设备或资源忙"错误？

\# 检查哪个进程在使用

sudo apt install lsof 或 sudo apt install fuser

lsof | grep /dev/loop7 或 fuser -m /mnt/udisk
