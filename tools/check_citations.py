#!/usr/bin/env python3
"""Check the wiki's quotes and page numbers against the captures in raw/.

    python3 tools/check_citations.py

Checks:
    bad-page    a cited page number that the source does not have
    quote       a quotation of 4 or more words that no cited source contains.
                Cited sources are those that the same paragraph links to, plus
                the page's own capture on a source page.
    quote-page  a quotation that exists in a cited source, but not on a page
                that the same paragraph cites, or on the page after it
    long-quote  a quotation over 15 words
    no-page     a paragraph on a concept, entity, or synthesis page that links
                to a source, says more than 12 words, and gives no page number

The match ignores case, punctuation, spacing, and line-break hyphens, because
PDF extraction changes them. Write "(p. 12, image)" when words are visible only
in the PDF image: the quotations in that paragraph are counted, not looked up.
Exit 1 if any check found a problem.
"""
import re
import sys

from wikilib import RAW_DIR, WIKI_DIR, load_wiki, require_layout

PAGE_RE = re.compile(r"^=== PAGE (\d+) \[\w+\] ===$", re.M)
QUOTE_RE = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')
CITE_RE = re.compile(r"\bpp?\.\s*((?:\d+(?:\s*[-–]\s*\d+)?(?:\s*(?:,|and)\s*)?)+)")
IMAGE_RE = re.compile(r"\bpp?\. \d+, image\b")
LINK_RE = re.compile(r"\[\[([^\]|#]+)")


def norm(s):
    s = re.sub(r"\[(?:check|X|\?|illegible)\]", " ", s)  # marks in transcriptions
    s = re.sub(r"[-\u00ad]\s*\n\s*", "", s)
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi")
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def pages_of(text):
    parts = PAGE_RE.split(text)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts), 2)}


def cited(text):
    out = set()
    for m in CITE_RE.finditer(text):
        for a, b in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", m.group(1)):
            out.update(range(int(a), int(b or a) + 1))
    return out


def in_text(quote, hay):
    pieces = [norm(p) for p in re.split(r"\.\.\.|…|\[[^\]]*\]", quote)]
    return all(p in hay for p in pieces if p)


def main():
    require_layout()
    raw = {p.stem: pages_of(p.read_text(encoding="utf-8")) for p in RAW_DIR.glob("*.txt")}
    whole = {s: norm("\n".join(ps.values())) for s, ps in raw.items()}
    found = {k: [] for k in ("bad-page", "quote", "quote-page", "long-quote", "no-page")}
    quotes = cites = images = 0
    for d in load_wiki():
        own = d["slug"] if d["slug"] in raw else None
        for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.) )", d["body"]):
            linked = [s for s in LINK_RE.findall(block) if s in raw]
            srcs = [own, *linked] if own else linked
            where = f"{d['rel']}: {' '.join(block.split())[:70]}"
            if own:
                # "(p. 41)" may belong to the page's own source or to a source
                # that the block links to, so a number is bad if none has it.
                pairs = []
                cites += len(cited(block))
                bad = sorted(n for n in cited(block) if not any(n in raw[s] for s in srcs))
                if bad:
                    found["bad-page"].append(f"{where} -> no cited source has page {bad}")
            else:
                bits = re.split(r"(?=\[\[)", block)
                pairs = [(LINK_RE.match(b).group(1), cited(b)) for b in bits
                         if LINK_RE.match(b) and LINK_RE.match(b).group(1) in raw]
                # A bare list of links ("Appears in") makes no claim to cite.
                claim = re.sub(r"\[\[[^\]]*\]\]", "", block)
                if (srcs and not cited(block) and len(claim.split()) > 12
                        and not block.lstrip().startswith("#")):
                    found["no-page"].append(where)
            for s, ns in pairs:
                cites += len(ns)
                bad = sorted(n for n in ns if n not in raw[s])
                if bad:
                    found["bad-page"].append(f"{where} -> {s} has no page {bad}")
            for m in QUOTE_RE.finditer(block):
                q = m.group(1) or m.group(2)
                n = len(q.split())
                if n < 4 or not srcs:
                    continue
                if IMAGE_RE.search(block):
                    images += 1
                    continue
                quotes += 1
                if n > 15:
                    found["long-quote"].append(f"{d['rel']}: {n} words: {q[:70]}")
                if not any(in_text(q, whole[s]) for s in srcs):
                    found["quote"].append(f"{d['rel']}: {q}")
                elif cited(block):
                    near = {p for n in cited(block) for p in (n, n + 1)}
                    hay = norm("\n".join(raw[s].get(p, "") for s in srcs for p in sorted(near)))
                    if not in_text(q, hay):
                        found["quote-page"].append(f"{d['rel']}: {q}")
    print(f"Checked {quotes} quotation(s) and {cites} page citation(s). "
          f"{images} quotation(s) marked as image-only were not looked up.")
    for k, v in found.items():
        print(f"  {k:<11}{len(v):>4} found")
    for k, v in found.items():
        for line in v:
            print(f"{k}: {line}")
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
