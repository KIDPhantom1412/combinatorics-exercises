# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.24"]
# ///
"""Extract the embedded text layer of a PDF (no OCR).

Fast path: use this first. If `--stats` shows pages with ~0 characters, those
pages are scans and need `pdf_ocr.py` instead.

Examples
--------
    uv run pdf_text.py book.pdf --toc
    uv run pdf_text.py book.pdf --stats
    uv run pdf_text.py book.pdf --pages 20-34 --out ch1.txt
    uv run pdf_text.py book.pdf --grep "Exercises" --pages 1-40
"""

from __future__ import annotations

import argparse
import os
import re
import sys

try:  # PyMuPDF >= 1.24.4
    import pymupdf as fitz
except ImportError:  # older wheels
    import fitz  # type: ignore


def parse_pages(spec: str, total: int) -> list[int]:
    """Parse '1-5,8,12-' into a sorted list of 0-based page indices."""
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


def page_text(page) -> str:
    text = page.get_text("text") or ""
    # PDF text layers often use U+00A0 / soft hyphens; normalise lightly.
    text = text.replace("\u00a0", " ").replace("\u00ad", "")
    return text


def emit(lines: list[str], out_path: str | None) -> None:
    payload = "\n".join(lines)
    if out_path:
        parent = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload + "\n")
        print(f"[ok] wrote {len(payload)} chars to {out_path}", file=sys.stderr)
    else:
        print(payload)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("pdf", help="path to the PDF")
    ap.add_argument(
        "--pages",
        default="all",
        help="1-based page selection: 'all', '5', '10-20', '3,7,9-'",
    )
    ap.add_argument("--out", help="write result to this file (UTF-8) instead of stdout")
    ap.add_argument(
        "--toc", action="store_true", help="print the PDF outline (bookmarks) and exit"
    )
    ap.add_argument(
        "--stats",
        action="store_true",
        help="per-page character counts; low counts => scanned page",
    )
    ap.add_argument(
        "--grep", help="case-insensitive regex; print matching lines with page numbers"
    )
    ap.add_argument(
        "--context", type=int, default=2, help="lines of context for --grep (default 2)"
    )
    ap.add_argument(
        "--no-headers", action="store_true", help="omit '===== p<N> =====' markers"
    )
    args = ap.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    doc = fitz.open(args.pdf)
    total = doc.page_count

    if args.toc:
        toc = doc.get_toc(simple=True)
        if not toc:
            print("[info] this PDF has no outline/bookmarks", file=sys.stderr)
        for level, title, page in toc:
            print(f"{'  ' * (level - 1)}{title}  ->  p{page}")
        return 0

    pages = parse_pages(args.pages, total)

    if args.stats:
        empty: list[int] = []
        for i in pages:
            n = len(page_text(doc[i]).strip())
            flag = ""
            if n < 40:
                flag = "  <-- likely scan (use pdf_ocr.py)"
                empty.append(i + 1)
            print(f"p{i + 1:>4}  {n:>6} chars{flag}")
        if empty:
            print(f"\n[info] {len(empty)} page(s) need OCR: {empty}", file=sys.stderr)
        return 0

    if args.grep:
        rx = re.compile(args.grep, re.IGNORECASE)
        lines_out: list[str] = []
        hits = 0
        for i in pages:
            lines = page_text(doc[i]).splitlines()
            idx = [k for k, ln in enumerate(lines) if rx.search(ln)]
            if not idx:
                continue
            hits += 1
            lines_out.append(f"===== p{i + 1} =====")
            shown: set[int] = set()
            for k in idx:
                lo, hi = max(0, k - args.context), min(len(lines), k + args.context + 1)
                for j in range(lo, hi):
                    if j in shown:
                        continue
                    shown.add(j)
                    mark = ":" if j == k else "|"
                    lines_out.append(f"{mark} {lines[j]}")
            lines_out.append("")
        if not hits:
            print(
                f"[info] no match for {args.grep!r} in selected pages", file=sys.stderr
            )
        emit(lines_out, args.out)
        return 0

    lines_out = []
    for i in pages:
        if not args.no_headers:
            lines_out.append(f"===== p{i + 1} =====")
        lines_out.append(page_text(doc[i]).rstrip("\n"))
    emit(lines_out, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
