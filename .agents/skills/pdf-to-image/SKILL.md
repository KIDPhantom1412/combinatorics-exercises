---
name: pdf-to-image
description: 把 PDF（典型是手写笔记导出的 PDF）按页渲染成 JPEG，用于查看内容、确定页码，或直接按 assets 命名规范落盘归档。当用户上传的是手写证明的 PDF 而不是图片时优先用它。
---

# PDF 转图片

## 何时用

- 用户上传的是**手写笔记 PDF**（如 BOOX / 平板导出），不是逐张照片；
- 需要把 PDF 的某几页变成图片，供视觉判读、或存进 `assets/` 供题解引用。

脚本：`scripts/pdf_to_images.py`，依赖 PyMuPDF + Pillow，`uv run` 直接跑。

## 两种模式

| 模式 | 触发方式 | 输出 |
| --- | --- | --- |
| 检视 | 只给 `--pages` | `tmp/pdf-pages/p<N>.jpg`，用来先看清内容 |
| 归档 | 同时给 `--chapter/--date/--ex` | `assets/ch<NN>/<YYYY-MM-DD>-ex<题号>-p<N>.jpg` |

## 标准流程

```sh
# 1. 先看页数
uv run .agents/skills/pdf-to-image/scripts/pdf_to_images.py "/d/netdisk/.../笔记-23.pdf" --list

# 2. 把目标页渲染到 tmp 供查看（低 dpi 够用，省时间）
uv run .agents/skills/pdf-to-image/scripts/pdf_to_images.py "笔记-23.pdf" --pages 6-9 --dpi 200 --max-edge 1400

# 3. 用视觉逐页读：确定题号、页码顺序、哪些页含示意图

# 4. 只把含示意图的页按规范落盘
uv run .agents/skills/pdf-to-image/scripts/pdf_to_images.py "笔记-23.pdf" --pages 8 \
    --chapter 1 --date 2026-11-30 --ex 1 --dpi 300 --max-edge 2000 --quality 85
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `--pages` | 1 起的页码，支持 `6-9`、`3,7,9-`、`all` |
| `--dpi` | 渲染分辨率，默认 300；手写小字看不清时用 400 |
| `--max-edge` | 输出长边上限，默认 2000；`0` 表示不缩放 |
| `--quality` | JPEG 质量，默认 88（归档时常用 85） |
| `--list` | 只打印页数与页面尺寸 |
| `--chapter` / `--date` / `--ex` | 归档模式，命名规则与 `image-compress` 一致 |

## 注意

- **页码是 PDF 物理页，不是笔记软件里显示的页码**。两者常差几页，先用 `--list` 与渲染结果核对。
- 渲染出来的页同样遵守 `exercises/EXERCISE_FORMAT.md` 的「图片」一节：**只有含手绘示意图的页才落盘**，纯文字页转写成 LaTeX 即可。
- 落盘后把 `![说明](../../assets/ch<NN>/...)` 写进对应存档；同一题的存档文件名中的 `ex<题号>` 与这里一致。
- `tmp/` 已被 gitignore，检视用的中间图不会进仓库。
