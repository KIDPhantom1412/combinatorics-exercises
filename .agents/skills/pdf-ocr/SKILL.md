---
name: pdf-ocr
description: 从本地 textbook/ 下的教材 PDF（英文原版或中译本）按页提取文字：优先读取 PDF 自带文本层，无文本层时用 RapidOCR 识别。用于查证题面、定位章节与习题页码范围、核对术语与定理编号。所有脚本通过 uv 运行，无需预先安装 Python 包。
---

# 教材 PDF 文字提取（文本层优先，OCR 兜底）

本 skill 只解决一件事：**不要凭记忆或联网搜索猜教材内容，直接读 `textbook/` 里的 PDF**。

- 教材位于 `textbook/`（被 `.gitignore` 排除，永不提交）：
  - `textbook/Introductory Combinatorics (5th Edition) (Richard A. Brualdi) (Z-Library).pdf`
  - `textbook/组合数学 (Richard A. Brualdi) (Z-Library).pdf`（中译本）
- 脚本在本 skill 目录的 `scripts/` 下，依赖写在 PEP 723 内联头里，`uv run` 会自动建环境并缓存。

| 脚本                  | 作用                                                   | 依赖                           | 何时用             |
| --------------------- | ------------------------------------------------------ | ------------------------------ | ------------------ |
| `scripts/pdf_text.py` | 读 PDF 自带文本层；附带 `--toc` / `--stats` / `--grep` | 仅 PyMuPDF                     | 默认先试，最快     |
| `scripts/pdf_ocr.py`  | 渲染页面为图像后 OCR                                   | PyMuPDF + RapidOCR(onnx) + PIL | 文本层为空或乱码时 |

## 已知事实（实测，勿再猜）

- **英文版**：有完整文本层与书签目录，正文提取质量好。个别字符会被误识（如题号 `1.` 变 `l.`，`n³` 变 `n 3`），数学式子仍需自己核对。
- **中译本**：只有封面/目录页有文本层，**正文几乎全是扫描图（`--stats` 显示 0 字符），必须用 `pdf_ocr.py`**。中文 OCR 可用但有错字：`I`↔`工`、`+`↔`十`、`1`↔`l`、`α`↔`a`。
- **第 1 章练习题**：英文 p33–p38（第 1–44 题）；中文 p22–p25（同为第 1–44 题，编号一致，可用于互相校对）。
- **页码偏移**：`--pages`/`--toc` 用的是 PDF 物理页序号，不是书中印刷页。英文 p33 印的是第 20 页，中文 p22 印的是第 13 页。存档里引用教材只用 `(Brualdi, §1.8, Ex. 7)` 这种形式，不要写 PDF 页码。
- **速度**：文本层整章 < 1s；OCR 300 dpi 约 6–8 s/页（首次另需下载约 30 MB 模型，需联网）。

## 命令（在仓库根目录执行）

```sh
# 1. 看目录，定位章节 / 练习题起止页
uv run .agents/skills/pdf-ocr/scripts/pdf_text.py "textbook/组合数学 (Richard A. Brualdi) (Z-Library).pdf" --toc

# 2. 判断哪些页没有文本层（0 字符 => 扫描页）
uv run .agents/skills/pdf-ocr/scripts/pdf_text.py "textbook/组合数学 (Richard A. Brualdi) (Z-Library).pdf" --stats --pages 22-25

# 3. 提取正文到临时文件（别把整章刷进对话）
uv run .agents/skills/pdf-ocr/scripts/pdf_text.py "textbook/Introductory Combinatorics (5th Edition) (Richard A. Brualdi) (Z-Library).pdf" --pages 33-38 --out tmp/ch1-ex-en.txt

# 4. 扫描页改用 OCR（中译本正文一律走这条）
uv run .agents/skills/pdf-ocr/scripts/pdf_ocr.py "textbook/组合数学 (Richard A. Brualdi) (Z-Library).pdf" --pages 22-25 --out tmp/ch1-ex-zh.txt

# 5. 关键词检索，直接定位「练习题」「定理 x.y.z」出现在哪页
uv run .agents/skills/pdf-ocr/scripts/pdf_text.py "textbook/Introductory Combinatorics (5th Edition) (Richard A. Brualdi) (Z-Library).pdf" --grep "Exercises" --pages 1-40 --context 2
```

路径含空格和中文，**必须用引号**；`--out` 会自动创建父目录。

## 扫描页缓存

`pdf_ocr.py` 自动按物理页保存 UTF-8 正文到 `tmp/ocr-cache/<文件名>-<内容摘要>/v1-dpi<分辨率>-score<阈值>/p022.txt` 等文件。PDF 内容、`--dpi` 或 `--min-score` 改变时会重新识别。文本层脚本不使用此缓存。

- 日志中 `[cache]` 表示复用，`[ocr]` 表示新识别。全部命中时不加载 OCR 引擎。指定 `--save-images` 时仍会导出 PNG。
- 加 `--force` 重新识别所选页面并更新缓存，例如更换 OCR 模型后。可与 `--out`、`--no-headers` 一起使用。

## 工作流

1. `--toc` 找到目标章节 / 习题区间的物理页。
2. `--stats` 扫一遍这些页，判断是文本层还是扫描页。
3. 文本层页用 `pdf_text.py --out`；扫描页用 `pdf_ocr.py --out`。两者输出格式一致（每页前有 `===== p<N> =====`），可拼接到同一文件。
4. 读临时文件，核对题号与题面；图、表、矩阵形式的题目（数独、地图、棋盘图）OCR 必然残缺，需从图像还原或直接向用户确认。
5. 需要交叉验证时，对照英文本与中译本同一题号，两者编号一致。

## 转写规范

- 临时文件一律放 `tmp/`（已 gitignore），用完可删。
- 文本层按行断开，公式会碎掉（`2^n` → `2n`）。**写进 `exercises/` 的题面必须由你重排成 LaTeX 并核对语义**，不可直接粘贴 OCR 结果。
- OCR 只适合印刷体。用户手写作业照片**不要**跑 OCR，应由 agent 直接看图判读（手写公式、上下标、分数、涂改极易识别错）。

## 排错

| 现象                            | 处理                                                                                             |
| ------------------------------- | ------------------------------------------------------------------------------------------------ |
| `ImportError: pymupdf` / `fitz` | 脚本已兼容两种导入名；确认是用 `uv run` 而不是系统 python                                        |
| `--stats` 全页 0 字符           | 该 PDF 是扫描版，改用 `pdf_ocr.py`                                                               |
| OCR 输出为空或极少              | 提高 `--dpi 400`；或降低 `--min-score 0.3`；先确认不是空白页                                     |
| 中文在终端乱码                  | 一律加 `--out` 写文件后再读文件                                                                  |
| 页码对不上                      | 先 `--toc` 定位，再用 `--grep` 印证，不要凭猜                                                    |
| `uv run` 报缺包                 | 内联依赖头可能被改坏，可用 `uv run --with pymupdf --with rapidocr-onnxruntime <script> ...` 覆盖 |
