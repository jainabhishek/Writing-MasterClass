#!/usr/bin/env python3
"""Make the text captures in raw/ from the PDFs listed in sources.tsv.

    python3 tools/extract_pdfs.py          # extract PDFs that have no capture
    python3 tools/extract_pdfs.py --check  # report only; write nothing

Needs macOS: tools/pdf2txt.swift uses PDFKit for the text layer, and Vision
OCR for a page whose text layer has fewer than 15 words. Comments in the PDF
become [comment: ...] lines at the end of their page. An existing capture
is never overwritten, because raw/ is immutable. Exit 1 if a PDF is not in
sources.tsv, a listed PDF is missing, or an extraction fails.
"""
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def manifest():
    rows = []
    for line in (ROOT / "sources.tsv").read_text(encoding="utf-8").split("\n"):
        if line.strip() and not line.startswith("#"):
            slug, pdf, title = line.split("\t")
            rows.append((slug, pdf, title))
    return rows


def main() -> int:
    rows, bad = manifest(), 0
    listed = {pdf for _, pdf, _ in rows}
    for p in sorted(ROOT.iterdir()):
        if p.suffix.lower() == ".pdf" and p.name not in listed:
            print(f"not in sources.tsv: {p.name}")
            bad += 1
    todo = []
    for slug, pdf, title in rows:
        if not (ROOT / pdf).is_file():
            print(f"listed PDF is missing: {pdf}")
            bad += 1
        elif not (ROOT / "raw" / f"{slug}.txt").exists():
            todo.append((slug, pdf, title))
    print(f"{len(rows)} listed, {len(todo)} without a capture")
    if todo and "--check" not in sys.argv[1:]:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "pdf2txt"
            subprocess.run(["swiftc", "-O", str(ROOT / "tools/pdf2txt.swift"),
                            "-o", str(exe)], check=True)

            def one(row):
                slug, pdf, title = row
                out = Path(tmp) / f"{slug}.txt"
                r = subprocess.run([str(exe), str(ROOT / pdf), str(out)],
                                   capture_output=True, text=True)
                if r.returncode or not out.exists():
                    return f"FAILED {pdf}: {r.stdout}{r.stderr}"
                head = f"Title: {title}\nPDF: {pdf}\nCapture: tools/extract_pdfs.py\n"
                (ROOT / "raw" / f"{slug}.txt").write_text(
                    head + out.read_text(encoding="utf-8"), encoding="utf-8")
                return r.stdout.strip()

            with ThreadPoolExecutor(4) as pool:
                for msg in pool.map(one, todo):
                    print(msg)
                    bad += msg.startswith("FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
