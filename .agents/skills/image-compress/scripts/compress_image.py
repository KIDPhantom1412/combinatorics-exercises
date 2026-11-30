# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Compress homework photos and store them under assets/ with canonical names.

Naming (see AGENTS.md §4):

    assets/ch<NN>/<YYYY-MM-DD>-ex<题号>-p<页码>.<ext>

The script also prints ready-to-paste Markdown image links that are relative to
the archive file in `exercises/ch<NN>/`.

Examples
--------
    # 4(a) 的两页照片 -> assets/ch01/2026-11-30-ex4a-p1.jpg, -p2.jpg
    uv run compress_image.py a.jpg b.jpg --chapter 1 --date 2026-11-30 --ex 4a

    # 预览压缩效果，不写文件
    uv run compress_image.py *.jpg --chapter 1 --date 2026-11-30 --ex 4b --dry-run

    # 手机原图很长，限制长边 1600 并降低质量
    uv run compress_image.py p.jpg --chapter 2 --date 2026-12-01 --ex 3 --max-edge 1600 --quality 80
"""

from __future__ import annotations

import argparse
import os
import sys

from PIL import Image, ImageOps


def build_outputs(args) -> list[tuple[str, str]]:
    """Return [(input_path, output_path)] in the order given on the command line."""
    chapter = args.chapter.strip()
    if chapter.lower().startswith("ch"):
        chapter = chapter[2:]
    if not chapter.isdigit():
        raise SystemExit(f"--chapter 需要是数字或 chNN，收到 {args.chapter!r}")
    chapter_tag = f"ch{int(chapter):02d}"

    out_dir = os.path.join(args.out_dir, chapter_tag)
    ext = "jpg" if args.format == "jpeg" else args.format

    pages = [p.strip() for p in args.pages.split(",")] if args.pages else []
    if pages and len(pages) != len(args.inputs):
        raise SystemExit(
            f"--pages 给了 {len(pages)} 个，但有 {len(args.inputs)} 张输入"
        )
    pairs = []
    for i, src in enumerate(args.inputs):
        page = pages[i] if pages else str(i + 1)
        name = f"{args.date}-ex{args.ex}-p{page}.{ext}"
        pairs.append((src, os.path.join(out_dir, name)))
    return pairs


def compress(
    src: str,
    dst: str,
    max_edge: int,
    quality: int,
    fmt: str,
) -> tuple[int, int, tuple[int, int]]:
    with Image.open(src) as raw:
        before = os.path.getsize(src)
        im = ImageOps.exif_transpose(raw)  # 按 EXIF 方向摆正，否则手机照片会躺倒
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            canvas = Image.new("RGB", im.size, (255, 255, 255))
            canvas.paste(im, mask=im.split()[-1])
            im = canvas
        elif im.mode != "RGB":
            im = im.convert("RGB")

        if max_edge and max(im.size) > max_edge:
            scale = max_edge / max(im.size)
            new_size = (
                max(1, round(im.width * scale)),
                max(1, round(im.height * scale)),
            )
            im = im.resize(new_size, Image.LANCZOS)

        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        # 不复制 EXIF：手机原图常带 40KB+ 的元数据，存档里也没用
        if fmt == "png":
            im.save(dst, format="PNG", optimize=True)
        elif fmt == "webp":
            im.save(dst, format="WEBP", quality=quality, method=6)
        else:
            im.save(
                dst, format="JPEG", quality=quality, optimize=True, progressive=True
            )

        after = os.path.getsize(dst)
        size = im.size
    return before, after, size


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("inputs", nargs="+", help="输入图片路径（按页码顺序给出）")
    ap.add_argument("--chapter", required=True, help="章节号，1 或 ch01")
    ap.add_argument("--date", required=True, help="日期 YYYY-MM-DD")
    ap.add_argument(
        "--ex",
        required=True,
        help="题号，如 4a、25、3+5+8（与存档文件名的 ex 部分一致）",
    )
    ap.add_argument("--pages", help="页码列表，如 1,2；默认按输入顺序 1,2,3…")
    ap.add_argument("--out-dir", default="assets", help="assets 根目录（默认 assets）")
    ap.add_argument("--max-edge", type=int, default=2000, help="长边上限，默认 2000")
    ap.add_argument("--quality", type=int, default=85, help="JPEG/WebP 质量，默认 85")
    ap.add_argument("--format", choices=["jpeg", "png", "webp"], default="jpeg")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不写文件")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    pairs = build_outputs(args)
    total_before = total_after = 0
    rows = []

    for src, dst in pairs:
        if not os.path.isfile(src):
            print(f"[skip] 找不到输入文件：{src}", file=sys.stderr)
            continue
        if args.dry_run:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im)
                size = im.size
            before = os.path.getsize(src)
            after, final_size = None, size
        else:
            before, after, final_size = compress(
                src, dst, args.max_edge, args.quality, args.format
            )
            total_before += before
            total_after += after
        rows.append(
            (os.path.basename(src), os.path.basename(dst), before, after, final_size)
        )

    print(f"{'输入':<28}{'输出':<36}{'原始':>9}{'压缩后':>10}{'尺寸':>14}")
    for src, dst, before, after, size in rows:
        a = f"{after / 1024:.0f} KB" if after is not None else "—"
        print(
            f"{src:<28}{dst:<36}{before / 1024:>7.0f} KB{a:>10}{f'{size[0]}×{size[1]}':>14}"
        )

    if not args.dry_run and total_before:
        saved = 100 * (1 - total_after / total_before)
        print(
            f"\n合计：{total_before / 1024:.0f} KB → {total_after / 1024:.0f} KB（减少 {saved:.0f}%）"
        )

    # 打印可直接粘进存档的 Markdown 引用（相对 exercises/ch<NN>/）
    chapter_dir = os.path.dirname(pairs[0][1]) if pairs else ""
    rel_dir = "../../" + chapter_dir.replace("\\", "/")
    print("\nMarkdown 引用：")
    for _, dst in pairs:
        print(
            f"![{os.path.splitext(os.path.basename(dst))[0]}]({rel_dir}/{os.path.basename(dst)})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
