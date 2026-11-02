---
post_id: 449
title: "Miniforge3工具基础命令教学"
date: 2026-05-09
updated: 2026-09-16
product: "EASY-EAI-Nano-TB"
labels: [配置兼容, 应用开发]
status: published
views: 27
likes: 0
images: 21
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# Miniforge3工具基础命令教学

### 前言

Miniforge3是conda-forge社区推出的轻量级conda发行版，以“零配置、高性能、多架构支持”为核心特性，默认使用conda-forge作为软件包源，同时集成了mamba工具（conda的高性能替代品，依赖解析速度比conda快3-10倍），可高效实现Python环境隔离、包管理等功能，广泛应用于数据科学、机器学习等开发场景，尤其适合不需要完整Anaconda功能的开发者使用。

本文将聚焦Miniforge3的基础核心命令，从环境准备、环境管理、包管理、高级命令四个维度，结合实操示例详细讲解，帮助新手快速上手Miniforge3，掌握日常开发所需的基础操作。

### 一、前期准备与条件

1. 安装git工具

```c
sudo apt update && sudo apt install git
```

2. 安装miniforge3工具

```c
wget https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-aarch64.sh
```

![image](./images/01.png)

若安装速度慢，可以进行网盘下载：[Miniforge3](https://pan.baidu.com/s/1IjS9RoNtMhJwXh4zmtD7nw?pwd=1234)

安装miniforge3：

```c
# 赋权限
chmod 777 Miniforge3-Linux-aarch64.sh

# 运行脚本
bash Miniforge3-Linux-aarch64.sh
```

![image](./images/02.png)

### 二、Miniforge3基础核心命令

#### 1. 环境管理命令

（1）手动进入Conda base环境

```c
source ~/miniforge3/bin/activate
```

![image](./images/03.png)

（2）自动适配当前Shell初始化

```c
conda init
```

![image](./images/04.png)

（3）禁止自动激活base环境

```c
conda config --set auto_activate_base false
```

![image](./images/05.png)

（4）创建新环境

```c
# 基础用法：创建名为py312、Python3.12的环境
conda create -n py312 python=3.12 -y
```

![image](./images/06.png)

（5）激活环境

```c
# 激活名为py312的环境
conda activate py312
```

![image](./images/07.png)

```c
# 激活base环境（默认环境）
conda activate base
```

![image](./images/08.png)

（6）退出环境

```c
conda deactivate
```

![image](./images/09.png)

（7）删除环境

```c
# 删除名为py312的环境
conda env remove -n py312 -y
```

（8）环境导出与导入

```c
# 导出当前环境配置（包含所有依赖，包括自动安装的依赖）
conda env export > environment.yml
```

![image](./images/10.png)

```c
# 导出当前环境配置（仅包含手动安装的包，更简洁）
conda env export --from-history > environment.yml

# 从配置文件创建环境（需确保environment.yml文件存在）
mamba env create -f environment.yml -y
```

#### 2. 包管理命令

（1）安装包

```c
# 基础用法：安装指定包（默认最新版本）
conda install numpy --y

# 进阶用法1：指定包版本（精确/模糊匹配）
conda install pandas=2.3.0 --y  # 精确安装2.3.0版本
conda install pandas>=2.3.0 --y  # 安装2.3.0及以上版本
```

![image](./images/11.png)

```c
# 进阶用法2：指定conda-forge源安装（包更全，推荐）
conda install -c conda-forge matplotlib=3.8 --y
```

![image](./images/12.png)

```c
# 进阶用法3：安装多个包（空格分隔）
conda install numpy pandas scikit-learn --y
```

（2）查看已安装包

```c
# 查看当前环境所有包
conda list
```

![image](./images/13.png)

```c
# 查看指定包的信息
conda list numpy
```

![image](./images/14.png)

```c
# 查看包的详细版本及依赖
conda list --explicit
```

![image](./images/15.png)

（3）更新包

```c
# 更新指定包
conda update numpy --y
```

![image](./images/16.png)

```c
# 更新当前环境所有包
conda update --all --y

# 更新conda自身（核心工具）
conda update conda --y
```

（4）卸载包

```c
# 卸载指定包
conda uninstall numpy --y

# 卸载多个包
conda uninstall pandas matplotlib --y
```

（5）搜索包

```c
# 搜索包的所有可用版本
conda search pandas
```

![image](./images/17.png)

```c
# 搜索指定版本范围的包
conda search "pandas>=2.0,<3.0"
```

![image](./images/18.png)

```c
# 搜索conda-forge源的包
conda search pytorch --channel conda-forge
```

#### 3. 高级命令

（1）清理缓存

```c
# 清理所有缓存包（推荐，最彻底）
conda clean -a --y
```

![image](./images/19.png)

```c
# 仅清理未使用的包缓存
conda clean -p --y

# 清理索引缓存
conda clean -i --y
```

（2）查看conda详细信息

```c
# 查看conda全局信息
conda info
```

![image](./images/20.png)

```c
# 查看当前环境详细信息
conda info --envs
```

![image](./images/21.png)
