---
name: image-compress
description: 把作业照片压缩并规范化命名后存入 assets/ch<NN>/，供练习存档引用。用于「把这几页图存进仓库」的请求；默认长边 2000、质量 85，约压到原图 10%，同时按 EXIF 摆正、剥离元数据。
---

# 作业图片压缩入库

## 何时用

用户上传作业照片、且**该页含手绘示意图**时，才把图片存进 `assets/`。

按 `exercises/EXERCISE_FORMAT.md` 的「图片」一节：

- 手写正文（推导、算式、数值计算）**只做 LaTeX 转写，不存图**；
- 只有棋盘、拼块、地图、数独盘面这类无法用文字表达的内容才存整页图；
- 不必裁剪，不要为了省空间去裁图。

## 命令

```sh
# 1. 先确认页码顺序（照片文件名的时间序常常和页码不一致）
#    生成小图预览，逐个看一眼
uv run --with pillow python -c "
from PIL import Image, ImageOps
import sys, os
os.makedirs('tmp/preview', exist_ok=True)
for p in sys.argv[1:]:
    im = ImageOps.exif_transpose(Image.open(p)).convert('RGB')
    im.thumbnail((520, 520))
    out = 'tmp/preview/' + os.path.basename(p)
    im.save(out, quality=70); print(out, im.size)
" ~/Downloads/a.jpg ~/Downloads/b.jpg

# 2. 试算（不写文件），确认输出名与体积
uv run .agents/skills/image-compress/scripts/compress_image.py photo1.jpg photo2.jpg \
    --chapter 1 --date 2026-11-30 --ex 4b --dry-run

# 3. 正式压缩（输入顺序 = 页码顺序）
uv run .agents/skills/image-compress/scripts/compress_image.py photo1.jpg photo2.jpg \
    --chapter 1 --date 2026-11-30 --ex 4b
```

脚本会打印可直接粘进存档的 Markdown 引用：

```
![2026-11-30-ex4b-p1](../../assets/ch01/2026-11-30-ex4b-p1.jpg)
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `--chapter` | 章节号，`1` 或 `ch01` → 输出到 `assets/ch01/` |
| `--date` | `YYYY-MM-DD`，与存档文件同名 |
| `--ex` | 题号，与存档文件名的 ex 部分一致（`4a`、`25`、`3+5+8`） |
| `--pages` | 页码列表，如 `2,1`；默认按输入顺序 `1,2,3…` |
| `--max-edge` | 长边上限，默认 2000；小字号或细节多可设 2400 |
| `--quality` | JPEG 质量，默认 85；手写体不建议低于 75 |
| `--format` | `jpeg`（默认）/ `webp` / `png` |
| `--dry-run` | 只报告尺寸与命名，不写文件 |

## 输出命名

`assets/ch<NN>/<YYYY-MM-DD>-ex<题号>-p<页码>.jpg`

`ch<NN>`、`ex<题号>` 与 `exercises/ch<NN>/<YYYY-MM-DD>-ex<题号>-<slug>.md` 保持一致，便于从存档反查原图。

## 注意

- **先看图确认页码**：照片常按修改时间命名（如 `1796036161106.jpg`），时间顺序与笔记页码可能相反。用第 1 步的预览核对，别只靠文件名排序。
- 脚本会按 EXIF 摆正方向、剥离元数据（手机原图元数据常有几十 KB）、转 RGB（透明底填白）。
- 找不到上传的图片时：附件不一定落盘，先在 `~/Downloads`、`~/Pictures`、`%TEMP%` 按时间筛（`find ... -newermt`），或直接问用户要文件路径。
- 存档里引用的相对路径是 `../../assets/ch<NN>/...`（存档位于 `exercises/ch<NN>/`）。
