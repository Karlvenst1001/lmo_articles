---
post_id: 569
title: "标准化极限压测与稳定性评估"
date: 2026-08-04
updated: 2026-08-27
product: "EASY-EAI-Nano-TB"
labels: [驱动, 文件系统, 配置兼容]
status: published
views: 105
likes: 0
images: 4
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 标准化极限压测与稳定性评估

### 一、背景

无论您是正在评估 Easy-EAI 开发板（如 RV1126B、RK3576、RK3588 等平台）准备立项的客户，还是我们内部负责产线质检的 QA 工程师，验证硬件在极限满负荷状态下的稳定性，都是必不可少的一环。

一个标准的“极限压力测试（Stress Test）”能够帮助我们直观地评估：板卡的供电设计（PDN）是否扎实、内存高频读写是否会出现位反转（ECC Error）、总线带宽是否存在瓶颈，以及散热方案能否压住长时间的高负载。为了让大家能够简单、快速、安全地进行硬件体检，本文提供了一套基于 Google `stressapptest` 与 NPU 联合压测的标准化操作流。

### 二、痛点与常见误区

在没有统一标准的情况下，客户或内部人员自行进行压测时，往往容易陷入以下几个误区：

**测试维度太单一**：仅仅写一个 `while true` 死循环把 CPU 跑满，忽略了内存带宽、eMMC 并发 I/O 以及 NPU 的测试，无法模拟真实的复杂 AI 落地场景。

**致命的破坏性测试（极其危险）**：直接照搬网上的野路子脚本，错误地将 I/O 测试节点指向了底层物理分区（如 `/dev/block/by-name/recovery`）。这会导致系统核心分区被乱码覆盖，直接让设备变砖，丧失 OTA 救援能力。

**缺乏量化评估标准**：盲目地跑了几天几夜，但不知道去哪里看日志，也不知道读出来的内核温度多少算正常，导致测试失去了评估的意义。

### 三、解决步骤

我们将把压测分为四个阶段：环境准备、通用计算压测（CPU/Mem/IO）、NPU 算力榨取、以及状态监控。*（注意：本文全程以 EASY-EAI-Nano-TB 来举例）*

#### 1. 安装与编译压测工具

我们将使用 `stressapptest`（SAT）。它能极大地最大化处理器和 I/O 到内存的随机流量。

请通过 SSH 登录你的板卡（需要处于联网状态），执行以下命令：

```c
# 1. 安装编译依赖
sudo apt update && sudo apt install -y build-essential git automake libtool

# 2. 克隆 Google stressapptest 源码
git clone https://github.com/stressapptest/stressapptest.git
cd stressapptest

# 3. 编译与安装
./configure
make -j$(nproc)
sudo make install

# 4. 验证是否安装成功
which stressapptest
```

#### 2. CPU / 内存 / 磁盘 IO 联合压测

*警告：在进行 File IO 测试时，绝对禁止将测试路径指向裸设备节点（如 `/dev/block/xxx`）。这会导致物理扇区被覆盖，直接损坏固件分区。必须指定挂载好的用户级文件路径！*

我们将编写一个后台运行的综合压测指令：

```c
# 执行 12 小时 (43200 秒) 的高强度压测
# -s: 测试持续时间 (秒)
# -C: CPU 负载线程数，拉满当前 CPU 核心数
# -M: 分配的内存大小(MB)，这里我们动态提取可用内存的 50% 参与测试，防止系统 OOM 崩溃
# -m: 内存拷贝线程数，等于核心数
# -f: 指定安全的临时文件路径，测试 eMMC/磁盘 的并发 IO 能力
# -W: 倾向于更多的 CPU 密集型操作
# --stop_on_errors: 一旦发现内存 ECC 或读写校验错误立即停止
# -l: 日志输出路径

nohup sudo stressapptest -s 43200 \
    -C $(nproc) \
    -M $(($(free -m | awk '/Mem:/{print $2}')*50/100)) \
    -m $(nproc) \
    -f /userdata/stress_io.tmp \
    -W \
    --stop_on_errors \
    -l /userdata/stress.log &
```

此时，CPU 和内存的负荷已被拉满，测试会在后台默默运行并记录日志。

#### 3. 榨取 NPU (AI 算力) 负荷

仅有 `stressapptest` 还不够，作为 AI 板卡，NPU 的功耗占比极高。 为了实现“全系统极限压测”，我们需要让 NPU 也满载运行。推荐的方案是利用 RKNN 官方自带的 `rknn_perf` 工具，或者使用 Easy-EAI SDK 提供的模型 Demo 开启无限循环推理。本文使用 Easy-EAI 网盘提供的 Yolov11 的 Demo 为基础进行测试*。*

链接: [https://pan.baidu.com/s/18YU_oK8TxWAa4O7UnIvoAA?pwd=1234](https://pan.baidu.com/s/18YU_oK8TxWAa4O7UnIvoAA?pwd=1234) 提取码: 1234

* 具体 Demo 部署可参考教程：[yolov11训练部署教程](https://www.easy-eai.com/document_details/27/1169)*

***（1）main.cpp 需修改成 while(1) 循环无限推理***

*脚本代码如下所示：*

```c
#include <stdio.h>
#include <cstring>
#include <unistd.h>   // 新增：sleep/usleep延时
#include "opencv2/opencv.hpp"
#include "yolo11.h"
using namespace cv;
using namespace std;

static char labels[YOLO11_OBJ_CLASS_NUM][30] = {"person", "bicycle", "car","motorbike ","aeroplane ","bus ","train","truck ","boat","traffic light",
           "fire hydrant","stop sign ","parking meter","bench","bird","cat","dog ","horse ","sheep","cow","elephant",
           "bear","zebra ","giraffe","backpack","umbrella","handbag","tie","suitcase","frisbee","skis","snowboard","sports ball","kite",
           "baseball bat","baseball glove","skateboard","surfboard","tennis racket","bottle","wine glass","cup","fork","knife",
           "spoon","bowl","banana","apple","sandwich","orange","broccoli","carrot","hot dog","pizza ","donut","cake","chair","sofa",
           "pottedplant","bed","diningtable","toilet ","tvmonitor","laptop","mouse","remote ","keyboard ","cell phone","microwave ",
           "oven ","toaster","sink","refrigerator ","book","clock","vase","scissors ","teddy bear ","hair drier", "toothbrush"};

static Scalar colorArray[10]={
    Scalar(255, 0, 0, 255),
    Scalar(0, 255, 0, 255),
    Scalar(0,0,139,255),
    Scalar(0,100,0,255),
    Scalar(139,139,0,255),
    Scalar(209,206,0,255),
    Scalar(0,127,255,255),
    Scalar(139,61,72,255),
    Scalar(0,255,0,255),
    Scalar(255,0,0,255),
};

int plot_one_box(Mat src, int x1, int x2, int y1, int y2, char *label, char colour)
{
    int tl = round(0.002 * (src.rows + src.cols) / 2) + 1;
    rectangle(src, cv::Point(x1, y1), cv::Point(x2, y2), colorArray[colour], 3);
    int tf = max(tl -1, 1);
    int base_line = 0;
    cv::Size t_size = getTextSize(label, FONT_HERSHEY_SIMPLEX, (float)tl/3, tf, &base_line);
    int x3 = x1 + t_size.width;
    int y3 = y1 - t_size.height - 3;
    rectangle(src, cv::Point(x1, y1), cv::Point(x3, y3), colorArray[colour], -1);
    putText(src, label, cv::Point(x1, y1 - 2), FONT_HERSHEY_SIMPLEX, (float)tl/3, cv::Scalar(255, 255, 255, 255), tf, 8);
    return 0;
}

int main(int argc, char **argv)
{
	if (argc < 3) {
		printf("Usage: %s <model_path> <image_path>\n", argv[0]);
		return -1;
	}
	int ret;
	char *p_model_path = argv[1];
	char *p_img_path = argv[2];
	printf("Model path = %s, image path = %s\n\n", p_model_path, p_img_path);

	rknn_yolo11_context_t yolo11;
	memset(&yolo11, 0, sizeof(yolo11));
	ret = yolov11_detect_init(p_model_path, &yolo11);
    if (ret != 0)
    {
        printf("Model init failed!\n");
        return -1;
    }

    int loop_cnt = 0;
	while(1)
    {
        loop_cnt++;
        printf("===== Loop %d start detect =====\n", loop_cnt);

        Mat image = cv::imread(p_img_path);
        if (image.empty())
        {
            printf("Read image %s failed, skip loop!\n", p_img_path);
            usleep(200000); // 失败延时200ms重试
            continue;
        }
        printf("Image size = (%d, %d)\n", image.rows, image.cols);

        double start_time = static_cast<double>(cv::getTickCount());
        std::vector<rknn_yolo11_result_t> results = yolov11_detect_run(image, &yolo11, 0.35, 0.35);
        double end_time = static_cast<double>(cv::getTickCount());
        double time_elapsed = (end_time - start_time) / cv::getTickFrequency() * 1000;
        std::cout << "Yolo11 run time: " << time_elapsed << " ms" << std::endl;

        for (int i = 0; i < results.size(); i++) 
        {
            int x1 = results[i].left;
            int y1 = results[i].top;
            int x2 = results[i].right;
            int y2 = results[i].bottom;
            char text[256];
            sprintf(text, "%s %.1f%%", labels[results[i].cls_id], results[i].prop*100);
            printf("%s @ (%d %d %d %d) %f\n", labels[results[i].cls_id], x1, y1, x2, y2, results[i].prop);
            plot_one_box(image, x1, x2, y1, y2, text, i%10);
        }

        cv::imwrite("results.jpg", image);
        printf("Detect obj count = %ld\n\n", results.size());

        // 控制循环间隔，避免CPU占满，500ms一轮，可自行修改
        usleep(500000);
    }

	yolov11_detect_release(&yolo11);
	printf("Program exit success!\n");
	return 0;
}
```

***（2）编译执行后，进入板卡生成的程序目录 `/userdata/yolov11_detect_demo_release`，后台执行：***

```c
# 假设你已经编译了某个基于 RKNN 的目标检测 Demo
# 后台运行，让 NPU 疯狂推理不间断
nohup ./yolov11_detect_demo ./yolov11s_rv1126b.rknn ./bus.jpg &
```

*（备：可执行多次，产生多个进程去拉高 NPU 负载至理想压测位）*

### 四. 实时负载监控与温度抓取

压测启动后，我们必须验证 CPU 和 NPU 是否真的被“榨干”了，同时记录系统的温度表现。

**（1）监控 CPU 与内存实时负载**

开一个新终端，使用工具 `htop`：

```c
# 安装 htop
sudo apt update && sudo apt install htop

# 启动 htop
htop
```

![image](./images/01.png)

在 `htop` 界面中，你应该能看到所有 CPU 核心的进度条都顶到了 100%，并且内存占用达到了你预设的 50% 以上。

**（2）监控 NPU 实时利用率**

Rockchip 将 NPU 的负载信息暴露在了底层 debug 节点中。我们可以使用 `watch` 命令每秒刷新一次查看 NPU 负载：

```c
watch -n 1 cat /sys/kernel/debug/rknpu/load
```

*正常满载状态下，你应该能看到 NPU 的 Load 值处于 90%~100% 之间。*

![image](./images/02.png)

**（3）后台记录温度曲线**

瑞芯微的硬件温度传感器数据暴露在 `/sys` 节点下。我们需要将其记录到日志中以便后续复盘：

```c
# 每 10 秒读取一次 CPU/SoC 温度并追加到日志中
nohup bash -c 'while true; do date "+%Y-%m-%d %H:%M:%S" >> /userdata/temp.log; cat /sys/devices/virtual/thermal/thermal_zone0/temp >> /userdata/temp.log; sleep 10; done' &
```

**（4）查看压测状态**

可以随时通过 `tail -f` 实时滚动查看测试情况：

```c
# 观察 stressapptest 是否有报错（看有无 Error 字样）
tail -f /userdata/stress.log
```

![image](./images/03.png)

```c
# 观察温度变化趋势
tail -f /userdata/temp.log
```

![image](./images/04.png)

### 五、评估标准

当您完成 12 小时（或根据需求设定的 72 小时）压测后，如何判定手上的这块开发板是“稳定合格”的？请依据以下两点进行验收：

**1. 零错误容忍（看 Log）** 打开 `/userdata/stress.log` 文件，滑动到最末尾。

**及格线**：必须显示 `Status: PASS`。

**异常判定**：如果在测试途中，日志抛出 `Hardware Error`、读写校验失败退出，或者系统直接内核 Panic 死机重启。这说明板卡在极限供电下出现了电压跌落，或者内存阻抗匹配存在瑕疵，未能通过高压稳定性评估。

**2. 核心温度表现（Thermal 机制解读）** 查看 `/userdata/temp.log` 的温度记录（Linux 内核读出的数值通常需除以 1000 才是真实的摄氏度，如 `65000` 代表 65°C）。

**正常表现**：对于 RV1126B/RK3576 这类芯片，在无主动散热风扇、仅配备基础铝制散热片的情况下，双烤（CPU+NPU满载）温度稳定在 **65°C - 80°C** 之间，属于非常优秀的工业级散热表现。

**降频保护（Thermal Throttling）**：RK 芯片在底层设备树（dts）中定义了安全温度阈值（通常为 85°C 左右）。当核心触碰此红线时，系统内核的安全机制会介入，强行降低 CPU 和 NPU 的运行频率来强制降温。如果你发现温度卡在 85°C 且应用明显变卡，**这并不代表板卡死机或损坏**，而是说明当前裸板的物理散热无法压住极限功耗。在实际装配密闭外壳的量产项目中，可能需要考虑增加导热硅胶垫或风扇。

只要您的板卡顺利通过了这套完整的标准压测，负载打满且在日志中留下了 `PASS` 的印记，您就可以百分之百放心地将其投入到严苛的商业级和工业级实战部署中了。
