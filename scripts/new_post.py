#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
new_post.py — 按仓库约定创建一篇新文章的骨架。

用法：
    python scripts/new_post.py "RV1126B NPU 初始化失败排查" --labels 驱动,算法
    python scripts/new_post.py "XXX" --slug xxx --date 2026-10-29 --product EASY-EAI-Nano-TB
    python scripts/new_post.py "XXX" --draft      # 建在 drafts/ 而不是 posts/

生成内容：<posts|drafts>/YYYY-MM-DD-slug/article.md + images/ 目录，正文预置实战型结构骨架。
"""

import argparse
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TEMPLATE = """---
post_id:                       # 发布后回填社区文章 ID
title: "{title}"
date: {date}
updated: {date}
product: "{product}"
labels: [{labels}]
status: {status}
views: 0
images: 0
source: https://developer.easy-eai.com/othersInfo/410
url: ""                        # 社区详情页链接，发布后手填
---

# {title}

## 1. 背景

<!-- 应用场景、软硬件环境：机型、SoC、内核/SDK 版本、复现前置条件 -->

## 2. 问题现象

<!-- 贴核心报错日志或异常输出；日志用代码块，标注执行环境：

```text
[TARGET] # dmesg | tail
```
-->

## 3. 原因分析

<!-- 下沉到机制层：内核子系统、内存分配、驱动生命周期、DTS 配置等 -->

## 4. 解决步骤

<!-- 可复现的命令与源码，命令标注 HOST / TARGET / U-BOOT -->

## 5. 验证

<!-- 验证方法、关键输出、覆盖范围；未做的测试要写明 -->

## 6. 总结

<!-- 踩坑教训、规避同类问题的最佳实践 -->
"""


def slugify(title):
    """中文标题无法自动音译，回退为日期 + 短哈希占位，由人工改成有意义的英文 slug。"""
    import hashlib
    h = hashlib.md5(title.encode("utf-8")).hexdigest()[:6]
    return "post-" + h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("title", help="文章标题")
    ap.add_argument("--slug", help="英文短名（目录用），默认自动生成占位")
    ap.add_argument("--date", default=date.today().isoformat(), help="首发日期 YYYY-MM-DD")
    ap.add_argument("--product", default="EASY-EAI-Nano-TB", help="目标机型")
    ap.add_argument("--labels", default="", help="社区标签，逗号分隔")
    ap.add_argument("--draft", action="store_true", help="建到 drafts/ 且 status=draft")
    ap.add_argument("--type", choices=["practice", "theory"], default="practice",
                    help="practice=实战型骨架；theory=原理型骨架")
    ap.add_argument("--force", action="store_true", help="目录已存在时覆盖")
    args = ap.parse_args()

    slug = args.slug or slugify(args.title)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        print("slug 只能是小写字母、数字和连字符：%s" % slug)
        return 1

    base = os.path.join(ROOT, "drafts" if args.draft else "posts")
    folder = os.path.join(base, "%s-%s" % (args.date, slug))
    md_path = os.path.join(folder, "article.md")
    if os.path.exists(md_path) and not args.force:
        print("已存在：%s（加 --force 覆盖）" % md_path)
        return 1

    os.makedirs(os.path.join(folder, "images"), exist_ok=True)
    body = TEMPLATE.format(
        title=args.title,
        date=args.date,
        product=args.product,
        labels=", ".join(x.strip() for x in args.labels.split(",") if x.strip()),
        status="draft" if args.draft else "published",
    )
    with open(md_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print("已创建：%s" % md_path)
    print("下一步：写完正文后跑 python scripts/render_index.py 刷新索引")
    return 0


if __name__ == "__main__":
    sys.exit(main())
