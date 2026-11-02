---
post_id: 455
title: "eMMC存储擦除功能测试"
date: 2026-05-11
updated: 2026-05-11
product: "EASY-EAI-Nano-TB"
labels: [硬件, EMMC/SD-CARD/FLASH]
status: published
views: 37
likes: 0
images: 8
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# eMMC存储擦除功能测试

### 一、测试目的

验证对应平台板载eMMC是否支持标准TRIM硬件擦除功能，验证Linux下fstrim、blkdiscard擦除命令的可用性与适配性。通过擦除前后存储空间对比，判定eMMC擦除回收机制是否正常工作。

### 二、测试环境

硬件平台：EASY-EAI-NANO-TB（RV1126B）

存储介质：板载eMMC，设备节点/dev/mmcblk0

系统分区：根分区 /dev/mmcblk0p6，已挂载为系统根目录 /

操作系统：嵌入式 Linux

测试工具：fstrim、blkdiscard、dd、hexdump、df

### 三、基础原理说明

【eMMC TRIM擦除】：

闪存类存储无法像机械硬盘直接覆写，需先擦除空闲块再写入。TRIM指令用于通知 eMMC控制器回收已删除文件的空闲物理块，硬件自动擦除清零，提升后续写入性能。

【常用擦除命令区别】：

blkdiscard：裸设备层硬件擦除，直接操作分区物理扇区，已挂载正在运行的系统分区会提示 Device or resource busy，无法使用；

fstrim：文件系统层标准擦除，适配已挂载分区，安全下发 TRIM 指令，仅回收文件系统标记的空闲块，不影响系统运行。

【关键机制】：

fstrim不会擦除当前存在的文件，仅对已删除、文件系统释放的空闲空间做硬件擦除回收；若文件未删除直接执行擦除，存储空间和文件内容无变化，属于正常机制，非功能故障。

### 四、测试前置准备

创建专属测试目录，统一在该目录下执行测试：

`mkdir -p /opt/test`

`cd /opt/test`

### 五、详细测试实操步骤

#### 1. 生成测试占用文件

生成 100MB 随机数据测试文件，占用 eMMC 存储空间：

`dd if=/dev/urandom of=/opt/test/trim_test.bin bs=1M count=100`

![image](./images/01.png)

#### 2. 擦除前状态记录

查看分区存储空间占用，同时查看文件原始数据：

\# 查看磁盘占用

`df -h /`

![image](./images/02.png)

\# 查看文件原始十六进制内容

`hexdump -C /opt/test/trim_test.bin | head -10`

![image](./images/03.png)

若显示Command 'hexdump' not found，运行：

`apt install bsdextrautils`

![image](./images/04.png)

保存截图作为擦除前对比依据。

#### 3. 删除测试文件释放空间

删除文件，使文件系统将该部分空间标记为空闲可回收状态：

`rm /opt/test/trim_test.bin`

![image](./images/05.png)

#### 4. 执行 eMMC 硬件擦除

对根分区执行 TRIM 擦除，开启详细输出：

`fstrim -v /`

![image](./images/06.png)

命令无报错、输出修剪空间大小，代表TRIM指令已成功下发至eMMC控制器。

#### 5. 擦除后状态记录

再次查看分区存储空间变化：

`df -h /`

![image](./images/07.png)

保存截图作为擦除后对比依据，与擦除前做空间差异对比。

#### 6. 验证物理块已被硬件擦除

如果你想直接看到闪存块被清零，读取磁盘空闲未分配区域，会看到全是00 00 00，执行这个命令：

`dd if=/dev/mmcblk0p6 bs=1M skip=6000 count=10 | hexdump -C | head -10`

![image](./images/08.png)

#### 7. 测试结果判定标准

（1）执行 fstrim -v / 无报错，正常输出修剪容量 → TRIM 指令下发正常；

（2）擦除后分区空闲存储空间明显回升 → eMMC 硬件成功回收空闲块，擦除功能生效；

（3）blkdiscard 操作已挂载系统分区提示设备忙 → 属于系统保护机制，非硬件故障；

（4）未删除文件直接执行 fstrim，空间与数据无变化 → 为正常工作逻辑，不影响擦除功能判定。

### 七、常见问题说明

1. 为什么执行 fstrim 后文件内容没变、空间没变化？

文件未删除时，空间被文件系统占用，不会纳入空闲回收范围，TRIM只处理已释放的空闲块，只需先删除文件再擦除即可看到效果。

2. 为什么 blkdiscard 不能用？

/dev/mmcblk0p6为系统根分区，全程挂载运行，Linux 禁止裸工具直接读写擦除正在占用的分区，防止系统崩溃，仅可使用fstrim。

### 八、测试结论

eMMC 空闲块回收、硬件擦除机制工作正常，可正常完成闪存块擦除与空间回收，满足存储读写及长期稳定使用需求。

### 九、测试后清理

测试完成后清空测试目录，释放存储空间：

`rm -rf /opt/test/*`
