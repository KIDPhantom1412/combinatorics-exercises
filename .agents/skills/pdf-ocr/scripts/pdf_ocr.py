# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.24", "rapidocr-onnxruntime>=1.3", "numpy", "pillow"]
# ///
"""OCR selected pages of a PDF (fallback when the PDF has no usable text layer).

Renders each page to an image with PyMuPDF and recognises text with RapidOCR
(ONNX runtime, CPU only, no system packages such as Tesseract needed). The
default model handles both Chinese and English.

Check `pdf_text.py --stats` first: only pages with ~0 characters need this.

Examples
--------
    uv run pdf_ocr.py book.pdf --pages 39 --out p39.txt
    uv run pdf_ocr.py book.pdf --pages 120-124 --dpi 400
    uv run pdf_ocr.py book.pdf --pages 40 --save-images tmp/pages
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore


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


def render(page, dpi: int):
    """Render a PDF page to a PIL RGB image."""
    import numpy as np
    from PIL import Image

    pix = page.get_pixmap(dpi=dpi, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.width, pix.n
    )
    if pix.n == 1:
        return Image.fromarray(arr[:, :, 0], mode="L").convert("RGB")
    return Image.fromarray(arr[:, :, :3], mode="RGB")


def make_engine():
    """Build a RapidOCR engine across package generations (v1 / v2)."""
    try:
        from rapidocr_onnxruntime import RapidOCR  # v1.x
    except ImportError:
        try:
            from rapidocr import RapidOCR  # v2+
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "RapidOCR is not available. Run this script with:\n"
                "  uv run --with rapidocr-onnxruntime pdf_ocr.py ..."
            ) from exc
    return RapidOCR()


def recognise(engine, image, min_score: float) -> list[tuple[tuple, str, float]]:
    """Return [(box, text, score)] normalised across RapidOCR versions."""
    import numpy as np

    raw = engine(np.asarray(image))

    items: list[tuple] = []
    if isinstance(raw, tuple) and len(raw) == 2:  # v1: (result, elapse)
        result = raw[0] or []
        for item in result:
            items.append((item[0], item[1], float(item[2])))
    else:  # v2: result object / dict
        txts = getattr(raw, "txts", None)
        if txts is None and isinstance(raw, dict):
            txts = raw.get("txts")
        boxes = getattr(raw, "boxes", None) or (
            raw.get("boxes") if isinstance(raw, dict) else None
        )
        scores = getattr(raw, "scores", None) or (
            raw.get("scores") if isinstance(raw, dict) else None
        )
        if txts is None:
            raise SystemExit(f"unrecognised RapidOCR output type: {type(raw)}")
        for i, txt in enumerate(txts):
            box = boxes[i] if boxes is not None else [(0, 0)] * 4
            score = float(scores[i]) if scores is not None else 1.0
            items.append((box, txt or "", score))

    return [it for it in items if it[2] >= min_score and it[1].strip()]


def to_lines(items: list[tuple]) -> str:
    """Sort recognised boxes into reading order: rows top-to-bottom, then left-to-right."""
    if not items:
        return ""

    def geom(box):
        pts = [(float(p[0]), float(p[1])) for p in box]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    # entry = (left, top, right, bottom, text), sorted by vertical centre
    entries = [
        (g[0], g[1], g[2], g[3], text)
        for g, text, _ in ((geom(b), t, s) for b, t, s in items)
    ]
    heights = [e[3] - e[1] for e in entries if e[3] > e[1]]
    tol = (sorted(heights)[len(heights) // 2] * 0.6) if heights else 10.0

    entries.sort(key=lambda e: ((e[1] + e[3]) / 2, e[0]))
    rows: list[list[tuple]] = []
    centres: list[float] = []
    for entry in entries:
        cy = (entry[1] + entry[3]) / 2
        if rows and abs(cy - centres[-1]) <= tol:
            rows[-1].append(entry)
        else:
            rows.append([entry])
            centres.append(cy)

    lines = []
    for row in rows:
        row.sort(key=lambda e: e[0])
        lines.append(" ".join(e[4] for e in row))
    return "\n".join(lines)


def cache_directory(pdf: Path, dpi: int, min_score: float) -> Path:
    digest = hashlib.sha256()
    with pdf.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return (Path("tmp/ocr-cache") / f"{pdf.stem}-{digest.hexdigest()[:16]}"
            / f"v1-dpi{dpi}-score{min_score}")


def cache_page(path: Path, text: str) -> None:
    # Only publish complete pages, even if recognition is interrupted.
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            tmp.write(text.encode("utf-8"))
            tmp.close()
            tmp_path.replace(path)
        finally:
            tmp_path.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("pdf")
    ap.add_argument(
        "--pages",
        default="all",
        help="1-based page selection: 'all', '5', '10-20', '3,7,9-'",
    )
    ap.add_argument("--out", help="write UTF-8 text here instead of stdout")
    ap.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="render resolution (default 300; use 400 for small print)",
    )
    ap.add_argument(
        "--min-score",
        type=float,
        default=0.5,
        help="drop recognised boxes below this confidence",
    )
    ap.add_argument(
        "--save-images", help="also save rendered page PNGs into this directory"
    )
    ap.add_argument(
        "--no-headers", action="store_true", help="omit '===== p<N> =====' markers"
    )
    ap.add_argument("--force", action="store_true", help="重新识别所选页并更新缓存")
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    doc = fitz.open(args.pdf)
    pages = parse_pages(args.pages, doc.page_count)
    cache = cache_directory(Path(args.pdf), args.dpi, args.min_score)
    engine = None

    if args.save_images:
        os.makedirs(args.save_images, exist_ok=True)

    blocks: list[str] = []
    for i in pages:
        path = cache / f"p{i + 1:03d}.txt"
        hit = not args.force and path.is_file()
        if not hit or args.save_images:
            image = render(doc[i], args.dpi)
            if args.save_images:
                image.save(f"{args.save_images}/p{i + 1}.png")
        if hit:
            text = path.read_text(encoding="utf-8")
        else:
            if engine is None:
                engine = make_engine()
            text = to_lines(recognise(engine, image, args.min_score))
            cache_page(path, text)
        if not args.no_headers:
            blocks.append(f"===== p{i + 1} =====")
        blocks.append(text)
        source = "cache" if hit else "ocr"
        print(f"[{source}] p{i + 1}: {len(text)} chars", file=sys.stderr)

    payload = "\n".join(blocks)
    if args.out:
        parent = os.path.dirname(os.path.abspath(args.out))
        os.makedirs(parent, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload + "\n")
        print(f"[ok] wrote {len(payload)} chars to {args.out}", file=sys.stderr)
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
