#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
import_posts.py — 把 Easy-EAI 社区作者的线上文章同步到本地 posts/ 目录。

用法（HOST，Windows Git Bash 同样适用）：
    python scripts/import_posts.py            # 全量同步（已存在则跳过）
    python scripts/import_posts.py --force    # 强制重新生成（覆盖本地 md 与图片）
    python scripts/import_posts.py --no-images  # 不下载图片

设计要点：
1. 数据源：GET /api/user/post/?author=<uid>&page_size=100（Django REST，返回 HTML 正文）
2. 正文在 rich_text_content 字段（富文本 HTML），content 字段为空，别取错
3. 图片统一落到 <文章目录>/images/NN.ext，正文用相对路径 ./images/NN.ext 引用
4. front-matter 记录 post_id，便于日后「线上↔本地」对账；url 字段留空人工补
5. 转换采用白名单标签解析，不引入第三方依赖（无需 pip install）
"""

import argparse
import html as html_mod
import json
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

BASE = "https://developer.easy-eai.com"
AUTHOR_ID = 410
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_DIR = os.path.join(ROOT, "posts")
RAW_DIR = os.path.join(ROOT, "raw")

# ---- 文章 slug 映射（按 post_id）。新增线上文章时在此补一行，否则回退为 post-<id> ----
# EXCLUDE_IDS：社区 API 会把问题帖等非博客内容一并返回，这些不同步到本地
EXCLUDE_IDS = {
    669,  # 板卡userdata分区文件系统数据损坏（问题帖，非博客文章）
}
SLUGS = {
    670: "usb-auto-mount-monster",
    377: "decrypt-loop-device",
    384: "rockchip-raw-capture-guide",
    434: "update-rknpu-driver-kernel",
    448: "rknn-version-migration",
    449: "miniforge3-basic-commands",
    454: "emmc-read-write-test",
    455: "emmc-erase-test",
    458: "virtual-memory-create-monitor",
    459: "git-core-commands-faq",
    470: "gstreamer-ts-playback",
    471: "serial-port-not-detected",
    474: "imx450-camera-test-command",
    475: "vm-network-disappear",
    483: "one-device-one-code-encryption",
    491: "change-hostname",
    507: "touchscreen-qt-rotation",
    508: "scp-remote-host-key-changed",
    514: "systemd-xfce-remote-desktop",
    516: "check-ddr-emmc-size",
    517: "enter-uboot",
    525: "mobaxterm-tunneling",
    532: "ssh-password-login-failed",
    536: "vim-tips",
    542: "proc-filesystems-nodev",
    543: "check-loop-config",
    563: "ethernet-performance-stress-test",
    564: "kernel-module-dependency",
    569: "standard-stress-stability-test",
    572: "networkmanager-gui-integration",
    578: "disk-space-reserved-expansion",
    582: "uboot-command-cheatsheet",
    583: "check-disk-and-memory",
    585: "usb-device-enumeration-check",
    592: "enable-iptables-kernel",
    602: "grep-pipeline-log-debug",
    605: "cpu-core-offline-power",
    612: "emmc-sdcard-hardware-info",
    613: "gpio-pin-status-check",
    619: "bashrc-terminal-efficiency",
    625: "lru-cache-c-implementation",
    629: "sdk-build-error",
    630: "find-iqfile-in-sdk",
    645: "lru-cache-series-1",
    646: "lru-cache-series-2",
    648: "lru-cache-series-3",
    655: "linux-links-hard-soft",
    732: "free-memory-map",
    736: "read-io-stack",
}


# --------------------------------------------------------------------------
# HTML -> Markdown
# --------------------------------------------------------------------------
BLOCK_TAGS = {"p", "div", "section", "figure", "figcaption", "blockquote"}


class MDConverter(HTMLParser):
    """把社区富文本 HTML 转成带 GitHub 风格的 Markdown。

    只处理博客正文里实际出现的标签（h1-h6/p/div/pre/code/ul/ol/li/table/img/a/strong/em/br/span），
    未知标签按透明容器处理——宁可少一层样式，也不要凭空生成错误结构。
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []          # 输出块：str 或 ("img", src)
        self.buf = []             # 行内缓冲
        self.pending = None       # 当前块的类型标记
        self.head = 0             # 标题级别
        self.pre = False
        self.prebuf = []
        self.lang = ""
        self.lists = []           # [[kind, counter], ...]
        self.tbl = 0
        self.rows = []
        self.row = None
        self.cell = None
        self.cell_is_th = False
        self.href = None
        self.images = []          # 按出现顺序记录图片 src

    # ---- 内部工具 ----
    def _flush(self):
        text = "".join(self.buf)
        text = text.replace("\xa0", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = text.strip()
        self.buf = []
        if not text:
            self.pending = None
            self.head = 0
            return

        if self.head:
            level = min(self.head + 1, 6)   # 正文 h1 降为 ##，与文章标题区分
            clean = text.replace("\n", " ").replace("**", "").replace("*", "")
            self.blocks.append("%s %s" % ("#" * level, clean))
        elif self.pending and self.pending[0] == "li":
            depth, marker = self.pending[1], self.pending[2]
            indent = "  " * depth
            body = text.replace("\n", " ").strip()
            self.blocks.append("%s%s %s" % (indent, marker, body))
        else:
            self.blocks.append(self._escape_block_start(text))
        self.pending = None
        self.head = 0

    @staticmethod
    def _escape_block_start(text):
        """正文里的 shell 注释（如 `# 查看 loop 设备`）会被 Markdown 当成标题，
        逐行转义行首的 # 和 >，保证渲染后仍是普通文字。"""
        out = []
        for line in text.split("\n"):
            m = re.match(r"^(\s*)([#>])(\s)", line)
            if m:
                line = "%s\\%s%s" % (m.group(1), m.group(2), line[len(m.group(1)) + 1:])
            out.append(line)
        return "\n".join(out)

    def _flush_pre(self):
        code = "".join(self.prebuf)
        code = code.replace("\xa0", " ")
        code = code.strip("\n")
        self.prebuf = []
        self.pre = False
        if not code.strip():
            return
        self.blocks.append("```%s\n%s\n```" % (self.lang, code))
        self.lang = ""

    # ---- 解析回调 ----
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "br":
            if self.pre:
                self.prebuf.append("\n")
            else:
                self.buf.append("  \n")
            return
        if tag in BLOCK_TAGS:
            self._flush()
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self.head = int(tag[1])
        elif tag in ("strong", "b"):
            self.buf.append("**")
        elif tag in ("em", "i"):
            self.buf.append("*")
        elif tag == "code":
            if not self.pre:
                self.buf.append("`")
        elif tag == "a":
            self.href = a.get("href") or ""
            self.href_mark = len(self.buf)   # 记住链接文字起点，结束时只包裹这一段
        elif tag == "img":
            src = a.get("src") or ""
            if src:
                self._flush()
                self.images.append(src)
                self.blocks.append(("img", src))
        elif tag == "pre":
            self._flush()
            cls = a.get("class") or ""
            m = re.search(r"language-([\w+#-]+)", cls)
            self.lang = m.group(1) if m else ""
            self.pre = True
            self.prebuf = []
        elif tag in ("ul", "ol"):
            self._flush()
            self.lists.append([tag, 0])
        elif tag == "li":
            self._flush()
            depth = max(len(self.lists) - 1, 0)
            marker = "-"
            if self.lists and self.lists[-1][0] == "ol":
                self.lists[-1][1] += 1
                marker = "%d." % self.lists[-1][1]
            self.pending = ("li", depth, marker)
        elif tag == "table":
            self._flush()
            self.tbl = 1
            self.rows = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
            self.cell_is_th = tag == "th"
        elif tag == "span":
            # 社区编辑器用 span + background-color 标注命令/路径/文件名。
            # 纯 ASCII 且不太长的按行内代码还原，含中文的属于正文强调，拍平即可。
            style = (a.get("style") or "").replace(" ", "")
            if "background-color" in style:
                self.hl_mark = len(self.buf)
                self.in_hl = True

    def handle_endtag(self, tag):
        if tag in BLOCK_TAGS:
            self._flush()
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
        elif tag in ("strong", "b", "em", "i"):
            self.buf.append("**" if tag in ("strong", "b") else "*")
        elif tag == "span":
            if getattr(self, "in_hl", False):
                start = getattr(self, "hl_mark", None)
                self.in_hl = False
                if start is not None and len(self.buf) > start:
                    seg = "".join(self.buf[start:])
                    plain = seg.replace("**", "").strip()   # 只去粗体标记，保留 * 等命令字符
                    if plain and not re.search(r"[\u4e00-\u9fff]", plain) and len(plain) <= 120:
                        del self.buf[start:]
                        self.buf.append("`%s`" % plain)
        elif tag == "code":
            if not self.pre:
                self.buf.append("`")
        elif tag == "a":
            href, start = self.href, getattr(self, "href_mark", None)
            self.href = None
            if href and start is not None and len(self.buf) > start:
                # 只把本 <a> 内的文字包成 Markdown 链接，不影响外层文本
                text = "".join(self.buf[start:])
                del self.buf[start:]
                self.buf.append("[%s](%s)" % (text, href))
        elif tag == "pre":
            self._flush_pre()
        elif tag in ("ul", "ol"):
            self._flush()
            if self.lists:
                self.lists.pop()
        elif tag == "li":
            self._flush()
        elif tag in ("td", "th"):
            if self.cell is not None and self.row is not None:
                txt = re.sub(r"\s+", " ", "".join(self.cell)).strip()
                self.row.append((txt, self.cell_is_th))
            self.cell = None
        elif tag == "tr":
            if self.row:
                self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            self.tbl = 0
            self._emit_table()
            self.rows = []

    def handle_data(self, data):
        if self.pre:
            self.prebuf.append(data)
        elif self.cell is not None:
            self.cell.append(data)
        else:
            self.buf.append(data)

    # ---- 表格 ----
    def _emit_table(self):
        rows = [r for r in self.rows if r]
        if not rows:
            return
        width = max(len(r) for r in rows)
        norm = []
        for r in rows:
            cells = [c[0].replace("|", "\\|") for c in r]
            cells += [""] * (width - len(cells))
            norm.append(cells)
        header = norm[0]
        lines = ["| " + " | ".join(header) + " |",
                 "|" + "|".join([" --- "] * width) + "|"]
        for r in norm[1:]:
            lines.append("| " + " | ".join(r) + " |")
        self.blocks.append("\n".join(lines))


def html_to_markdown(html):
    conv = MDConverter()
    conv.feed(html or "")
    conv.close()
    conv._flush()
    if conv.pre:
        conv._flush_pre()

    out = []
    for b in conv.blocks:
        if isinstance(b, tuple):
            out.append(("img", b[1]))
        else:
            out.append(("text", b))
    return out, conv.images


# --------------------------------------------------------------------------
# 资源下载
# --------------------------------------------------------------------------
def http_get(url, binary=False, timeout=30):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; articles-sync/1.0)",
        "Accept": "*/*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        ctype = r.headers.get("Content-Type", "")
    return data if binary else data.decode("utf-8", "replace"), ctype


def fetch_posts():
    url = "%s/api/user/post/?author=%d&page=1&page_size=100" % (BASE, AUTHOR_ID)
    raw, _ = http_get(url)
    data = json.loads(raw)
    os.makedirs(RAW_DIR, exist_ok=True)
    with open(os.path.join(RAW_DIR, "posts-%d.json" % AUTHOR_ID), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data.get("results") or []


def guess_ext(url, ctype):
    m = re.search(r"\.(png|jpe?g|gif|webp|bmp|svg)$", url.split("?")[0], re.I)
    if m:
        return m.group(1).lower().replace("jpeg", "jpg")
    ct = (ctype or "").lower()
    for key, ext in (("png", "png"), ("jpeg", "jpg"), ("jpg", "jpg"), ("gif", "gif"),
                     ("webp", "webp"), ("bmp", "bmp"), ("svg", "svg")):
        if key in ct:
            return ext
    return "png"


def download_images(srcs, img_dir):
    """下载图片，返回 {原始src: 相对引用} 映射。同图去重。"""
    os.makedirs(img_dir, exist_ok=True)
    mapping = {}
    n = 0
    for src in srcs:
        if src in mapping:
            continue
        full = src if src.startswith("http") else BASE + src
        n += 1
        try:
            data, ctype = http_get(full, binary=True)
        except Exception as e:
            print("  [warn] 图片下载失败 %s: %s" % (src, e))
            mapping[src] = None
            continue
        name = "%02d.%s" % (n, guess_ext(src, ctype))
        with open(os.path.join(img_dir, name), "wb") as f:
            f.write(data)
        mapping[src] = name
    return mapping


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def yaml_str(s):
    s = (s or "").replace("\\", "\\\\").replace('"', '\\"')
    return '"%s"' % s


def build_front_matter(p, img_count):
    labels = [l.get("name", "") for l in (p.get("labels") or []) if l.get("name")]
    product = (p.get("product") or {}).get("name") or ""
    lines = ["---"]
    lines.append("post_id: %s" % p.get("id"))
    lines.append("title: %s" % yaml_str(p.get("title")))
    lines.append("date: %s" % str(p.get("created_at", ""))[:10])
    lines.append("updated: %s" % str(p.get("updated_at", ""))[:10])
    lines.append("product: %s" % yaml_str(product))
    lines.append("labels: [%s]" % ", ".join(labels))
    lines.append("status: published")
    lines.append("views: %s" % p.get("view_count", 0))
    lines.append("likes: %s" % p.get("like_count", 0))
    lines.append("images: %d" % img_count)
    lines.append("source: %s/othersInfo/%d" % (BASE, AUTHOR_ID))
    lines.append("url: \"\"            # 社区详情页链接，发布后手填")
    lines.append("---")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆盖已存在的文章目录")
    ap.add_argument("--no-images", action="store_true", help="只导出正文，不下载图片")
    args = ap.parse_args()

    print("[1/3] 拉取线上文章列表 ...")
    posts = fetch_posts()
    print("      共 %d 篇" % len(posts))

    print("[2/3] 转换正文并下载图片 ...")
    made = skipped = 0
    for p in sorted(posts, key=lambda x: str(x.get("created_at", ""))):
        pid = p["id"]
        if pid in EXCLUDE_IDS:   # 非博客文章（问题帖等），不同步
            continue
        date = str(p.get("created_at", ""))[:10]
        slug = SLUGS.get(pid, "post-%d" % pid)
        folder = os.path.join(POSTS_DIR, "%s-%s" % (date, slug))
        md_path = os.path.join(folder, "article.md")
        if os.path.exists(md_path) and not args.force:
            skipped += 1
            continue

        blocks, srcs = html_to_markdown(p.get("rich_text_content") or "")

        mapping = {}
        if srcs and not args.no_images:
            mapping = download_images(srcs, os.path.join(folder, "images"))

        body = []
        for kind, val in blocks:
            if kind == "img":
                local = mapping.get(val)
                if local:
                    body.append("![image](./images/%s)" % local)
                else:
                    body.append("<!-- 图片下载失败，原地址：%s -->" % val)
            else:
                body.append(val)

        os.makedirs(folder, exist_ok=True)
        content = build_front_matter(p, len([1 for k, _ in blocks if k == "img"]))
        content += "\n\n# %s\n\n" % (p.get("title") or "")
        content += "\n\n".join(body).strip() + "\n"
        with open(md_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        made += 1
        print("  [ok] %s  (%d 图)" % (os.path.basename(folder), len(srcs)))

    print("[3/3] 完成：新建 %d 篇，跳过 %d 篇（已存在）" % (made, skipped))
    print("      原始 JSON 快照：raw/posts-%d.json" % AUTHOR_ID)


if __name__ == "__main__":
    sys.exit(main())
