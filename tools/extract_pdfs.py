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
writes nothing for it and tells you to restore it. "web" means text copied from
a web page, and the second column then holds its URLs, with a space between them.
This tool does not open web pages, so it also reports a missing "web" capture.

captures.tsv holds the number of pages and words in each capture. The tool adds a
line for a capture that has none, and never changes a line. So a capture that was
emptied, cut off, or edited no longer matches its line. To accept a new version
of a capture, delete its line first.

Exit 1 if a PDF is not in sources.tsv, a listed PDF is missing, an extraction
fails, any capture is still missing at the end, or a capture does not match its
line in captures.tsv.
"""
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from check_citations import pages_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
COUNTS = ROOT / "captures.tsv"


def manifest():
    rows = []
    text = (ROOT / "sources.tsv").read_text(encoding="utf-8")
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 4 or cells[3] not in ("script", "hand", "web"):
            raise SystemExit(f"error: sources.tsv:{number}: expected slug, PDF or URLs, title, "
                             f"and 'script', 'hand', or 'web', separated by tabs")
        rows.append(cells)
    return rows


def count(slug):
    """The pages and words of a capture, as captures.tsv writes them."""
    pages = pages_of((RAW / f"{slug}.txt").read_text(encoding="utf-8"))
    return f"{len(pages)}\t{sum(len(t.split()) for t in pages.values())}"


def check_counts(rows, record):
    """Compare each capture with captures.tsv. Return the problems."""
    known, bad = {}, []
    if COUNTS.is_file():
        for line in COUNTS.read_text(encoding="utf-8").split("\n"):
            if line.strip() and not line.startswith("#"):
                slug, _, numbers = line.partition("\t")
                known[slug] = numbers
    for slug in [r[0] for r in rows if (RAW / f"{r[0]}.txt").is_file()]:
        now = count(slug)
        if now.startswith("0\t") or now.endswith("\t0"):
            bad.append(f"empty capture: raw/{slug}.txt")
        elif slug in known and known[slug] != now:
            bad.append("changed capture: raw/{}.txt has {} pages and {} words, but captures.tsv "
                       "says {} and {}".format(slug, *now.split("\t"), *known[slug].split("\t")))
        elif slug not in known and record:
            head = "" if COUNTS.is_file() else "# slug<TAB>pages<TAB>words (written by tools/extract_pdfs.py)\n"
            with COUNTS.open("a", encoding="utf-8") as f:
                f.write(f"{head}{slug}\t{now}\n")
        elif slug not in known:
            bad.append(f"no line in captures.tsv: {slug}")
    return bad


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
    pdfs = [r[1] for r in rows if r[3] != "web"]
    bad += [f"not in sources.tsv: {p.name}" for p in sorted(ROOT.iterdir())
            if p.suffix.lower() == ".pdf" and p.name not in pdfs]
    bad += [f"listed PDF is missing: {pdf}" for pdf in pdfs if not (ROOT / pdf).is_file()]
    bad += [f"not a web address: {url}" for r in rows if r[3] == "web"
            for url in r[1].split(" ") if not url.startswith("https://")]

    def missing(how):
        return [r for r in rows if r[3] == how and not (RAW / f"{r[0]}.txt").is_file()]

    todo = [r for r in missing("script") if (ROOT / r[1]).is_file()]
    if todo and "--check" not in sys.argv[1:]:
        bad += extract(todo)
    bad += [f"no capture: raw/{r[0]}.txt" for r in missing("script")]
    bad += [f"no transcription: raw/{r[0]}.txt. Restore it from a backup, or transcribe "
            f"{r[1]} from page images" for r in missing("hand")]
    bad += [f"no web capture: raw/{r[0]}.txt. Restore it from a backup, or copy the text "
            f"again from {r[1]}" for r in missing("web")]
    bad += check_counts(rows, record="--check" not in sys.argv[1:])
    for line in bad:
        print(line)
    print(f"{len(rows)} listed, {sum(len(missing(k)) for k in ('script', 'hand', 'web'))} without a capture, "
          f"{len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
