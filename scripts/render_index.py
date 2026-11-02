#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_index.py — 扫描 posts/ 下所有 article.md 的 front-matter，重建 INDEX.md。

用法：
    python scripts/render_index.py

约定：INDEX.md 是生成物，手改会在下次运行时被覆盖；要改内容请改各篇 front-matter。
"""

import os
import re
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_DIR = os.path.join(ROOT, "posts")
INDEX_PATH = os.path.join(ROOT, "INDEX.md")


def parse_front_matter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    meta = {}
    for line in m.group(1).split("\n"):
        if ":" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        v = v.split("#")[0].strip() if v.strip().startswith('"') is False else v.strip()
        v = v.strip()
        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        elif v.startswith("[") and v.endswith("]"):
            v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
        meta[k.strip()] = v
    return meta


def main():
    rows = []
    for name in sorted(os.listdir(POSTS_DIR)):
        d = os.path.join(POSTS_DIR, name)
        md = os.path.join(d, "article.md")
        if not os.path.isdir(d) or not os.path.exists(md):
            continue
        meta = parse_front_matter(md)
        if not meta:
            print("[warn] 缺少 front-matter：%s" % md)
            continue
        meta["_dir"] = name
        rows.append(meta)

    rows.sort(key=lambda r: (str(r.get("date", "")), str(r.get("post_id", ""))), reverse=True)

    stats = {}
    for r in rows:
        for lb in (r.get("labels") or []):
            stats[lb] = stats.get(lb, 0) + 1
    products = {}
    for r in rows:
        p = r.get("product") or "(未标注)"
        products[p] = products.get(p, 0) + 1

    out = []
    out.append("# 文章索引")
    out.append("")
    out.append("> 本文件由 `scripts/render_index.py` 自动生成，请勿手工编辑。")
    out.append("> 最后更新：%s　｜　共 %d 篇" % (datetime.now().strftime("%Y-%m-%d %H:%M"), len(rows)))
    out.append("")
    out.append("## 全部文章（按发布日期倒序）")
    out.append("")
    out.append("| 日期 | 标题 | ID | 机型 | 标签 | 浏览 |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for r in rows:
        title = str(r.get("title", "")).replace("|", "\\|")
        link = "./posts/%s/article.md" % r["_dir"]
        labels = "、".join(r.get("labels") or [])
        out.append("| %s | [%s](%s) | %s | %s | %s | %s |" % (
            r.get("date", ""), title, link, r.get("post_id", ""),
            r.get("product", ""), labels, r.get("views", "")))
    out.append("")
    out.append("## 按标签分布")
    out.append("")
    out.append("| 标签 | 篇数 |")
    out.append("| --- | --- |")
    for k, v in sorted(stats.items(), key=lambda x: -x[1]):
        out.append("| %s | %d |" % (k, v))
    out.append("")
    out.append("## 按机型分布")
    out.append("")
    out.append("| 机型 | 篇数 |")
    out.append("| --- | --- |")
    for k, v in sorted(products.items(), key=lambda x: -x[1]):
        out.append("| %s | %d |" % (k, v))
    out.append("")

    with open(INDEX_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print("已生成 INDEX.md：%d 篇，%d 个标签" % (len(rows), len(stats)))


if __name__ == "__main__":
    sys.exit(main())
