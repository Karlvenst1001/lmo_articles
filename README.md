# articles — Easy-EAI 社区博客创作工作区

Easy-EAI 开发者社区（https://www.easy-eai.com/）技术博客的内容仓库。
作者：**MJyang**（社区 userId = 410）。

## 目录结构

```
articles/
├── INDEX.md              # 文章总索引（脚本生成，勿手改）
├── README.md             # 本文件，目录与写作约定
├── posts/                # 正式文章：一篇一个文件夹
│   └── 2026-10-24-linux-links-hard-soft/
│       ├── article.md    # 正文（带 front-matter）
│       ├── images/       # 本文配图，按 01.png、02.png 编号
│       └── notes.md      # 素材笔记（可选）
├── drafts/               # 选题、半成品、待补信息的稿子
├── assets/               # 跨文章复用的素材（示意图模板、测试数据、日志样本）
├── archive/              # 已下线、被系列文取代的旧稿
├── raw/                  # 线上 API 原始 JSON 快照（可追溯，勿手工编辑）
├── scripts/              # 同步与索引脚本
└── .workbuddy/           # 工作记忆，非内容区
```

## 命名规范

| 对象 | 规则 | 示例 |
|---|---|---|
| 文章目录 | `YYYY-MM-DD-<英文slug>`，日期取**首发日期** | `2026-10-10-lru-cache-series-1` |
| 正文 | 固定 `article.md` | — |
| 配图 | `NN.png`，两位序号，按正文出现顺序 | `images/03.png` |
| 系列文 | slug 带统一前缀 + `-1/-2/-3` | `lru-cache-series-1` |
| 草稿 | `drafts/YYYY-MM-DD-<slug>.md` | `drafts/2026-10-29-rv1126b-npu-init.md` |

新建文章用脚本建骨架（自动带 front-matter 和 images 目录）：

```bash
python scripts/new_post.py "RV1126B NPU 初始化失败排查" --product EASY-EAI-Nano-TB --labels 驱动,算法
```

## front-matter 字段

每篇 `article.md` 头部必须有 YAML front-matter，索引和线上对账都依赖它：

```yaml
---
post_id: 645                  # 线上文章 ID；草稿留空
title: "LRU缓存原理与C语言实现：嵌入式开发实战详解（一）"
date: 2026-10-10              # 首发日期，改稿不改这个
updated: 2026-10-10
product: "EASY-EAI-Nano-TB"   # 机型：Nano-TB / Monster / Orin-Nano / RV1126B
labels: [算法, 应用开发]       # 对应社区标签，英文标签保持原样（CAMERA、UBOOT）
status: published             # draft | review | published | archived
views: 34                     # 同步时自动刷新，无需手填
images: 5
source: https://developer.easy-eai.com/othersInfo/410
url: ""                       # 社区详情页链接，发布后手填
---
```

`status` 流转：`draft` →（定稿）`review` →（发布并回填 post_id/url）`published` →（下线）`archived`。

## 图片约定

- 正文用**相对路径**引用：`![说明](./images/01.png)`，保证本地预览、迁移、打包都不失效。
- 图片跟着文章走，不放公共目录；确实跨文复用的放 `assets/`，正文用 `../../assets/xxx.png`。
- 发布到社区时按编辑器要求重新上传，**图序不要变**——文中的"如下图"全靠顺序对齐。
- 正文里图片说明尽量写清楚（`![J5 引脚定义](./images/02.png)`），比 `![image]` 更利于日后检索。

## 脚本

| 脚本 | 作用 |
|---|---|
| `scripts/import_posts.py` | 拉取线上全部文章 → 转 Markdown + 下载图片到 `posts/`。`--force` 覆盖重生成，`--no-images` 跳过图片 |
| `scripts/render_index.py` | 扫描 front-matter 重建 `INDEX.md` |
| `scripts/new_post.py` | 按命名规范创建新文章骨架 |

依赖：Python 3.8+ 标准库，无需 pip 安装。

## 写作与发布流程

1. **选题**：在 `drafts/` 建稿，front-matter 里 `status: draft`、`post_id` 留空。
2. **写作**：按模板落笔（实战型：背景/现象/原因/步骤/总结；原理型：简介/理论/实现/总结），配图放同目录 `images/`。
3. **自查**：命令是否标注执行环境（HOST/TARGET/U-BOOT）、步骤能否复现、结论是否有实测支撑。
4. **发布**：贴到社区 → 把返回的文章 ID 和链接回填 front-matter → `status: published`。
5. **入库**：跑 `python scripts/render_index.py` 刷新索引。
6. **改稿**：以本地为准，改完重新发布并更新 `updated`；线上单方面改过的，用 `import_posts.py --force` 拉回对比。

## 已有存量

线上 46 篇已全量归档到 `posts/`（2026-10-29 同步）。转换规则说明：

- 富文本里 `background-color` 高亮的命令/路径 → 行内代码；含中文的强调文字 → 拍平为普通文本。
- 正文 `h1` 统一降为 `##`，`#` 开头的 shell 注释行做转义，避免被当成标题。
- 图片按出现顺序重命名下载，原图 URL 见 `raw/posts-410.json`。
