---
post_id: 459
title: "Git管理核心命令查询与常见问题"
date: 2026-05-15
updated: 2026-06-09
product: "EASY-EAI-Nano-TB"
labels: [环境搭建, 应用开发]
status: published
views: 106
likes: 0
images: 7
source: https://developer.easy-eai.com/othersInfo/410
url: ""            # 社区详情页链接，发布后手填
---

# Git管理核心命令查询与常见问题

### 一、核心概念

**（1）****工作区**：就是你电脑里的文件夹，你平时写代码、改文件，都是在工作区操作（比如桌面新建的“Git练习”文件夹）；

**（2）****暂存区**：相当于一个“临时中转站”，你改完文件后，先把修改“提交”到暂存区，确认无误后，再正式提交到仓库，避免误操作；

**（3）****仓库**：Git的“记忆中心”，用来存放所有版本的代码，分为「本地仓库」（存在你自己电脑里）和「远程仓库」（存在网上，比如GitHub、Gitee，方便跨设备、多人协作）。

类比一下：工作区是你的书桌，暂存区是书桌旁的篮子，仓库是家里的储物柜。你写完的文件（代码），先放进篮子（暂存区）检查，确认没问题，再放进储物柜（仓库）保存，这样既整洁，又能随时找到之前放进去的东西。

![image](./images/01.png)

### 二、核心命令

| 操作类型 | 核心命令 | 说明 |
| --- | --- | --- |
| 环境配置 | git config --global user.name "用户名" | 配置全局提交用户名 |
|  | git config --global user.email "邮箱" | 配置全局提交邮箱 |
|  | git config --list | 查看当前所有 Git 配置信息 |
| 本地仓库初始化与状态 | git init | 创建本地仓库 |
|  | git status | 查看工作区 / 暂存区文件状态 |
|  | git diff | 查看「工作区」与「暂存区」的文件差异 |
|  | git diff --staged | 查看「暂存区」与「本地仓库」的文件差异 |
| 文件提交 | git add <文件名> | 将单个文件添加到暂存区 |
|  | git add . | 将当前目录下所有修改（含新文件）添加到暂存区 |
|  | git commit -m "提交备注" | 将暂存区文件提交到本地仓库（必须写备注） |
| 版本查看 | git log | 查看完整提交历史 |
|  | git log --oneline | 简化版提交历史 |
|  | git log -p | 查看提交的详细代码修改内容 |
|  | git reflog | 查看所有 Git 操作记录 |
|  | git show <提交ID> | 查看指定提交的详细修改内容 |
| 版本回滚与撤销 | git reset --soft <提交ID> | 回滚到指定版本，保留暂存区和工作区修改 |
|  | git reset --mixed <提交ID> | 回滚到指定版本，保留工作区修改，清空暂存区（默认模式） |
|  | git reset --hard <提交ID> | 回滚到指定版本，清空所有修改（工作区 + 暂存区，慎用） |
|  | git checkout -- <文件名> | 撤销工作区文件的修改，恢复到最近一次提交状态 |
|  | git checkout HEAD <文件名> | 撤销暂存区文件的修改，恢复到工作区 |
| 远程仓库操作 | git push origin <本地分支名>:<远程分支名> | 将本地分支推送到指定远程分支 |
|  | git push origin --delete <远程分支名> | 删除远程仓库的指定分支 |
|  | git pull origin <分支名> | 拉取远程仓库代码并合并到当前本地分支 |
|  | git fetch origin | 拉取远程仓库最新代码，但不合并到本地分支 |
|  | git clone <远程仓库地址> | 克隆远程仓库到本地（含完整提交历史） |
|  | git remote add origin <远程仓库地址> | 关联本地仓库与远程仓库 |
|  | git remote -v | 查看所有关联的远程仓库地址 |
|  | git remote set-url origin <新地址> | 修改已关联的远程仓库地址 |
|  | git remote remove origin | 删除关联的远程仓库 |
| 分支管理 | git branch | 查看所有本地分支（* 标记当前所在分支） |
|  | git branch -a | 查看所有本地 + 远程分支 |
|  | git checkout <分支名> | 切换到指定分支 |
|  | git checkout -b <分支名> | 创建并切换到新分支 |
|  | git merge <被合并的分支名> | 将指定分支合并到当前分支 |
| 临时修改管理 | git stash | 暂存当前工作区的所有修改（不提交，切换分支时用） |
|  | git stash list | 查看所有暂存的修改记录 |
|  | git stash pop | 恢复最近一次暂存的修改，同时删除暂存记录 |
|  | git stash apply | 恢复最近一次暂存的修改，保留暂存记录 |
|  | git stash clear | 删除所有暂存的修改记录（慎用） |
| 标签管理 | git tag | 查看所有本地标签 |
|  | git tag -a v1.0 -m "版本1.0 正式发布" | 创建带备注的标签（用于标记版本，如 v1.0、v2.0） |
|  | git push origin v1.0 | 将指定标签推送到远程仓库 |
|  | git push origin --tags | 将所有本地标签推送到远程仓库 |
|  | git tag -d v1.0 | 删除本地标签 |
|  | touch .gitignore | 创建.gitignore文件 |
|  | git check-ignore -v <文件名> | 检查文件是否被忽略，查看对应的忽略规则 |
| 仓库清理 | git clean -n | 预览将要被删除的未跟踪文件 |
|  | git clean -f | 删除所有未跟踪的文件（慎用） |
|  | git clean -fd | 删除所有未跟踪的文件和目录（慎用） |

****
****
****


****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****




****

### 三、常见问题 ＆ 避坑指南

这里整理了最常见的5个问题，附解决方法：

**（1）问题1：提交代码时，提示“Please tell me who you are”**

解决方法：

忘记配置用户信息了，执行以下命令配置即可：

```c
git config --global user.name "你的用户名"

git config --global user.email "你的邮箱@xxx.com"
```

![image](./images/02.png)

![image](./images/03.png)

**（2）问题2：push推送时，提示“fatal: could not read Username for 'https://gitee.com': No such file or directory”**

解决方法：

远程仓库地址复制错误，或未登录Gitee，重新复制远程仓库地址，重新执行`git push`，弹出登录窗口时正确登录即可。

**（3）问题3：提交备注写错了，想修改**

解决方法：

如果是最后一次提交，输入命令：

```c
git commit --amend
```

此时会打开编辑器，修改备注后保存即可；如果是之前的提交，不建议修改（会影响版本记录）。

![image](./images/04.png)

![image](./images/05.png)

**（4）****问题4：不小心把错误的文件添加到暂存区，想撤销**

解决方法：

如果想撤销单个文件，输入命令：

```c
# 比如：git reset test.txt

git reset [文件名]
```

就能将该文件从暂存区撤销回工作区。

![image](./images/06.png)

如果想撤销所有暂存区的文件，输入命令：

```c
git reset
```

**（5）****问题5：分支名写错了，想修改**

解决方法：

未推送远程的分支，输入：

```c
# 比如：git branch -m feature-brunch feature-branch
git branch -m [旧分支名] [新分支名]
```

![image](./images/07.png)

如果已经推送远程，需要先删除远程旧分支，再推送新分支：

```c
git push origin --delete [旧分支名]

git push origin [新分支名]
```
