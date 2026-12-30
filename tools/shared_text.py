#!/usr/bin/env python3
"""List every pair of class guides that print the same words.

    python3 tools/shared_text.py            # one line for each pair
    python3 tools/shared_text.py --show     # also print the shared passages

A shared passage is a run of 12 or more identical words. The tool ignores the
"Title:", "PDF:", and "Capture:" lines. It cannot find advice that staff
reworded, so a pair that is not listed here may still share advice.
"""
import itertools

from check_citations import COPY_RUN, Source, listed_slugs, words
from wikilib import RAW_DIR, options, require_layout


def tokens(pages):
    """The words of a capture in order, each with its page number."""
    return [(w, n) for n, text in sorted(pages.items()) for w in words(text)]


def shared(a, b):
    """Yield (passage, page in a, page in b) for each longest shared run."""
    where = {}
    for j in range(len(b) - COPY_RUN + 1):
        where.setdefault(tuple(w for w, _ in b[j:j + COPY_RUN]), j)
    i = 0
    while i <= len(a) - COPY_RUN:
        j = where.get(tuple(w for w, _ in a[i:i + COPY_RUN]))
        if j is None:
            i += 1
            continue
        k = COPY_RUN
        while i + k < len(a) and j + k < len(b) and a[i + k][0] == b[j + k][0]:
            k += 1
        yield " ".join(w for w, _ in a[i:i + k]), a[i][1], b[j][1]
        i += k


def main():
    show = "--show" in options(__doc__, "--show")
    require_layout()
    guides = {}
    for slug in listed_slugs():
        if slug.endswith(("class-guide", "class-workbook")):
            path = RAW_DIR / f"{slug}.txt"
            if not path.is_file():
                raise SystemExit(f"error: raw/{slug}.txt is missing")
            guides[slug] = tokens(Source(path.read_text(encoding="utf-8")).pages)
    pairs = 0
    for a, b in itertools.combinations(sorted(guides), 2):
        runs = list(shared(guides[a], guides[b]))
        if not runs:
            continue
        pairs += 1
        total = sum(len(p.split()) for p, _, _ in runs)
        print(f"{total:>4} words  {a} p. {sorted({x for _, x, _ in runs})}"
              f"  =  {b} p. {sorted({y for _, _, y in runs})}")
        if show:
            for p, x, y in runs:
                print(f"        p. {x} / p. {y}: {p}")
    print(f"{pairs} pair(s) of {len(guides)} guides share a run of {COPY_RUN} words")


if __name__ == "__main__":
    main()
