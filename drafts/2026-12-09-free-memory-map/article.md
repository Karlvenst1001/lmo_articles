---
post_id:
title: "内存都去哪了：free 显示快满了，为什么没崩？"
date: 2026-12-09
updated: 2026-12-09
product: "EASY-EAI-Nano-TB"
labels: [底层开发, 文件系统]
status: draft
planned: 2026-12
---

# 内存都去哪了：free 显示快满了，为什么没崩？

### 一、简介

客户发来的截图通常是 `free -h` 里 used 快贴满 total、free 只剩几十兆，问是不是要崩了。先给结论：内存不是被"用光"，而是被**借走（缓存）**和**藏起来（预留）**了。

这句话在 EASY-EAI-Nano-TB 上可以直接验证。2 GB 的板子，`MemTotal` 只报 1990 MiB；空闲时 used 才 96 MiB，可把一个大文件读一遍，`Cached` 立刻从 48 MB 涨到 254 MB——那 200 MB 是从 free 里"借"走的，随时能还。

本文用 RV1126B 实机数据，把 `free` 的每一列、内存的压力分级、以及那块"看不见的预留"（CMA）一次讲清。文中所有数字均为本板实测，设备名为 `mmcblk0`、内核 6.1.141。

![图1：内存地图——看得见的占用与看不见的预留](images/01-memory-map.png)

*图1：同一块 1990 MiB 内存里，used 是真在用、buff/cache 是借出去的、free 是还没人碰，CMA 则是 free 里被圈起来的一块。*

### 二、解释理论

#### 1. 反直觉之一：空闲内存是浪费的内存

内存和磁盘不一样。磁盘空着就空着，内存空着就是浪费——反正闲着，内核会把没用的页拿去缓存文件内容，让下次读文件直接命中内存。

所以 `used` 高不是异常，是设计如此。真正该警惕的是 `free` 长期接近 0 **且** `available` 也低。

RV1126B 上的实测能把这件事坐实：读 200 MiB 文件后，`Cached` 从 48780 kB 涨到 254076 kB，`MemFree` 从 1898052 kB 掉到 1694184 kB，而 `MemAvailable` 几乎没动（1935720 → 1937616 kB）。缓存是"借"的，不是"花"的。

#### 2. 逐列拆 free

```
# TARGET（板卡）
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           1.9Gi        96Mi       1.6Gi       1.4Mi       262Mi       1.8Gi
Swap:          255Mi          0B       255Mi
```

- `used`：真正被进程占住、不能挪作他用的内存。
- `free`：完全没人碰的空闲页。这一列小，不代表内存不够。
- `buff/cache`：借给文件缓存和块设备元数据的部分，**可回收**。
- `shared`：tmpfs、共享内存这类。
- `available`：内核估算的"还能给新进程多少"，已把可回收缓存算进去——**选型、排查都看这一列**。

Swap 这板子是 zram（压缩内存盘，`zram0` 256 MiB），不是真磁盘，别拿它当 eMMC 上的 swap 分区理解。

#### 3. 内存地图四块

把 free 的几列落到一张图上（图1）：used 是"真在用"、buff/cache 是"借出去的"、free 是"还没人碰"，而 CMA 是 free 里被圈起来备用的一块。前三块随负载此消彼长，第四块只在特定硬件要内存时才动。

#### 4. 反直觉之二：压力是分级升级的

"没崩"和"不会崩"是两回事。内存紧张时，内核不是一步就杀进程，而是四级升级：

1. **回收缓存**：丢掉干净的页缓存，业务无感。
2. **回收可回收 slab**：清 dentry/inode 缓存，业务无感。
3. **直接回收**：进程自己卡在分配上等回收，能感到卡顿。
4. **OOM killer**：真没辙了，按 oom_score 挑进程杀。

![图2：内存压力四级阶梯](images/02-pressure-ladder.png)

*图2：压力是逐级升级的，停在 1~2 级时 free 见底也不会崩；到 3~4 级才影响业务。*

所以 free 见底不必然崩——只要还停在 1~2 级，那些"用掉"的内存随时能收回来。客户看到 used 高又没崩，多半就在这一档。

#### 5. RV1126B 独有的那一层：CMA

这才是"2 GB 只认到 1.7 G""内存看着够却分配失败"的真正答案。

CMA（Contiguous Memory Allocator，连续内存分配器）是给需要大块**物理连续**内存的硬件留的。Linux 的页是散的，但 ISP 抓一帧、VPU 编一路，硬件要的是一整块连续内存，散页喂不进去。

RV1126B 实测 `CmaTotal` 48 MiB，而且是**两块**：

| 区域 | 大小 | 来源（实测 / 源码） |
|---|---|---|
| 内核默认 CMA | 16 MiB | `CONFIG_CMA_SIZE_MBYTES=16`，dmesg `cma: Reserved 16 MiB at 0xbe800000` |
| Rockchip DMA 堆 CMA | 32 MiB | `rk-dma-cma.c` 默认 `SZ_32M`，dmesg `cma: Reserved 32 MiB at 0xb9c00000` |

第二块由 Rockchip 自建的 `rk-dma-heap-cma` 管理，可用 cmdline `rk_dma_heap_cma=32M@0x地址` 调整。两块都在启动早期从 memblock 划走，随后又还给伙伴系统、计入 `MemTotal`——所以它在 free 里既不算 used 也不算独立 free，**空闲时混在 free 里，被占时从 free 里消失**。

![图3：reserved-memory 到 CMA 到硬件消费者](images/03-cma-path.png)

*图3：设备树 reserved-memory 划出连续区，内核 CMA 与 Rockchip DMA 堆两条路径分别供传统 DMA 与 MPP/NPU 使用，合计 48 MiB。*

这就是"看不见的那块"：判断它够不够，看 `CmaTotal`/`CmaFree`，不看 free。`free` 还有 1.6 GB 时，ISP 连抓 12M RAW 仍可能失败——按 RAW10 算，单帧 4000×3000×10bit ≈ 15 MB，48 MiB 只够三个 buffer，再来一路就分不出来。

### 三、对应平台与板上验证

以下命令均在 TARGET（板卡）执行，只读为主：

| 验证目标 | 命令 | 本板实测 |
|---|---|---|
| 总账 | `cat /proc/meminfo` | `MemTotal 2037768 kB`、`CmaTotal 49152 kB`、`CmaFree 49072 kB` |
| 物理容量 | `cat /proc/iomem` | System RAM `0x40200000-0xbfffffff` = 2046 MiB |
| CMA 预留 | `dmesg \| grep -i cma` | 两行 Reserved：16 MiB @0xbe800000、32 MiB @0xb9c00000 |
| 缓存可回收 | 读 200 MiB 文件前后 `free -h` | `Cached` +205 MB、`MemFree` −204 MB、`available` 基本不变 |

一个关键的实测反直觉：用 `/dev/dma_heap/system` 分配 64 MB 缓冲，`MemFree` 掉了 64 MB，`CmaFree` 却纹丝不动（49072 kB 不变）；NPU 跑 mobilenet 推理也一样不碰 CMA。**不是所有分配都吃 CMA**——用户态 system heap、小模型推理走的是普通页；真正吃 CMA 的是走 `rk-dma-heap-cma` 的 MPP 编码、ISP 抓图这类大块连续 DMA。

对账一次：物理 2046 MiB − `MemTotal` 1990 MiB = 56 MiB，这 56 MiB 主要被 no-map 保留区（uboot 显示缓冲、ATF/OP-TEE 等）和内核自身占掉，与用户进程无关。所以"2 GB 只认到 1.9 GB"是正常的。

怀疑 CMA 吃紧时，按这个顺序定位：先 `grep Cma /proc/meminfo` 看 `CmaFree` 水位；再 `dmesg | grep -i cma` 确认预留了多大；最后在业务启动前后各采一次 `CmaFree`，差值就是它吃掉的量。若 `CmaFree` 掉到接近 0、业务报 `ENOMEM`，那是连续内存不够，不是普通内存不够——增加并发路数或调大 `rk_dma_heap_cma` 预留，比换更大内存条更对症。

### 四、总结

- 看 `available`，不看 `free`；`free` 小只是缓存借走了。
- 判断大块 DMA 是否吃紧，看 `CmaFree`，不看 free。
- free 低不是病，`available` 低 + 直接回收 + OOM 才是。
- 2 GB 认到 1.9 GB 属正常：约 56 MiB 被保留区与内核拿走；CMA 48 MiB 是"先扣后还"的专用额度。

那这些借走内存的缓存到底从哪来、为什么读一个文件第二次能快十几倍？见下一篇《一次 read() 的旅行：从应用到底层 eMMC，经过了哪几层？》。
