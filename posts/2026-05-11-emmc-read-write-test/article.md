---
post_id: 454
title: "eMMC读写测试"
date: 2026-05-11
updated: 2026-06-30
product: "EASY-EAI-Nano-TB"
labels: [硬件, EMMC/SD-CARD/FLASH, 底层开发]
status: published
views: 69
likes: 0
images: 6
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# eMMC读写测试

使用dd命令测试1GB 文件真实读写速率，核心是绕过系统缓存（避免测试结果虚高）、适配嵌入式平台的存储（EMMC/SD卡/U盘）。

### 一、前期准备

#### 1. 确认测试目录

\# 创建测试目录（/opt是eMMC分区，别用/tmp（内存盘））

```c
mkdir -p /opt/test
```

\# 检查剩余空间（确保大于1GB）

```c
df -h /opt
```

#### 2. 工具说明

dd是Linux原生命令，系统默认自带，无需安装。

#### 3. 测试规则

（1）采用oflag=direct/iflag=direct绕过系统缓存，测试硬件真实读写速度；

（2）加入 conv=fdatasync 强制落盘，避免缓存虚高；

（3）统一以 1GB 数据量作为测试基准；

（4）所有速度以命令执行输出最后一行 MB/s 为准。

### 二、核心参数解释

| 参数 | 作用 |
| --- | --- |
| bs=1M | 单次读写块大小 |
| count=1024 | 读写块数 → 1M*1024=1GB |
| oflag/iflag=direct | 绕过系统缓存，测试真实硬件速率 |
| conv=fdatasync | 写入后强制同步磁盘，确保数据真正写入存储 |
| seek=$RANDOM | 随机位置写入 |
| skip=$RANDOM | 随机位置读取 |
| /dev/zero | 虚拟空文件（无 IO 开销，纯测速） |

****
****

### 三、eMMC顺序读写测试

#### 1. 测试纯内存写入速度

仅测试CPU/内存带宽，不读写硬件存储

```c
dd if=/dev/zero of=/dev/null bs=1M count=1024
```

![image](./images/01.png)

命令执行完毕后会输出速率，最后一列173MB/s就是写入速率。

#### 2. 测试纯内存读取速度

```c
dd if=test_1g of=/dev/null bs=1M count=1024
```

![image](./images/02.png)

命令执行完毕后会输出速率，最后一列180MB/s就是读取速率。

#### 3. 测试真实存储写入速率

向 eMMC 写入 1GB 文件，无缓存、真实硬件速度

```c
dd if=/dev/zero of=/opt/test/1g_test bs=1M count=1024 oflag=direct conv=fdatasync
```

![image](./images/03.png)

#### 4. 测试真实存储读取速率

读取刚写入的 1GB 文件，无缓存、真实硬件速度

```c
dd if=/opt/test/1g_test of=/dev/null bs=1M count=1024 iflag=direct
```

![image](./images/04.png)

#### 5. 清理测试文件

```c
rm /opt/test/1g_test
```

### 四、eMMC随机读写测试

#### 1. 测试规格

固定块大小：4KB

#### 2. 实操命令

\# 4KB 随机写入

```c
dd if=/dev/zero of=/opt/test/rand_test.bin bs=4k count=262144 oflag=direct conv=fdatasync seek=$RANDOM
```

![image](./images/05.png)

\# 4KB 随机读取

```c
dd if=/opt/test/rand_test.bin of=/dev/null bs=4k count=262144 iflag=direct skip=$RANDOM
```

![image](./images/06.png)

说明：eMMC 4KB 随机读写性能天然远低于顺序读写，数值偏低为硬件正常特性。

#### 3. 清理测试文件

```c
rm -rf /opt/test/*
```
