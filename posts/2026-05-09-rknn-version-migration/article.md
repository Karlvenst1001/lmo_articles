---
post_id: 448
title: "RKNN 版本适配与替换实操教学"
date: 2026-05-09
updated: 2026-07-25
product: "EASY-EAI-Nano-TB"
labels: [配置兼容]
status: published
views: 127
likes: 0
images: 3
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# RKNN 版本适配与替换实操教学

### 前言

本教学文档主要目的是解决AI教程中.onnx转换.rknn后运行程序模型推理没有检测结果的问题。

因此，基于瑞芯微官方airockchip/rknn-toolkit2仓库实现Linux开发板的RKNN版本适配与替换，适配RV1126B/RK3562/RK3576/RK3588等系列芯片，开发板架构为aarch64，核心完成librknnrt.so及rknn_server相关文件的替换，实现RKNN版本更新适配。

### 一、前期准备与条件

1. 拉取官方仓库：[https://github.com/airockchip/rknn-toolkit2.git](https://github.com/airockchip/rknn-toolkit2.git)（本次参考v2.3.2版本）

2. 检查是否使用对应的rknn_toolkit_lite2版本进行.rknn模型转换操作，在这里我们必须使用rknn_toolkit_lite2-2.3.2完全对应你需要替换的版本。

3. 开发板为Linux系统，并具备root权限

### 二、查看开发板中当前RKNN版本

在开发板中运行：

```c
strings /usr/lib/librknnrt.so | grep version
```

### 三、获取仓库的RKNN替换文件

1. 核心运行库文件：so

文件在仓库中的完整路径：

rknn-toolkit2/rknpu2/runtime/Linux/librknn_api/aarch64/librknnrt.so

![image](./images/01.png)

2. rknn_server 相关可执行文件

该目录下共 3 个文件，需全部拷贝，仓库中完整路径：

rknn-toolkit2/rknpu2/runtime/Linux/librknn_api/rknn_server/aarch64/usr/bin/

![image](./images/02.png)

### 四、将文件传输至开发板指定目录

可通过adb shell进行adb push的方式进行传输。将上述文件分别传输至开发板的对应系统目录，替换前建议备份开发板原有文件，防止版本不适配导致功能异常。

1. 传输librknnrt.so

将 PC 端的librknnrt.so传输至开发板的/usr/lib/目录下，覆盖原有文件。

```c
adb push librknnrt.so /usr/lib
```

2. 传输rknn_server的3个文件

将 PC 端的 3 个 rknn_server 相关文件，全部传输至开发板的/usr/bin/目录下。

```c
adb push restart_rknn.sh /usr/bin

adb push start_rknn.sh /usr/bin

adb push rknn_server /usr/bin

（可选）chmod +x /usr/bin/xxx
```

### 五、重启并验证

1. 重启开发板

```c
reboot
```

2. 验证版本

```c
strings /usr/lib/librknnrt.so | grep version
```

![image](./images/03.png)

3. 功能测试

运行开发板上的 RKNN 相关推理程序，验证模型推理、硬件调用等功能是否正常，确认版本适配无问题。
