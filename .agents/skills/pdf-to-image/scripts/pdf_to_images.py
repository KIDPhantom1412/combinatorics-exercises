# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.24", "pillow>=10"]
# ///
"""Render PDF pages to JPEG images (for handwritten-note PDFs).

Two modes:

1. Inspection (default)  -> writes p<N>.jpg into --out-dir, for you to look at
                              before deciding what to archive.
2. Direct archiving      -> pass --chapter/--date/--ex to write straight into
                              assets/ch<NN>/<YYYY-MM-DD>-ex<题号>-p<N>.jpg

Examples
--------
    # 看看 PDF 有多少页
    uv run pdf_to_images.py note.pdf --list

    # 短笔记直接预览，长笔记指定页码
    uv run pdf_to_images.py note.pdf --preview
    uv run pdf_to_images.py note.pdf --pages 6-9

    # 直接按 assets 命名规范落盘
    uv run pdf_to_images.py note.pdf --pages 6-9 --chapter 1 --date 2026-11-30 --ex 1
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore

from PIL import Image

PREVIEW_LIMIT = 10


def parse_pages(spec: str, total: int) -> list[int]:
    if not spec or spec.strip().lower() == "all":
        return list(range(total))
    out: set[int] = set()
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            lo_s, hi_s = chunk.split("-", 1)
            lo = int(lo_s) if lo_s.strip() else 1
            hi = int(hi_s) if hi_s.strip() else total
            out.update(range(lo, hi + 1))
        else:
            out.add(int(chunk))
    pages = sorted(p for p in out if 1 <= p <= total)
    bad = sorted(p for p in out if not (1 <= p <= total))
    if bad:
        print(f"[warn] pages out of range 1..{total}: {bad}", file=sys.stderr)
    return [p - 1 for p in pages]


def render(page, dpi: int) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("pdf", help="PDF 路径")
    ap.add_argument(
        "--pages", help="1 起的页码选择：'6-9'、'3,7,9-'、all"
    )
    ap.add_argument(
        "--out-dir",
        help="检视输出目录（默认 tmp/pdf-pages/<文件名>-<路径摘要>）",
    )
    ap.add_argument(
        "--dpi", type=int, help="渲染分辨率，默认 300，预览 200"
    )
    ap.add_argument(
        "--max-edge", type=int, help="长边上限，默认 2000，预览 1400，0 表示不缩放"
    )
    ap.add_argument("--quality", type=int, default=88, help="JPEG 质量，默认 88")
    ap.add_argument("--format", choices=["jpeg", "png"], default="jpeg")
    ap.add_argument("--chapter", help="归档模式：章节号，如 1 或 ch01")
    ap.add_argument("--date", help="归档模式：日期 YYYY-MM-DD")
    ap.add_argument("--ex", help="归档模式：题号，与存档文件名的 ex 部分一致")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="只打印页数与页面尺寸，不渲染")
    mode.add_argument("--preview", action="store_true",
                      help=f"报告页数并预览，超过 {PREVIEW_LIMIT} 页需指定 --pages")
    args = ap.parse_args()

    doc = fitz.open(args.pdf)
    total = doc.page_count

    if args.list:
        print(f"{args.pdf}: {total} 页")
        for i in range(total):
            r = doc[i].rect
            print(f"  p{i + 1}: {r.width:.0f} × {r.height:.0f} pt")
        return 0

    archiving = bool(args.chapter or args.date or args.ex)
    if args.preview:
        if archiving:
            ap.error("--preview 不能与归档参数一起使用")
        print(f"{args.pdf}: {total} 页", flush=True)
        if total > PREVIEW_LIMIT and not args.pages:
            ap.error("请用 --pages 指定预览范围，例如 --pages 1-3")
    if args.dpi is None:
        args.dpi = 200 if args.preview else 300
    if args.max_edge is None:
        args.max_edge = 1400 if args.preview else 2000
    pages = parse_pages(args.pages or "all", total)

    if archiving and not (args.chapter and args.date and args.ex):
        raise SystemExit("归档模式需要同时给出 --chapter、--date、--ex")

    if archiving:
        chapter = args.chapter.strip()
        if chapter.lower().startswith("ch"):
            chapter = chapter[2:]
        if not chapter.isdigit():
            raise SystemExit(f"--chapter 需要是数字或 chNN，收到 {args.chapter!r}")
        out_dir = os.path.join("assets", f"ch{int(chapter):02d}")
    elif args.out_dir:
        out_dir = args.out_dir
    else:
        pdf = Path(args.pdf).resolve()
        key = hashlib.sha256(os.fsencode(os.path.normcase(pdf))).hexdigest()[:10]
        out_dir = Path("tmp/pdf-pages") / f"{pdf.stem}-{key}"

    os.makedirs(out_dir, exist_ok=True)
    ext = "jpg" if args.format == "jpeg" else "png"

    for idx in pages:
        im = render(doc[idx], args.dpi)
        if args.max_edge and max(im.size) > args.max_edge:
            scale = args.max_edge / max(im.size)
            im = im.resize(
                (max(1, round(im.width * scale)), max(1, round(im.height * scale))),
                Image.LANCZOS,
            )
        if archiving:
            name = f"{args.date}-ex{args.ex}-p{idx + 1}.{ext}"
        else:
            name = f"p{idx + 1}.{ext}"
        path = os.path.join(out_dir, name)
        if ext == "png":
            im.save(path, format="PNG", optimize=True)
        else:
            im.save(
                path,
                format="JPEG",
                quality=args.quality,
                optimize=True,
                progressive=True,
            )
        kb = os.path.getsize(path) / 1024
        print(f"[ok] p{idx + 1} -> {path}  ({im.width}×{im.height}, {kb:.0f} KB)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
