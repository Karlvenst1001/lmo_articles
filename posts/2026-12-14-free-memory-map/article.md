---
post_id: 732
title: "从 free 到 CMA：嵌入式 Linux 内存机制解析（上篇）"
date: 2026-12-14
updated: 2026-12-16
product: "EASY-EAI-Nano-TB"
labels: [文件系统, SYSTEM]
status: published
views: 6
likes: 1
images: 12
source: https://developer.easy-eai.com/othersInfo/410
url: https://developer.easy-eai.com/blog-content/732
---

# 从 free 到 CMA：嵌入式 Linux 内存机制解析（上篇）

### 一、简介

若 `free -h` 里 used 快贴满 total、free 只剩几十兆，问是不是要崩了。但事实是内存不是被“用光”，而是被**借走（缓存）**和**藏起来（预留）**了。

这句话在 EASY-EAI-Nano-TB 上可以直接验证。2 GB 的板子，`MemTotal` 只报 1990 MiB；空闲时 used 才 96 MiB，可把一个大文件读一遍，`Cached` 立刻从 48 MB 涨到 254 MB——那 200 MB 是从 free 里“借”走的，随时能还。

本文用 RV1126B 实机数据，把 `free` 的每一列、内存的压力分级、以及那块“看不见的预留”（CMA）一次讲清。文中所有数字均为本板实测，设备名为 `mmcblk0`、内核 6.1.141。如【图1】所示，同一块 1990 MiB 内存里，used 是真在用、buff/cache 是借出去的、free 是还没人碰，CMA 则是 free 里被圈起来的一块。

![image](images/blob_20261210152637.png)

【图1】

### 二、理论解释

#### 1. 反直觉之一：空闲内存是浪费的内存

内存和磁盘不一样。磁盘空着就空着，内存空着就是浪费——反正闲着，内核会把没用的页拿去缓存文件内容，让下次读文件直接命中内存。

所以 `used` 高不是异常，是设计如此。真正该警惕的是 `free` 长期接近 0 **且** `available` 也低。

RV1126B 上的实测能把这件事坐实：读 200 MiB 文件后，`Cached` 从 48780 kB 涨到 254076 kB，`MemFree` 从 1898052 kB 掉到 1694184 kB，而 `MemAvailable` 几乎没动（1935720 → 1937616 kB）。缓存是“借”的，不是“花”的。

#### 2. 逐列拆 free

```c
free -h
```

![image](images/1_20261210151831.png)

- `used`：真正被进程占住、不能挪作他用的内存

- `free`：完全没人碰的空闲页。这一列小，不代表内存不够

- `buff/cache`：借给文件缓存和块设备元数据的部分，**可回收**

- `shared`：tmpfs、共享内存这类

- `available`：内核估算的"还能给新进程多少"，已把可回收缓存算进去——**选型、排查都看这一列**

Swap 这板子是 zram（压缩内存盘，`zram0` 256 MiB），不是真磁盘，别拿它当 eMMC 上的 swap 分区理解

#### 3. 反直觉之二：压力是分级升级的

“没崩”和“不会崩”是两回事。内存紧张时，内核不是一步就杀进程，而是四级升级：

**1. 回收缓存**：丢掉干净的页缓存，业务无感

**2. 回收可回收 slab**：清 dentry/inode 缓存，业务无感

**3. 直接回收**：进程自己卡在分配上等回收，能感到卡顿

**4. OOM killer**：真没辙了，按 oom_score 挑进程杀

如【图2】所示：

![image](images/blob_20261210152615.png)

【图2】

所以 free 见底不必然崩 —— 只要还停在 1~2 级，那些“用掉”的内存随时能收回来。客户看到 used 高又没崩，多半就在这一档。

#### 4. RV1126B 独有的那一层：CMA

这是“2 GB 只认到 1.7 G”“内存看着够却分配失败”的真正答案。CMA（Contiguous Memory Allocator，连续内存分配器）是给需要大块**物理连续**内存的硬件留的。Linux 的页是散的，但 ISP 抓一帧、VPU 编一路，硬件要的是一整块连续内存，散页喂不进去。

RV1126B 实测 `CmaTotal` 48 MiB，而且是**两块**：

````

``````

| 区域 | 大小 | 来源（实测 / 源码） |
| --- | --- | --- |
| 内核默认 CMA | 16 MiB | CONFIG_CMA_SIZE_MBYTES=16，dmesg cma: Reserved 16 MiB at 0xbe800000 |
| Rockchip DMA 堆 CMA | 32 MiB | rk-dma-cma.c 默认 SZ_32M，dmesg cma: Reserved 32 MiB at 0xb9c00000 |

第二块由 Rockchip 自建的 `rk-dma-heap-cma` 管理，可用 cmdline `rk_dma_heap_cma=32M@0x地址` 调整。两块都在启动早期从 memblock 划走，随后又还给伙伴系统、计入 `MemTotal`——所以它在 free 里既不算 used 也不算独立 free，**空闲时混在 free 里，被占时从 free 里消失**。

![image](images/03-cma-path_20261210153003.png)

【图3】

如上【图3】，设备树 reserved-memory 划出连续区，内核 CMA 与 Rockchip DMA 堆两条路径分别供传统 DMA 与 MPP/NPU 使用，合计 48 MiB。这就是“看不见的那块”：判断它够不够，看 `CmaTotal`/`CmaFree`，不看 free。`free` 还有 1.6 GB 时，ISP 连抓 12M RAW 仍可能失败——按 RAW10 算，单帧 4000×3000×10bit ≈ 15 MB，48 MiB 只够三个 buffer，再来一路就分不出来。

### 三、板上验证

以下命令均在 TARGET（板卡）执行，只读为主：

#### 1. 总容量

```c
cat /proc/meminfo | grep -E 'MemTotal|MemFree|MemAvailable|Cached|CmaTotal|CmaFree|SwapTotal'
```

![image](images/2_20261210165331.png)

#### 2. 物理容量

```c
sudo -i
grep 'System RAM' /proc/iomem
grep -i reserved /proc/iomem
```

![image](images/3_20261210170539.png)

#### 3. CMA 预留

```c
dmesg | grep -i cma
```

![image](images/4_20261210155411.png)

两行 Reserved：16 MiB @0xbe800000、32 MiB @0xb9c00000

#### 4. 缓存可回收

##### 4.1 造文件并回到干净基线

`dd` 把 200 MiB 写进 eMMC；紧跟着的 `drop_caches` 把写文件时产生的缓存丢掉， 让接下来的“读”从同一条干净基线开始。这一步是 root 操作，只丢干净页，不写进业务脚本。

```c
mkdir ~/memtest && cd ~/memtest
dd if=/dev/zero of=iotest.bin bs=1M count=200; sync
sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
```

![image](images/8_20261210172129.png)

##### 4.2 读之前 —— 基线

```c
free -h
echo '--- meminfo before ---'
grep -E 'MemFree|MemAvailable|Cached' /proc/meminfo
```

![image](images/5_20261210172203.png)

##### 4.3 读一遍文件，读之后 —— 缓存涨、free 掉、available 不动

```c
cat iotest.bin > /dev/null
sync
```

就是这一句 `cat` 把 200 MiB 读进页缓存。不加 `time` 也能看到效果；想留耗时证据可用 `time cat iotest.bin > /dev/null`。

```c
free -h
echo '--- meminfo after ---'
grep -E 'MemFree|MemAvailable|Cached' /proc/meminfo
```

![image](images/6_20261210172246.png)

三行对照就是文章那句“Cached 从 48780 涨到 254076、MemFree 从 1898052 掉到 1694184、 MemAvailable 几乎没动”的直接证据。**available 不动 = 这 200 MB 是可回收的，随时能还**。

##### 4.4 再 drop 一次 —— 把内存“还回去”

`Cached` 掉回 ~48 MB、`MemFree` 涨回 ~1.8 GB，与 6.2 的基线基本一致。证明缓存是“借”的不是“花”的。

```c
sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
free -h
grep -E 'MemFree|Cached' /proc/meminfo
```

![image](images/7_20261210172315.png)

#### 5. system heap 分配 64 MB 不碰 CMA

**dma_heap_alloc.c 脚本如下：**

```c
// dma_heap_alloc.c — 通过 dma-heap 分配大块 DMA 缓冲，观察 CmaFree/MemFree 变化
// 编译（TARGET）: gcc -O2 -o dma_heap_alloc dma_heap_alloc.c
// 用法: ./dma_heap_alloc [heap_path] [size_MB] [count]
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/dma-heap.h>

static void meminfo(const char *tag)
{
    FILE *f = fopen("/proc/meminfo", "r");
    char line[256];
    printf("  [%-10s]", tag);
    if (!f) { printf("(no meminfo)\n"); return; }
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, "MemFree:", 8) || !strncmp(line, "MemAvailable:", 13) ||
            !strncmp(line, "CmaTotal:", 9) || !strncmp(line, "CmaFree:", 8)) {
            line[strcspn(line, "\n")] = 0;
            printf(" %s |", line);
        }
    }
    printf("\n");
    fclose(f);
}

int main(int argc, char **argv)
{
    const char *heap = (argc > 1) ? argv[1] : "/dev/dma_heap/system";
    size_t mb = (argc > 2) ? (size_t)atol(argv[2]) : 8;
    int n = (argc > 3) ? atoi(argv[3]) : 6;
    int fds[64];
    int cnt = 0;

    printf("heap=%s  block=%zuMB  count=%d\n", heap, mb, n);
    meminfo("before");

    for (int i = 0; i < n && i < 64; i++) {
        int hfd = open(heap, O_RDWR | O_CLOEXEC);
        if (hfd < 0) { printf("open(%s) fail: %s\n", heap, strerror(errno)); break; }

        struct dma_heap_allocation_data d;
        memset(&d, 0, sizeof d);
        d.len = mb << 20;
        d.fd_flags = O_RDWR | O_CLOEXEC;

        if (ioctl(hfd, DMA_HEAP_IOCTL_ALLOC, &d) < 0) {
            printf("alloc #%d FAIL: %s\n", i + 1, strerror(errno));
            close(hfd);
            break;
        }
        close(hfd);

        void *p = mmap(NULL, d.len, PROT_READ | PROT_WRITE, MAP_SHARED, d.fd, 0);
        if (p == MAP_FAILED) {
            printf("alloc #%d ok(fd=%u) but mmap fail: %s\n", i + 1, d.fd, strerror(errno));
        } else {
            memset(p, 0xA5, d.len);   /* 触碰页面，确保真正落地 */
            munmap(p, d.len);
            printf("alloc #%d ok  fd=%u  len=%lluKB\n", i + 1, d.fd,
                   (unsigned long long)(d.len >> 10));
        }
        fds[cnt++] = (int)d.fd;
        meminfo("after");
    }

    printf("== holding %d blocks, 共约 %d MB ==\n", cnt, cnt * (int)mb);
    meminfo("holding");
    printf("(退出即释放)\n");
    for (int i = 0; i < cnt; i++) close(fds[i]);
    return 0;
}
```

##### 5.1 编译脚本

```c
cd ~/memtest
vim dma_heap_alloc.c         # 创建脚本
chmod 777 dma_heap_alloc.c         # 设置权限
gcc -O2 -o dma_heap_alloc dma_heap_alloc.c         # 编译
```

##### 5.2 运行 —— 分 8 块、每块 8 MB，共 64 MB

```c
./dma_heap_alloc /dev/dma_heap/system 8 8
```

![image](images/9_20261211093154.png)

一个关键的实测反直觉：用 `/dev/dma_heap/system` 分配 64 MB 缓冲，`MemFree` 掉了 64 MB，`CmaFree` 却纹丝不动（49072 kB 不变），NPU 跑 mobilenet 推理也一样不碰 CMA。**不是所有分配都吃 CMA **—— 用户态 system heap、小模型推理走的是普通页；真正吃 CMA 的是走 `rk-dma-heap-cma` 的 MPP 编码、ISP 抓图这类大块连续 DMA。

### 四、总结

看 `available`，不看 `free`，`free` 小只是缓存借走了。判断大块 DMA 是否吃紧，看 `CmaFree`，不看 free。free 低不是病，`available` 低 + 直接回收 + OOM 才是。2 GB 认到 1.9 GB 属正常：约 56 MiB 被保留区与内核拿走；CMA 48 MiB 是“先扣后还”的专用额度。

那这些借走内存的缓存到底从哪来、为什么读一个文件第二次能快十几倍？见下一篇《从 read() 到 eMMC：Linux 块 I/O 栈与页缓存机制解析（下篇）》。
