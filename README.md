# 组合数学练习批改与存档

上传练习题照片 → 由 AI agent 批改 → 转录为 Markdown 长期存档。

教材：[Richard A. Brualdi, _Introductory Combinatorics_, 5th Edition](https://www.pearson.com/) 及中译本《组合数学》。

## 工作方式

1. 把做题的图片发给 agent，说明题号或章节。
2. Agent 读懂题面与作答，给出结论、得分与具体错因。
3. 批改结果与正确解答写入 `exercises/<日期>-ch<章节>-<slug>.md`。

详细约定见 [AGENTS.md](./AGENTS.md)。

## 目录

- `exercises/` — Markdown 存档，按章分文件夹（`ch01/`、`ch02/` …）
- `assets/` — 图片，只保留含手绘示意图的页面（按章分文件夹）
- `textbook/` — 教材 PDF，仅本地使用，**不提交**（见 `.gitignore`）
- `.agents/skills/pdf-ocr/` — 按页提取教材 PDF 文字的小工具（文本层优先，扫描页 OCR）
- `.agents/skills/pdf-to-image/` — 把笔记 PDF 按页渲染成图片（手写作业的 PDF 输入）
- `.agents/skills/image-compress/` — 作业图片压缩与规范命名（长边 2000、质量 85，约压到原图 10%）

## 本地文件

教材 PDF 只放在本地 `textbook/` 下，不进版本库。
