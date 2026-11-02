---
post_id: 384
title: "ROCKCHIP平台RAW图抓取完整指南"
date: 2026-01-04
updated: 2026-01-04
product: "EASY-EAI-Nano-TB"
labels: [CAMERA, GRAPHIC, 应用开发]
status: published
views: 205
likes: 0
images: 3
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# ROCKCHIP平台RAW图抓取完整指南

### 1. 本文介绍

在嵌入式视觉开发中，RAW图是图像算法调试、画质优化的重要素材——它保留了图像传感器输出的原始数据，未经过任何后期处理（如白平衡、降噪、色彩增强等），能最真实地反映传感器性能和场景光线情况。本文将详细分享在ROCKCHIP平台上抓取RAW图的完整步骤、关键命令及注意事项，适合从事ROCKCHIP平台视觉开发的工程师参考。

### 2. 抓取前提

1. 硬件：已搭建ROCKCHIP开发板环境，且摄像头模块正常连接（如MIPI摄像头）；

2. 软件：开发板已部署完整的ROCKCHIP系统，包含v4l2-ctl工具（视频设备控制工具）、systemctl服务管理工具；

3. 权限：操作需使用root权限，避免因权限不足导致命令执行失败。

### 3. 核心操作步骤

#### 3.1 关闭 rkaiq_3A_server 服务

rkaiq_3A_server 是 ROCKCHIP 平台的3A（自动对焦AF、自动曝光AE、自动白平衡AWB）服务，默认处于运行状态。若不关闭该服务，3A算法会对传感器输出数据进行实时处理，导致抓取的不是纯RAW图。

执行以下命令关闭服务：

`systemctl stop rkaiq_3A`

![image](./images/01.png)

提示：若需确认服务是否关闭，可执行 `systemctl status rkaiq_3A` 查看服务状态，显示“inactive (dead)”即为关闭成功。

#### 3.2 使能非紧凑模式

ROCKCHIP 平台默认可能开启“紧凑模式”，该模式下传感器输出的数据会经过压缩或裁剪，无法获取完整的RAW数据。需手动使能非紧凑模式，有两种方式，优先尝试第一种：

##### 3.2.1 通过环境变量配置（优先）

`export normal_no_read_back=0`

##### 3.2.2 通过sysfs节点配置

若方式1无效，可直接操作对应的sysfs节点（不同摄像头接口可能对应不同节点，根据实际情况调整）：

`echo 0 0 0 0 > /sys/devices/platform/rkcif-mipi-lvds/compact_test`

`echo 0 0 0 0 > /sys/devices/platform/rkcif-mipi-lvds2/compact_test`

说明：上述命令通过向compact_test节点写入0，禁用紧凑模式，确保输出完整的原始图像数据。

#### 3.3 获取 stream_cif_mipi_id 对应的 video 节点

ROCKCHIP平台的摄像头设备通过video节点（/dev/video*）暴露给用户空间，不同的 stream_cif_mipi_id 对应不同的 video 节点（如线性模式、HDR模式可能对应不同节点）。需先通过以下命令找到目标摄像头对应的 video 节点路径：

`grep "stream_cif_mipi_id" /sys/class/video4linux/*/name`

执行结果示例：

![image](./images/02.png)

解读：上述结果表示stream_cif_mipi_id0对应/dev/video0，id1对应/dev/video1，后续抓图需使用这个video节点路径。

#### 步骤4：执行RAW图抓取

使用 v4l2-ctl 工具进行抓图，需指定video节点、图像分辨率、像素格式、抓取帧数等参数。核心说明：线性模式通常从id0对应的video节点抓取（如/dev/video0），HDR模式的节点对应关系暂不明确，需结合硬件手册进一步确认。

**抓图命令示例：**

v4l2-ctl -d /dev/video0 --set-fmt-video=width=1920,height=1080,pixelformat=BG10 --stream-mmap=3 --stream-skip=3 --stream-poll --verbose --stream-count=1 --stream-to=/tmp/cam0.raw

![image](./images/03.png)

##### 关键参数解读

-d /dev/video0：指定抓图使用的video节点，需替换为步骤3获取的实际节点；

--set-fmt-video=width=1920, height=1080, pixelformat=BG10：设置图像格式，width/height 为分辨率（根据摄像头实际参数调整），pixelformat=BG10表示RAW图格式为BG10（10位深度，BGBG...排列）；

--stream-mmap=3：使用内存映射（mmap）方式传输数据，3表示申请3个缓存区；

--stream-skip=3：跳过前3帧图像，避免抓取到启动初期的不稳定帧；

--stream-poll：使用poll机制等待帧数据就绪；

--verbose：输出详细的抓图日志，便于调试问题；

--stream-count=1：只抓取1帧图像；

--stream-to=/tmp/cam0.raw：指定RAW图的保存路径和文件名。

抓图成功后，可通过 `ls /tmp/ | grep cam0.raw` 确认文件是否存在，若存在则表示抓取成功。

### 4. 常见问题与注意事项

权限问题：若执行命令时提示“Permission denied”，需切换为root用户（执行 `su root`）后再操作；

格式不支持：若提示“Invalid argument”，可能是分辨率或像素格式设置错误，需确认摄像头支持的参数（可通过 `v4l2-ctl -d /dev/video0 --list-formats-ext` 查看支持的格式）；

RAW图查看：BG10格式的RAW图无法直接用普通图片查看器打开，需使用专业工具（如ImageMagick、RawDigger）或自定义程序解析；

HDR模式抓图：若需抓取HDR RAW图，需先确认HDR对应的stream_cif_mipi_id，建议查阅对应ROCKCHIP芯片手册和摄像头模组手册。

### 5. 总结

ROCKCHIP平台抓取RAW图的核心流程可概括为：关闭3A服务→使能非紧凑模式→获取video节点→执行v4l2-ctl抓图。整个过程的关键在于确保原始数据未被处理、video节点对应正确、图像参数匹配摄像头规格。希望本文的步骤的拆解和参数说明能帮助大家快速完成RAW图抓取，为后续的图像算法开发和画质优化提供可靠的原始素材。

若大家在实操过程中有其他问题，或对HDR模式抓图有补充经验，欢迎在评论区留言交流～
