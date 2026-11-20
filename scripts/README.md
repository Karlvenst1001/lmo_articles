# scripts/ — 工具脚本

| 文件 | 用途 | 运行方式 |
|---|---|---|
| `import_posts.py` | 从社区 API 拉取已发布文章到本地 `posts/`（含 SLUGS 映射、排除 669） | `python scripts/import_posts.py` |
| `render_index.py` | 扫描 `posts/` 重新生成 `INDEX.md` | `python scripts/render_index.py` |
| `new_post.py` | 按模板新建文章目录（article.md + images/） | `python scripts/new_post.py <slug> <标题>` |
| `logkit.sh` | 日志检索函数集：关键词定位 / 上下文 / 截段 / 启动阶段索引 | `source scripts/logkit.sh` |
| `svg2png.py` | SVG→PNG 批量转换（调用本机 Chrome/Edge headless，2 倍图，中文字体无损） | `python scripts/svg2png.py <目录或 .svg ...>` |

## logkit.sh 使用说明

串口/内核日志快速检索，纯系统命令组合（grep/sed/less/diff），无第三方依赖，Git Bash 与 Linux 通用。对象不限串口抓取文件：板卡进系统后，同样可直接用于 `/var/log` 下的日志（`syslog` 全量、`kern.log` 内核分组；`syslog.1`、`*.gz` 是 logrotate 轮替产物，压缩包用 zgrep）。

**启用（一次性加载）**：

```bash
source scripts/logkit.sh
```

**长期使用**：在 `~/.bashrc`（Git Bash 是 `~/.bash_profile`）里加一行：

```bash
source /d/self_info/articles/scripts/logkit.sh
```

**四个函数**：

| 函数 | 参数 | 作用 | 示例 |
|---|---|---|---|
| `lg` | 关键词 文件 | 带行号、忽略大小写、高亮、分页查关键词 | `lg "fit magic" boot.log` |
| `lgc` | 关键词 文件 | 同 `lg`，额外显示匹配行前后各 3 行 | `lgc "no bootable slot" boot.log` |
| `seg` | 起始关键字 结束关键字 文件 | 按起止关键字截取日志段（含首尾行） | `seg "U-Boot SPL" "Starting kernel" boot.log` |
| `phase` | 文件 | 打印启动日志的阶段索引（每级引导所在行号） | `phase boot.log` |

**典型工作流**（对应启动链路排障）：

```bash
phase boot.log                       # 1. 每级引导在哪一行
seg "U-Boot SPL" "Starting kernel" boot.log | grep -niE 'fail|error'   # 2. 段内找异常
lgc "magic" boot.log                 # 3. 异常行前后上下文
diff -u ok.log bad.log | less -R     # 4. 与正常基线对比
```

**已知坑**（串口日志特有）：

- 串口抓的日志常含 NUL 字节，grep 会当二进制处理——**`lg`/`lgc`/`phase` 已内置 `-a` 自动兼容**；手写裸 grep 时需自己加：`grep -an "DDR" boot.log`
- Windows 侧抓取是 CRLF 行尾，行尾匹配失败先转换：`tr -d '\r' < boot.log > boot-lf.log`
- 关键词含正则元字符（`-123`、`[  OK  ]`）时用 `grep -F`，或改用不含元字符的词

## svg2png.py 使用说明

文章配图以 SVG 为可编辑源，社区博客上传需要 PNG。本脚本调用本机 Chrome/Edge 的 headless 模式渲染，中文按系统字体（微软雅黑）呈现，**无需安装 cairosvg / inkscape / ImageMagick**。

```bash
# 转换整个目录（默认 2 倍图，输出到同目录同名 .png）
python scripts/svg2png.py drafts/2026-11-19-video-codec/images

# 只转指定文件、改倍率、指定浏览器
python scripts/svg2png.py a.svg b.svg --scale 1
python scripts/svg2png.py images/ --chrome "C:/Program Files/Google/Chrome/Application/chrome.exe"
```

要点：

- 输出与 SVG 同名（`01-bitrate.svg` → `01-bitrate.png`），SVG 保留为源文件
- 按 SVG 的 `viewBox` 注入固定 `width`/`height` 再截图，输出尺寸 = viewBox × `--scale`（默认 2 倍，680 宽 → 1360 宽）
- 文字遮挡、越界这类问题在 PNG 里比在编辑器里明显，转完建议逐张目视检查
