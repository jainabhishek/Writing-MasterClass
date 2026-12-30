#!/usr/bin/env python3
"""Print pages of a capture, to check a claim: tools/show_page.py <slug> 12 13"""
import sys

from check_citations import pages_of
from wikilib import RAW_DIR


def main():
    if len(sys.argv) < 3 or not all(a.isdigit() for a in sys.argv[2:]):
        raise SystemExit(__doc__)
    slug, path = sys.argv[1], RAW_DIR / f"{sys.argv[1]}.txt"
    if not path.is_file():
        raise SystemExit(f"error: raw/{slug}.txt does not exist")
    pages = pages_of(path.read_text(encoding="utf-8"))
    for n in map(int, sys.argv[2:]):
        if n not in pages:
            raise SystemExit(f"error: {slug} has no page {n}; it has {len(pages)} pages")
        print(f"--- {slug} p. {n}\n{' '.join(pages[n].split())}")


if __name__ == "__main__":
    main()
