#!/usr/bin/env python3
"""Make the text captures in raw/ from the PDFs listed in sources.tsv.

    python3 tools/extract_pdfs.py          # extract PDFs that have no capture
    python3 tools/extract_pdfs.py --check  # report only; write nothing

Needs macOS: tools/pdf2txt.swift uses PDFKit for the text layer, and Vision
OCR for a page whose text layer has fewer than 15 words. Comments in the PDF
become [comment: ...] lines at the end of their page. An existing capture is
never overwritten, because raw/ is immutable.

The last column of sources.tsv says how a capture is made. "script" means this
tool. "hand" means a transcription of handwriting, which this tool cannot make:
its OCR of handwriting is wrong. If a "hand" capture is missing, the tool
writes nothing for it and tells you to restore it.

Exit 1 if a PDF is not in sources.tsv, a listed PDF is missing, an extraction
fails, or any capture is still missing at the end.
"""
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"


def manifest():
    rows = []
    text = (ROOT / "sources.tsv").read_text(encoding="utf-8")
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 4 or cells[3] not in ("script", "hand"):
            raise SystemExit(f"error: sources.tsv:{number}: expected slug, PDF, title, "
                             f"and 'script' or 'hand', separated by tabs")
        rows.append(cells)
    return rows


def extract(rows):
    """Extract each row's PDF, four at a time. Return the failure messages."""
    RAW.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "pdf2txt"
        subprocess.run(["swiftc", "-O", str(ROOT / "tools/pdf2txt.swift"), "-o", str(exe)],
                       check=True)

        def one(row):
            slug, pdf, title, _ = row
            out = Path(tmp) / f"{slug}.txt"
            r = subprocess.run([str(exe), str(ROOT / pdf), str(out)],
                               capture_output=True, text=True)
            if r.returncode or not out.exists():
                return f"extraction failed: {pdf}: {r.stdout}{r.stderr}"
            head = f"Title: {title}\nPDF: {pdf}\nCapture: tools/extract_pdfs.py\n"
            (RAW / f"{slug}.txt").write_text(head + out.read_text(encoding="utf-8"),
                                             encoding="utf-8")
            print(r.stdout.strip())
            return None

        with ThreadPoolExecutor(4) as pool:
            return [m for m in pool.map(one, rows) if m]


def main() -> int:
    rows, bad = manifest(), []
    listed = {pdf for _, pdf, _, _ in rows}
    bad += [f"not in sources.tsv: {p.name}" for p in sorted(ROOT.iterdir())
            if p.suffix.lower() == ".pdf" and p.name not in listed]
    bad += [f"listed PDF is missing: {pdf}" for _, pdf, _, _ in rows
            if not (ROOT / pdf).is_file()]

    def missing(how):
        return [r for r in rows if r[3] == how and not (RAW / f"{r[0]}.txt").is_file()]

    todo = [r for r in missing("script") if (ROOT / r[1]).is_file()]
    if todo and "--check" not in sys.argv[1:]:
        bad += extract(todo)
    bad += [f"no capture: raw/{r[0]}.txt" for r in missing("script")]
    bad += [f"no transcription: raw/{r[0]}.txt. Restore it from a backup, or transcribe "
            f"{r[1]} from page images" for r in missing("hand")]
    for line in bad:
        print(line)
    print(f"{len(rows)} listed, {len(missing('script')) + len(missing('hand'))} without a capture, "
          f"{len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
