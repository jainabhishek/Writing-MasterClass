#!/usr/bin/env python3
"""Make the text captures in raw/ from the PDFs in sources.tsv, and check all captures.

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

The mark of each page must fit the last column: [text] or [ocr] for "script",
[transcribed] for "hand", and [web] for "web". A "web" capture has one page for
each URL, in the same order. Each page starts with a "URL:" line that holds this
URL, and then a "Date:" line. The tool cannot see whether the words are complete.

captures.tsv holds a fingerprint of the words on each page of each capture. The
tool adds the lines for a capture that has none, and never changes a line. If the
words on a page differ from its fingerprint, that is a problem. A page that OCR
reads is the exception: OCR can give other words on each run. The tool prints a
note for such a page, and you compare it with the PDF. The lines above page 1 are
not checked. To accept a new version of a capture, delete its lines first.

Exit 1 if a PDF is not in sources.tsv, a listed PDF is missing, an extraction
fails, any capture is still missing at the end, a capture does not match its
lines in captures.tsv, a page has the wrong mark, the second column of a "web" line
holds something that is not a web address, or a "web" capture does not match its URLs.
"""
import hashlib
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from check_citations import PAGE_RE
from wikilib import options

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
CAPTURES = ROOT / "captures.tsv"
MARKS = {"script": ("text", "ocr"), "hand": ("transcribed",), "web": ("web",)}


def manifest():
    rows = []
    text = (ROOT / "sources.tsv").read_text(encoding="utf-8")
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 4 or cells[3] not in MARKS:
            raise SystemExit(f"error: sources.tsv:{number}: expected slug, PDF or URLs, title, "
                             f"and 'script', 'hand', or 'web', separated by tabs")
        rows.append(cells)
    return rows


def fingerprints(slug):
    """{page: (kind, fingerprint)}. Spaces and control characters do not count."""
    text = (RAW / f"{slug}.txt").read_text(encoding="utf-8")
    parts = PAGE_RE.split(text)
    kinds = re.findall(r"^=== PAGE \d+ \[(\w+)\] ===$", text, re.M)
    out = {}
    for page, kind, body in zip(parts[1::2], kinds, parts[2::2]):
        words = re.sub(r"[\x00-\x1f\x7f]", " ", body).split()
        if page in out:
            raise SystemExit(f"error: raw/{slug}.txt has page {page} twice")
        out[page] = (kind, hashlib.sha256(" ".join(words).encode()).hexdigest()[:16])
    return out


def check_captures(rows, record):
    """Compare each capture with captures.tsv. Return the problems and the notes."""
    known, bad, notes = {}, [], []
    if CAPTURES.is_file():
        for line in CAPTURES.read_text(encoding="utf-8").split("\n"):
            if line.strip() and not line.startswith("#"):
                slug, page, kind, mark = line.split("\t")
                known.setdefault(slug, {})[page] = (kind, mark)
    for slug in [r[0] for r in rows if (RAW / f"{r[0]}.txt").is_file()]:
        now = fingerprints(slug)
        if not now:
            bad.append(f"empty capture: raw/{slug}.txt")
        elif slug not in known and record:
            head = "" if CAPTURES.is_file() else ("# slug<TAB>page<TAB>kind<TAB>fingerprint of the "
                                                "words (written by tools/extract_pdfs.py)\n")
            with CAPTURES.open("a", encoding="utf-8") as f:
                f.write(head + "".join(f"{slug}\t{p}\t{k}\t{m}\n" for p, (k, m) in now.items()))
        elif slug not in known:
            bad.append(f"no lines in captures.tsv: {slug}")
        else:
            old = known[slug]
            differ = [p for p in sorted(old.keys() | now.keys(), key=int) if old.get(p) != now.get(p)]
            ocr = [p for p in differ if old.get(p, "?")[0] == now.get(p, "!")[0] == "ocr"]
            other = [p for p in differ if p not in ocr]
            if other:
                bad.append(f"raw/{slug}.txt differs from captures.tsv on p. {', '.join(other)}")
            if ocr:
                notes.append(f"note: raw/{slug}.txt has other OCR words than captures.tsv on p. "
                             f"{', '.join(ocr)}. Compare these pages with the PDF")
    return bad, notes


def is_web_address(url):
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and "." in (parts.hostname or "").strip(".")
    except ValueError:
        return False


def check_form(rows):
    """Check the page marks of each capture, and the URLs and dates of web captures."""
    bad = []
    for slug, where, _, how in rows:
        path = RAW / f"{slug}.txt"
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        wrong = [n for n, (kind, _) in fingerprints(slug).items() if kind not in MARKS[how]]
        if wrong:
            bad.append(f"raw/{slug}.txt: the mark on p. {', '.join(wrong)} does not fit '{how}' in sources.tsv")
        if how != "web":
            continue
        urls, pages = where.split(" "), PAGE_RE.split(text)[2::2]
        if len(urls) != len(pages):
            bad.append(f"raw/{slug}.txt has {len(pages)} page(s) for {len(urls)} URL(s) in sources.tsv")
        for n, (url, page) in enumerate(zip(urls, pages), 1):
            if not re.match(rf"\s*URL: {re.escape(url)}\nDate: \S", page):
                bad.append(f"raw/{slug}.txt: p. {n} does not start with 'URL: {url}' and a 'Date:' line")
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
    check = "--check" in options(__doc__, "--check")
    rows, bad = manifest(), []
    pdfs = [r[1] for r in rows if r[3] != "web"]
    bad += [f"not in sources.tsv: {p.name}" for p in sorted(ROOT.iterdir())
            if p.suffix.lower() == ".pdf" and p.name not in pdfs]
    bad += [f"listed PDF is missing: {pdf}" for pdf in pdfs if not (ROOT / pdf).is_file()]
    bad += [f"not a web address: {url}" for r in rows if r[3] == "web"
            for url in r[1].split(" ") if not is_web_address(url)]

    def missing(how):
        return [r for r in rows if r[3] == how and not (RAW / f"{r[0]}.txt").is_file()]

    todo = [r for r in missing("script") if (ROOT / r[1]).is_file()]
    if todo and not check:
        bad += extract(todo)
    bad += [f"no capture: raw/{r[0]}.txt" for r in missing("script")]
    bad += [f"no transcription: raw/{r[0]}.txt. Restore it from a backup, or transcribe "
            f"{r[1]} from page images" for r in missing("hand")]
    bad += [f"no web capture: raw/{r[0]}.txt. Restore it from a backup, or copy the text "
            f"again from {r[1]}" for r in missing("web")]
    differ, notes = check_captures(rows, record=not check)
    bad += differ + check_form(rows)
    for line in bad + notes:
        print(line)
    print(f"{len(rows)} listed, {sum(len(missing(k)) for k in ('script', 'hand', 'web'))} without a capture, "
          f"{len(bad)} problem(s), {len(notes)} note(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
