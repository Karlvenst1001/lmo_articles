---
post_id: 434
title: "更新NPU驱动内核版本指南"
date: 2026-04-25
updated: 2026-08-04
product: "EASY-EAI-Monster"
labels: [驱动, 算法, 配置兼容]
status: published
views: 89
likes: 0
images: 7
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# 更新NPU驱动内核版本指南

### 一、安装新版RKNPU驱动包：

rknpu_driver_0.9.8链接：[https://pan.baidu.com/s/1rwUAWD6I5KznTCImbd06pA?pwd=1234](https://pan.baidu.com/s/1rwUAWD6I5KznTCImbd06pA?pwd=1234)

（提取码: 1234 ）

### 二、源码获取和内核编译

这里列举RK3588为例。

具体源码获取流程请查阅[《嵌入式底层开发/内核驱动/源码获取》](https://www.easy-eai.com/document_details/18/547)

具体编译内核流程请查阅[《嵌入式底层开发/内核驱动/kernel》](https://www.easy-eai.com/document_details/18/1388)

### 三、更换RKNPU驱动包

查看RKNPU驱动版本：

```c
cat /sys/kernel/debug/rknpu/version
```

![image](./images/01.png)

将安装好的RKNPU驱动包放入虚拟机并解压：

```c
tar -xvf rknpu_driver_0.9.8_20241009.tar.bz2
```

![image](./images/02.png)

解压完毕后，目录内容如下图：

![image](./images/03.png)

将解压出来的drivers/rknpu替换内核的drivers/rknpu，如下图：

![image](./images/04.png)

![image](./images/05.png)

![image](./images/06.png)

最后重新编译内核重启即可：

![image](./images/07.png)
