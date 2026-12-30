#!/usr/bin/env python3
"""Print pages of a capture, to check a claim: tools/show_page.py <slug> 12 13"""
import sys
from check_citations import pages_of
from wikilib import RAW_DIR

pages = pages_of((RAW_DIR / f"{sys.argv[1]}.txt").read_text(encoding="utf-8"))
for n in map(int, sys.argv[2:]):
    print(f"--- {sys.argv[1]} p. {n}\n{' '.join(pages[n].split())}")
