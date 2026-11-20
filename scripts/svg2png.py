#!/usr/bin/env python3
"""SVG -> PNG 批量转换（Chrome / Edge headless 渲染，保留中文字体）。

无需第三方 Python 包，依赖本机 Chrome 或 Edge。

用法:
    python scripts/svg2png.py <目录或若干 .svg 文件> [--scale 2] [--chrome <exe路径>]

默认输出：与 SVG 同目录、同名 .png；--scale 为设备像素倍率（2 表示 2 倍图）。
"""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def find_chrome() -> str | None:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    return None


def convert(svg: Path, chrome: str, scale: float) -> tuple[Path, int, int]:
    text = svg.read_text(encoding="utf-8")
    text = re.sub(r"<\?xml[^>]*\?>\s*", "", text, count=1)

    m = re.search(r"<svg\b[^>]*\bviewBox\s*=\s*[\"']0\s+0\s+([\d.]+)\s+([\d.]+)[\"']", text)
    if not m:
        raise ValueError(f"{svg.name}: 找不到 viewBox")
    w, h = float(m.group(1)), float(m.group(2))

    # 给 <svg> 根元素注入固定 width/height（CSS 像素），避免浏览器按视口自适应缩放
    tag_m = re.search(r"<svg\b[^>]*>", text)
    if not tag_m:
        raise ValueError(f"{svg.name}: 找不到 <svg> 根元素")
    tag = re.sub(r"\s(?:width|height)\s*=\s*[\"'][^\"']*[\"']", "", tag_m.group(0))
    tag = tag.rstrip()[:-1].rstrip() + f' width="{w:g}" height="{h:g}">'
    text = text[:tag_m.start()] + tag + text[tag_m.end():]

    html = (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        "<style>html,body{margin:0;padding:0;background:#ffffff}svg{display:block}</style>"
        "</head><body>" + text + "</body></html>"
    )

    out = svg.with_suffix(".png").resolve()  # Chrome 需绝对路径，否则按自身 cwd 写入失败
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        html_path = td / "wrap.html"
        html_path.write_text(html, encoding="utf-8")
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            f"--force-device-scale-factor={scale:g}",
            f"--window-size={round(w)},{round(h)}",
            f"--user-data-dir={td / 'profile'}",
            f"--screenshot={out}",
            html_path.as_uri(),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"Chrome 渲染失败 ({svg.name}): rc={r.returncode}\n{r.stderr[-800:]}")

    return out, round(w * scale), round(h * scale)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+", help="目录或 .svg 文件")
    ap.add_argument("--scale", type=float, default=2.0, help="设备像素倍率，默认 2")
    ap.add_argument("--chrome", default=None, help="Chrome/Edge 可执行文件路径")
    args = ap.parse_args()

    chrome = args.chrome or find_chrome()
    if not chrome or not Path(chrome).exists():
        print("错误：未找到 Chrome / Edge，可用 --chrome 指定路径", file=sys.stderr)
        return 1

    files: list[Path] = []
    for p in args.paths:
        path = Path(p)
        if path.is_dir():
            files.extend(sorted(path.glob("*.svg")))
        elif path.suffix.lower() == ".svg":
            files.append(path)
    if not files:
        print("错误：没有找到 .svg 文件", file=sys.stderr)
        return 1

    print(f"浏览器: {chrome}\n倍率  : {args.scale:g}x\n")
    ok = 0
    for f in files:
        try:
            out, w, h = convert(f, chrome, args.scale)
            print(f"OK  {f.name} -> {out.name}  {w}x{h}  {out.stat().st_size} B")
            ok += 1
        except Exception as e:
            print(f"FAIL {f.name}: {e}", file=sys.stderr)
    print(f"\n完成 {ok}/{len(files)}")
    return 0 if ok == len(files) else 1


if __name__ == "__main__":
    sys.exit(main())
