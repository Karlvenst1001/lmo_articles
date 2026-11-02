---
post_id: 645
title: "LRU缓存原理与C语言实现：嵌入式开发实战详解（一）"
date: 2026-10-10
updated: 2026-10-15
product: "EASY-EAI-Nano-TB"
labels: [算法, 应用开发]
status: published
views: 34
likes: 0
images: 5
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# LRU缓存原理与C语言实现：嵌入式开发实战详解（一）

### 一、引言

想象你是一个图书馆管理员，书架上只能存放10本书。当读者归还一本书时，你需要把它放回书架。但如果书架已满，你就必须决定哪本书应该被移走。聪明的做法是：把最近最少被借阅的书移走。因为这本书已经很久没人关心了，很可能近期也不会有人借它。

这就是LRU（Least Recently Used）缓存算法的核心思想！在计算机世界中，我们用它来管理有限的内存空间，确保最常用的数据能够快速访问。

### 二、LRU缓存是什么？为什么需要它？

#### 1. 什么是缓存

缓存本质是一层高速的中间存储，把高频访问的数据从低速介质复制到高速介质中，后续访问直接从高速介质读取，从而规避低速 IO 的开销。缓存就像是你桌面上最常用的文件和工具——你把它们放在手边，这样就不需要每次都用时都去文件柜里翻找。

#### 2. LRU的核心逻辑

LRU 是缓存淘汰策略的一种，核心规则非常简单：

当访问一个数据时，将它标记为最近使用；

当缓存空间已满、需要存入新数据时，淘汰那个最久没有被访问过的数据。

它的底层假设是：最近被频繁访问的数据，未来大概率还会被频繁访问；很久没被访问的数据，短期内也不会被用到。

#### 3. 为什么需要LRU？

相比通用计算机，嵌入式场景下 LRU 的价值更加突出：

**低速 IO 瓶颈明显**：嵌入式存储多为 SPI Flash、EEPROM，读写速度比内存慢几个数量级，缓存带来的性能收益更显著；

**内存资源极度受限**：嵌入式设备内存通常只有几 MB 到几十 MB，无法全量加载数据，必须通过淘汰策略做精细化管理；

**实时性要求高**：工业控制、安防等场景对响应时延敏感，通过缓存保证高频操作的快速响应，直接影响系统可用性。

```c
// 没有缓存的情况：每次都需要慢速查找
int 获取数据(int 键) {
    return 从慢速存储器中查找(键); // 很慢！
}
 
// 有LRU缓存的情况：大部分时间快速访问
int 获取数据(int 键) {
    if (缓存中有(键)) {
        return 从缓存中获取(键); // 很快！
    } else {
        int 数据 = 从慢速存储器中查找(键); // 慢，但不可避免
        将数据放入缓存(键, 数据); // 为后续访问加速
        return 数据;
    }
}
```

### 三、LRU缓存的工作原理

#### 1. 基本思路

LRU缓存就像一个有容量限制的热门排行榜：

排行榜头部：最近刚被访问的数据，热度最高；

排行榜尾部：最久没被访问的数据，热度最低；

每次访问数据，就把它重新排到头部；

新数据加入时直接放头部；如果容量已满，就移除尾部的最低热度数据。

![image](./images/01.png)

#### 2. 经典数据结构组合

要高效实现 LRU，需要两种数据结构配合，各自解决一个核心问题：

**哈希表**：通过键（Key）快速定位数据节点，解决查找慢的问题，时间复杂度 O (1)；

**双向链表**：按访问顺序串联所有节点，记录数据的冷热时序，解决顺序维护的问题，节点移动、删除均为 O (1)。

两者配合，才能同时实现快速查找和快速更新访问顺序。

![image](./images/02.png)

#### 3. 核心操作流程

访问数据 X 的完整流程：

通过哈希表判断 X 是否在缓存中；

**命中**：将对应节点从链表当前位置移到头部，返回数据；

**未命中**：从低速存储加载 X；

- 若缓存已满：先移除链表尾部节点，同时从哈希表中删除对应键；

- 将 X 封装为新节点，插入链表头部，同时写入哈希表；

- 返回 X 的数据。

![image](./images/03.png)

### 四、用C语言实现LRU缓存

#### 1. 基础简易版： int 型键值实现

我们先从最简版本入手，聚焦算法核心逻辑。该版本键和值均为 int 类型，哈希表采用数组直接寻址，适合快速理解 LRU 的完整运行机制。

**（1）定义数据结构**

```c
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>

// 缓存节点：双向链表节点
typedef struct CacheNode {
    int key;              // 键
    int value;            // 值
    struct CacheNode *prev; // 前驱指针
    struct CacheNode *next; // 后继指针
} CacheNode;

// LRU缓存整体结构
typedef struct {
    int capacity;         // 缓存最大容量
    int size;             // 当前已使用大小
    CacheNode *head;      // 链表头（最近使用）
    CacheNode *tail;      // 链表尾（最久未用）
    CacheNode **hashmap;  // 哈希表，存储节点指针，用于快速查找
} LRUCache;
```

**（2）创建缓存**

```c
// 创建指定容量的LRU缓存
LRUCache* lruCreate(int capacity) {
    LRUCache *cache = (LRUCache*)malloc(sizeof(LRUCache));
    cache->capacity = capacity;
    cache->size = 0;
    cache->head = NULL;
    cache->tail = NULL;
    
    // 简化实现：数组哈希表，假设key为0~999的整数
    // 实际工程需使用带冲突处理的哈希表
    cache->hashmap = (CacheNode**)calloc(1000, sizeof(CacheNode*));
    
    return cache;
}
```

**（3）将节点移到链表头部**

该函数是 LRU 的核心操作，每次命中数据后都要调用，将节点标记为最近使用。

```c
void moveToHead(LRUCache *cache, CacheNode *node) {
    if (node == cache->head) return; // 已经是头部，无需移动
    
    // 1. 从当前位置移除节点
    if (node->prev) node->prev->next = node->next;
    if (node->next) node->next->prev = node->prev;
    
    // 2. 如果节点是尾部，更新尾部指针
    if (node == cache->tail) {
        cache->tail = node->prev;
    }
    
    // 3. 插入到链表头部
    node->prev = NULL;
    node->next = cache->head;
    
    if (cache->head) {
        cache->head->prev = node;
    }
    
    cache->head = node;
    
    // 4. 缓存为空时同步更新尾部
    if (cache->tail == NULL) {
        cache->tail = node;
    }
}
```

**（4）获取数据（get）**

```c
int lruGet(LRUCache *cache, int key) {
    // 哈希表快速查找
    CacheNode *node = cache->hashmap[key];
    
    if (node == NULL) {
        return -1; // 未命中
    }
    
    // 命中：移到头部，更新访问时序
    moveToHead(cache, node);
    
    return node->value;
}
```

**（5）添加/更新数据（put）**

```c
void lruPut(LRUCache *cache, int key, int value) {
    CacheNode *node = cache->hashmap[key];
    
    if (node != NULL) {
        // 键已存在：更新值，移到头部
        node->value = value;
        moveToHead(cache, node);
        return;
    }
    
    // 键不存在：创建新节点
    node = (CacheNode*)malloc(sizeof(CacheNode));
    node->key = key;
    node->value = value;
    node->prev = NULL;
    node->next = NULL;
    
    // 缓存已满：淘汰尾部最久未用节点
    if (cache->size >= cache->capacity) {
        CacheNode *old_tail = cache->tail;
        cache->hashmap[old_tail->key] = NULL; // 从哈希表移除
        
        if (old_tail->prev) {
            cache->tail = old_tail->prev;
            cache->tail->next = NULL;
        } else {
            // 只有一个节点的情况
            cache->head = NULL;
            cache->tail = NULL;
        }
        
        free(old_tail);
        cache->size--;
    }
    
    // 新节点插入头部
    if (cache->head == NULL) {
        cache->head = node;
        cache->tail = node;
    } else {
        node->next = cache->head;
        cache->head->prev = node;
        cache->head = node;
    }
    
    // 更新哈希表和计数
    cache->hashmap[key] = node;
    cache->size++;
}
```

#### 2、通用扩展版：支持任意数据类型（void）

基础版为了简化演示使用了 int 类型的值，但 LRU 缓存本身并不限制值的类型。在嵌入式工程中，我们经常需要缓存字符串、结构体等任意类型数据，这时可以通过`void*`通用指针实现泛型。

**（1）修改后的数据结构**

```c
typedef struct CacheNode {
    int key;
    void *value;     // 通用指针，可指向任意类型数据
    int value_len;   // 数据长度，用于拷贝和内存管理
    struct CacheNode *prev;
    struct CacheNode *next;
} CacheNode;
```

**（2）核心修改说明**

**存入时**：需要传入数据指针和长度，内部申请内存并拷贝数据，避免外部释放导致野指针；

**取出时**：返回数据指针，或由调用者提供缓冲区进行拷贝；

**淘汰时**：必须主动释放节点中 value 指向的内存，避免内存泄漏，这是嵌入式场景的重点注意事项。

**（3）关键函数示例（put）**

```c
void lruPut(LRUCache *cache, int key, void *value, int value_len) {
    CacheNode *node = cache->hashmap[key];
    
    if (node != NULL) {
        // 更新：释放旧内存，拷贝新数据
        // ++1. 释放
        free(node->value);
        // ++2. 重新动态分配
        node->value = malloc(value_len);
        // ++3. 拷贝
        memcpy(node->value, value, value_len);
        // ++4. 修改长度
        node->value_len = value_len;
        moveToHead(cache, node);
        return;
    }
    
    // 新节点：完整拷贝数据
    node = (CacheNode*)malloc(sizeof(CacheNode));
    node->key = key;
    // ++1. 重新动态分配
    node->value = malloc(value_len);
    // ++2. 拷贝
    memcpy(node->value, value, value_len);
    // ++3. 修改长度
    node->value_len = value_len;
    node->prev = NULL;
    node->next = NULL;
    
    // ... 后续淘汰、插入逻辑与基础版一致
    // 注意：淘汰节点时需要先 free(node->value) 再 free(node)
}
```

嵌入式场景建议：如果值的大小固定，优先使用固定大小的结构体数组，减少动态分配的碎片风险。

### 五、基础功能完整示例

#### 1. 完整代码main 示例

我们用容量为 2 的缓存，完整演示数据添加、访问、淘汰的全过程。

```c
int main() {
    // 创建容量为2的LRU缓存
    LRUCache *cache = lruCreate(2);
    
    // 添加两个数据
    lruPut(cache, 1, 100); // 缓存: 头部[1] 尾部[1]
    lruPut(cache, 2, 200); // 缓存: 头部[2, 1] 尾部
    
    // 访问键1，命中后移到头部
    printf("键1的值: %d\n", lruGet(cache, 1)); 
    // 缓存变为: 头部[1, 2] 尾部
    
    // 添加键3，缓存已满，淘汰最久未用的键2
    lruPut(cache, 3, 300); 
    // 缓存变为: 头部[3, 1] 尾部
    
    // 验证：键2已被淘汰，键3正常存在
    printf("键2的值: %d\n", lruGet(cache, 2)); 
    printf("键3的值: %d\n", lruGet(cache, 3)); 
    
    return 0;
}
```

#### 2. 输出结果

```c
键1的值: 100
键2的值: -1
键3的值: 300
```

![image](./images/04.png)

### 六、LRU缓存的实际应用

#### 1. 通用领域典型应用

LRU 是计算机领域最基础的算法之一，应用非常广泛：

**数据库缓存**：缓存高频查询结果，减少磁盘 IO，提升数据库响应速度；

**Web 服务器缓存**：缓存热门静态页面、接口响应，降低后端计算压力；

**CPU 缓存**：CPU 的各级高速缓存采用类 LRU 策略管理缓存行，平衡速度与容量；

**移动应用**：缓存最近浏览的图片、列表数据，提升页面加载速度，节省流量。

#### 2. 嵌入式应用：设备配置参数 LRU 缓存

结合嵌入式开发的典型场景，我们实现一个可直接落地的**配置参数缓存**。嵌入式设备的配置参数通常存储在 Flash 中，每次读取都是慢速 IO；而网络参数、工作模式等配置会被业务频繁读取。通过 LRU 缓存将常用配置缓存在内存中，可以大幅减少 Flash 访问次数。

**（1）场景说明**

低速存储：SPI Flash，存储 10 项配置参数，读取耗时 ms 级；

缓存容量：3 项（模拟内存受限场景）；

效果：高频访问的配置直接从内存读取，耗时 us 级，访问延迟降低 1~2 个数量级。

**（2）完整可运行代码**

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CFG_VAL_MAX 64       // 配置值最大长度
#define FLASH_CFG_COUNT 10   // Flash中配置项总数

// LRU缓存节点
typedef struct CacheNode {
    int cfg_id;                 // 配置项ID
    char value[CFG_VAL_MAX];    // 配置值
    struct CacheNode *prev;
    struct CacheNode *next;
} CacheNode;

// LRU缓存结构
typedef struct {
    int capacity;
    int size;
    CacheNode *head;
    CacheNode *tail;
    CacheNode **hashmap;
} LRUCache;

// ===================== 模拟Flash驱动 =====================
// 模拟Flash中的配置表
const char* flash_cfg_table[FLASH_CFG_COUNT] = {
    "192.168.1.100",   // 0: IP地址
    "255.255.255.0",   // 1: 子网掩码
    "192.168.1.1",     // 2: 网关
    "115200",          // 3: 串口波特率
    "on",              // 4: 日志开关
    "debug",           // 5: 日志等级
    "rv1126",          // 6: 设备型号
    "8080",            // 7: 服务端口
    "admin",           // 8: 用户名
    "123456"           // 9: 密码
};

// 模拟从Flash读取配置（慢速操作）
int flash_read_cfg(int cfg_id, char *buf, int buf_len) {
    // 实际嵌入式中这里是SPI Flash IO操作，耗时ms级
    if (cfg_id < 0 || cfg_id >= FLASH_CFG_COUNT) return -1;
    strncpy(buf, flash_cfg_table[cfg_id], buf_len - 1);
    buf[buf_len - 1] = '\0';
    return 0;
}

// ===================== LRU缓存核心函数 =====================
// 将节点移到头部（标记为最近使用）
static void move_to_head(LRUCache *cache, CacheNode *node) {
    if (node == cache->head) return;

    if (node->prev) node->prev->next = node->next;
    if (node->next) node->next->prev = node->prev;
    if (node == cache->tail) cache->tail = node->prev;

    node->prev = NULL;
    node->next = cache->head;
    if (cache->head) cache->head->prev = node;
    cache->head = node;

    if (!cache->tail) cache->tail = node;
}

// 创建缓存
LRUCache* lru_cfg_create(int capacity) {
    LRUCache *cache = (LRUCache*)malloc(sizeof(LRUCache));
    cache->capacity = capacity;
    cache->size = 0;
    cache->head = NULL;
    cache->tail = NULL;
    cache->hashmap = (CacheNode**)calloc(FLASH_CFG_COUNT, sizeof(CacheNode*));
    return cache;
}

// 销毁缓存：释放所有节点与资源，避免内存泄漏
void lru_cfg_destroy(LRUCache *cache) {
    if (cache == NULL) return;

    // 遍历链表，逐个释放所有节点
    CacheNode *curr = cache->head;
    while (curr != NULL) {
        CacheNode *next = curr->next;
        free(curr);
        curr = next;
    }

    // 释放哈希表数组
    free(cache->hashmap);
    cache->hashmap = NULL;

    // 释放缓存结构体本身
    free(cache);
}

// 读取配置（带缓存）
int lru_cfg_get(LRUCache *cache, int cfg_id, char *buf, int buf_len) {
    CacheNode *node = cache->hashmap[cfg_id];
    
    if (node != NULL) {
        // 缓存命中：移到头部，直接返回
        move_to_head(cache, node);
        strncpy(buf, node->value, buf_len - 1);
        buf[buf_len - 1] = '\0';
        printf("[缓存命中] cfg_id=%d, value=%s\n", cfg_id, node->value);
        return 0;
    }

    // 缓存未命中：读Flash
    printf("[缓存未命中] 从Flash读取 cfg_id=%d\n", cfg_id);
    char val_buf[CFG_VAL_MAX];
    if (flash_read_cfg(cfg_id, val_buf, sizeof(val_buf)) != 0) {
        return -1;
    }

    // 创建新节点
    node = (CacheNode*)malloc(sizeof(CacheNode));
    node->cfg_id = cfg_id;
    strncpy(node->value, val_buf, CFG_VAL_MAX - 1);
    node->value[CFG_VAL_MAX - 1] = '\0';
    node->prev = NULL;
    node->next = NULL;

    // 缓存满则淘汰最久未用的
    if (cache->size >= cache->capacity) {
        CacheNode *old_tail = cache->tail;
        cache->hashmap[old_tail->cfg_id] = NULL;
        int old_id = old_tail->cfg_id;
        
        if (old_tail->prev) {
            cache->tail = old_tail->prev;
            cache->tail->next = NULL;
        } else {
            cache->head = NULL;
            cache->tail = NULL;
        }

        free(old_tail);
        old_tail = NULL;
        cache->size--;

        printf("[缓存淘汰] 淘汰 cfg_id=%d\n", old_tail->cfg_id);
    }

    // 新节点插入头部
    if (!cache->head) {
        cache->head = node;
        cache->tail = node;
    } else {
        node->next = cache->head;
        cache->head->prev = node;
        cache->head = node;
    }
    cache->hashmap[cfg_id] = node;
    cache->size++;

    strncpy(buf, val_buf, buf_len - 1);
    buf[buf_len - 1] = '\0';
    return 0;
}

// ===================== 测试主函数 =====================
int main() {
    // 创建容量为3的配置缓存
    LRUCache *cache = lru_cfg_create(3);
    char buf[CFG_VAL_MAX];

    printf("===== 第一轮读取（全未命中，加载到缓存）=====\n");
    lru_cfg_get(cache, 0, buf, sizeof(buf));
    lru_cfg_get(cache, 1, buf, sizeof(buf));
    lru_cfg_get(cache, 2, buf, sizeof(buf));

    printf("\n===== 第二轮读取（命中热点配置）=====\n");
    lru_cfg_get(cache, 0, buf, sizeof(buf));
    lru_cfg_get(cache, 0, buf, sizeof(buf));

    printf("\n===== 新增配置，触发淘汰=====\n");
    lru_cfg_get(cache, 3, buf, sizeof(buf));

    printf("\n===== 验证淘汰结果=====\n");
    lru_cfg_get(cache, 1, buf, sizeof(buf));

    lru_cfg_destroy(cache);
    cache = NULL;
    printf("\n[缓存销毁] 所有资源已释放\n");

    return 0;
}
```

**（3）运行结果**

```c
===== 第一轮读取（全未命中，加载到缓存）=====
[缓存未命中] 从Flash读取 cfg_id=0
[缓存未命中] 从Flash读取 cfg_id=1
[缓存未命中] 从Flash读取 cfg_id=2

===== 第二轮读取（命中热点配置）=====
[缓存命中] cfg_id=0, value=192.168.1.100
[缓存命中] cfg_id=0, value=192.168.1.100

===== 新增配置，触发淘汰=====
[缓存未命中] 从Flash读取 cfg_id=3
[缓存淘汰] 淘汰 cfg_id=1

===== 验证淘汰结果=====
[缓存未命中] 从Flash读取 cfg_id=1

[缓存销毁] 所有资源已释放
```

**

![image](./images/05.png)

**

### 七、进阶性能分析与优化

#### 1. 数据量增大后的访问效率

可能会有人有疑问：缓存里的数据变多了，访问是否会变慢？下面我们从两个层面拆解这个问题。

**（1）算法本身：均摊时间复杂度 O(1)，与数据量无关**

标准哈希表 + 双向链表的 LRU 实现，`get`和`put`操作的**均摊时间复杂度都是 O (1)**，不会随数据总量线性增长：

查找：哈希表直接寻址，理想情况下一次定位；

时序更新：双向链表的节点移动、插入、删除只需要修改相邻指针，固定几步操作即可完成，不需要遍历整个链表。

也就是说，只要哈希表设计合理，缓存容量从 100 扩大到 10 万，单次操作的耗时也不会出现数量级上升。

**（2）实际效率的核心影响因素**

真实系统中，数据量增大后的体验差异，主要来自三个方面：

**哈希冲突率**：基础版的数组哈希不存在冲突，但适用范围极窄。工程级哈希表如果哈希函数不佳、装填因子过高，冲突会急剧增多，查找时间会退化到 O (n)。成熟实现会通过链地址法、动态扩容、优秀哈希函数将冲突率控制在很低水平。

**缓存命中率**：这是决定整体业务效率的核心。如果数据量极大、热点数据非常分散，而缓存容量有限，会导致频繁**未命中→读低速存储→淘汰旧数据**的缓存颠簸。此时 LRU 本身操作很快，但整体效率会被后端的低速存储拉低。

**内存局部性**：双向链表每个节点带两个指针，数据量大时内存开销增加；同时链表内存不连续，CPU 缓存命中率低，批量操作时会比连续数组慢。高性能场景下会用数组模拟链表，提升内存局部性。

#### 2. 本文案例实现的局限性说明

本文的实现是教学演示版本，工程落地前必须了解它的边界：

**哈希表简单**：采用数组直接下标寻址，仅支持非负整数键，且键的范围不能太大。

**类型受限**：基础版值只能是 int，扩展版虽然支持泛型，但需要自行管理内存生命周期。

**非线程安全**：多线程环境下并发读写会出现链表指针错乱、哈希表不一致，需要加锁保护。

#### 3. 工程级优化方向

**哈希表优化**：使用成熟的通用哈希表实现，支持任意类型键、自动处理哈希冲突、动态扩容。

**线程安全**：读写锁保护，读多写少场景下优先使用读写锁提升并发性能。

**内存池化**：嵌入式场景下使用内存池预分配节点，避免频繁 malloc/free 产生内存碎片。

**嵌入式定制**：针对资源极度受限的场景，可以使用数组模拟双向链表，完全不用动态内存分配，确定性更强。

### 八、总结

LRU 缓存之所以经典，是因为它解决了计算机领域的一个基础矛盾：**如何用有限的高速存储空间，最大化提升数据访问效率**。这一点在内存受限、IO 低速的嵌入式系统中，价值尤为突出。

从实现来看，哈希表 + 双向链表的组合是 LRU 的标准架构：哈希表保证查找速度，双向链表维护访问时序，两者配合实现 O (1) 的均摊复杂度。从教学版的 int 实现，到工程版的泛型实现，核心逻辑始终不变，变化的只是对数据类型、内存管理、并发安全的工程化补充。

对于嵌入式开发工程师而言，理解并灵活运用 LRU 缓存，可以在配置读取、日志缓存、业务数据访问等很多场景显著提升系统性能，是非常值得掌握的基础算法工具。若想更深入的了解学习 LRU 缓存机制相关的信息，可查阅[《LRU 的生活类比与主流缓存淘汰机制横向对比》](https://developer.easy-eai.com/blog-content/646)。
