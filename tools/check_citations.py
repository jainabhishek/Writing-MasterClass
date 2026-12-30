#!/usr/bin/env python3
"""Check the wiki's quotes and page numbers against the captures in raw/.

    python3 tools/check_citations.py            # problems, and counts of skips
    python3 tools/check_citations.py --skipped  # also list what was skipped

The tool reads one unit at a time: a paragraph, a list item, or a table row.
Inside a unit, a page number belongs to the nearest source link before it. On a
source page it belongs to that link only if no words and no closing bracket stand
between them, as in "([[b]], p. 9)" or "[[b]] (p. 9)". Any other page number
there belongs to the page's own source. A quotation belongs to the first
citation after it, or to the last one before it if none follows.

Problems (exit 1):
    no-capture  sources.tsv lists a source, and raw/ holds no pages for it
    bad-page    a page number that its source does not have, or that has no
                source link before it, or that stands beside a link to a page
                that is not a source
    unread      a page number in any form but these: "p. 5", "pp. 5-7", "pp. 5, 7,
                and 9", each with an optional ", image". The bracket around a
                page number may hold other digits only in a link, or after "ch."
                or "beats". A range that runs backward is also unread.
    quote       a quotation of 4 or more words that its cited source lacks. If
                "..." or square brackets divide it, each part needs 3 words or
                more, and the parts must stand in the same order in the source.
    quote-page  a quotation that the source has, but not on the cited page. It
                may start on the cited page and end on the next one.
    long-quote  a quotation of 15 words or more
    no-page     a source link on a concept, entity, overview, or synthesis page
                with no page number, in a unit of more than 12 words
    copied      12 or more words in a row that match a cited source and are not
                in quotation marks
    unbalanced  an odd number of straight double quotation marks in a unit, or a
                curly one with no partner, a mark such as « that the tool does not
                read, or a round bracket with no partner

Skipped, and counted in the output:
    short       quotations of 1 to 3 words
    image       quotations marked "(p. N, image)": words that only the PDF image
                shows. The mark covers only the quotations that it follows.
    uncited     quotations in a unit with no citation. On a source page they are
                looked up in the whole source, but no page is checked.
    in words    page numbers in the text, such as "page 12" or "Pages 7 to 11"

The tool cannot tell whether a page supports a claim, or who said the words. It
does not see a claim that has no source link at all, or a quotation with no
quotation marks. The match ignores case,
punctuation, spacing, and line-break hyphens, because PDF extraction changes
them.
"""
import re
import sys

from wikilib import RAW_DIR, ROOT, load_wiki, require, require_layout

PAGE_RE = re.compile(r"^=== PAGE (\d+) \[\w+\] ===$", re.M)
NUMS = r"\d+(?:\s*[-–]\s*\d+)?(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)\d+(?:\s*[-–]\s*\d+)?)*"
CITE = rf"\bpp?\.\s*(?P<cite>{NUMS})(?P<image>,\s*image\b)?(?!\w)"
CITE_RE = re.compile(CITE)
TOKEN_RE = re.compile(
    r"\[\[(?P<link>[^\]|#]+)[^\]]*\]\]"
    rf"|{CITE}"
    r'|"(?P<q1>[^"]+)"|“(?P<q2>[^”]+)”'
    r"|(?<![\w'’])['‘](?P<q3>[^'‘’\"]+(?:['’]\w[^'‘’\"]*)*)['’](?!\w)")
UNIT_RE = re.compile(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.) )|\n(?=\s*\|)|\n(?=#)")
# Everything that looks like a page number. What CITE_RE does not match is unread.
MARK_RE = re.compile(r"(?<![\w.])(?:pp?\.(?!m\.)|pgs?\b|pp?(?=\s*\d))", re.I)
LABEL_RE = re.compile(r"\b(?:ch\.|beats)\s*\d+(?:-\d+)?")
# Outside a bracket: a digit within three words of a page number.
NEAR_RE = re.compile(r"[^\w|.]*(?:[A-Za-z]+[^\w|.]+){0,3}\d")
IN_WORDS_RE = re.compile(r"\bpages?\s+\d+", re.I)
MIN_PIECE = 3
KINDS = ("no-capture", "bad-page", "unread", "quote", "quote-page", "long-quote",
         "no-page", "copied", "unbalanced")
MAX_QUOTE = 14
COPY_RUN = 12


def norm(s):
    s = re.sub(r"\[(?:check|X|\?|illegible)\]", " ", s)  # marks in transcriptions
    s = re.sub(r"[-\u00ad]\s*\n\s*", "", s)
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi")
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def words(s):
    s = re.sub(r"[-\u00ad]\s*\n\s*", "", s).replace("’", "'")
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", s.lower())


def pages_of(text):
    parts = PAGE_RE.split(text)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts), 2)}


def numbers(text):
    out = set()
    for a, b in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", text):
        out.update(range(int(a), int(b or a) + 1))
    return out


def listed_slugs():
    """The first column of sources.tsv: every source that needs a capture."""
    path = ROOT / "sources.tsv"
    require(path)
    return [line.split("\t")[0] for line in path.read_text(encoding="utf-8").split("\n")
            if line.strip() and not line.startswith("#")]


def pieces_of(quote):
    """The parts of a quotation between "..." and words in square brackets."""
    parts = re.split(r"\.\.\.|…|\[[^\]]*\]", quote)
    return [p for p in parts if norm(p)]


def bracket_around(text, at):
    """The text in the outermost round bracket around `at`, or None."""
    depth = start = 0
    for i, ch in enumerate(text):
        if ch == "(":
            start = i if depth == 0 else start
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth == 0 and start < at < i:
                return text[start:i]
        if i >= at and depth == 0:
            return None
    return text[start:] if depth else None


def unread_pages(text):
    """The page numbers in a unit that are not in a form that CITE_RE reads."""
    text = re.sub(r"\[\[[^\]]*\]\]", "[]", text)
    good = {m.start(): m for m in CITE_RE.finditer(text)}
    out = [text[m.start():m.start() + 20] for m in MARK_RE.finditer(text) if m.start() not in good]
    for at, m in good.items():
        inside = bracket_around(text, at)
        if inside is None:
            extra = NEAR_RE.match(text, m.end())
        else:
            extra = re.search(r"\d", LABEL_RE.sub("", CITE_RE.sub("", inside)))
        if extra:
            out.append(inside or text[at:extra.end()])
        out += [f"{a}-{b} runs backward" for a, b in
                re.findall(r"(\d+)\s*[-–]\s*(\d+)", m.group("cite")) if int(b) < int(a)]
    return out


def in_text(quote, hay):
    """True if the pieces of the quotation stand in `hay`, in the same order."""
    at = 0
    for piece in map(norm, pieces_of(quote)):
        at = hay.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    return True


def directly_beside(gap):
    """True if only earlier page numbers and punctuation stand in `gap`."""
    return ")" not in gap and not re.search(r"\w", re.sub(rf"\bpp?\.\s*{NUMS}(?:,\s*image\b)?", "", gap))


class Source:
    def __init__(self, text):
        self.pages = pages_of(text)
        self.norm = {n: norm(t) for n, t in self.pages.items()}
        self.all = norm("\n".join(self.pages.values()))
        toks = words("\n".join(self.pages.values()))
        self.runs = {tuple(toks[i:i + COPY_RUN]) for i in range(len(toks) - COPY_RUN + 1)}

    def on_page(self, quote, n):
        here, after = self.norm.get(n, ""), self.norm.get(n + 1, "")
        return in_text(quote, here) or (in_text(quote, here + after)
                                        and not in_text(quote, after))


def check_unit(unit, own, src, report, skip):
    """Check one unit. Return (quotations looked up, page numbers checked)."""
    text = " ".join(unit.split())
    linked, quotes, cites, last, link_end, beside = [], [], [], None, 0, None
    for m in TOKEN_RE.finditer(text):
        if m.group("link"):
            slug = m.group("link").strip()
            beside = (slug, m.end())
            if slug in src:
                last, link_end = slug, m.end()
                linked.append([slug, False])
        elif m.group("cite"):
            home = own if own and not (last and directly_beside(text[link_end:m.start()])) else last
            homes = [home] if home else []
            if beside and beside[0] not in src and directly_beside(text[beside[1]:m.start()]):
                report("bad-page", f"{m.group()} beside [[{beside[0]}]], which is not a source", text)
            if linked:
                linked[-1][1] = True
            ns = numbers(m.group("cite"))
            cites.append((m.start(), homes, ns, bool(m.group("image"))))
            bad = sorted(n for n in ns if not any(n in src[s].pages for s in homes))
            if bad:
                report("bad-page", f"p. {bad} in {homes or 'no linked source'}", text)
        else:
            quotes.append((m.start(), m.group("q1") or m.group("q2") or m.group("q3")))
    for what in unread_pages(text):
        report("unread", what, text)
    for m in IN_WORDS_RE.finditer(text):
        skip("in words", m.group())
    if text.count('"') % 2 or text.count("“") != text.count("”") or re.search("[«»„‟‹›＂]", text):
        report("unbalanced", "a quotation mark with no partner, or of an unknown kind", text)

    # "a)" is a list mark, and not a closing bracket.
    round_only = re.sub(r"(?<![\w'’])[a-z]\)", "", re.sub(r"\[\[[^\]]*\]\]", "", text))
    if round_only.count("(") != round_only.count(")"):
        report("unbalanced", "a round bracket with no partner", text)

    looked_up = 0
    for at, q in quotes:
        n = len(q.split())
        if n > MAX_QUOTE:
            report("long-quote", f"{n} words", q)
        if n < 4:
            skip("short", q)
            continue
        if min((len(words(p)) for p in pieces_of(q)), default=0) < MIN_PIECE:
            report("quote", f"a part has fewer than {MIN_PIECE} words", q)
            continue
        after = [c for c in cites if c[0] > at]
        if after:
            # "(p. 5; [[b]], p. 9)": citations in one bracket belong together.
            group = [after[0]]
            for c in after[1:]:
                if ")" in text[group[-1][0]:c[0]]:
                    break
                group.append(c)
        else:
            group = cites[-1:]
        if any(image for *_, image in group):
            skip("image", q)
            continue
        homes = [s for _, hs, _, _ in group for s in hs] or ([own] if own else [])
        if not group:
            skip("uncited", q)
        if not homes:
            continue
        looked_up += 1
        if not any(in_text(q, src[s].all) for s in homes):
            report("quote", f"not in {sorted(set(homes))}", q)
        elif group and not any(src[s].on_page(q, n) for _, hs, ns, _ in group
                               for s in hs for n in ns):
            pages = sorted(set().union(*(ns for _, _, ns, _ in group)))
            report("quote-page", f"not on p. {pages} of {sorted(set(homes))}", q)

    bare = re.sub(r"\[\[[^\]]*\]\]", "", text)
    if not own and len(bare.split()) > 12 and not text.startswith("#"):
        paged = {s for s, has in linked if has}
        for s in {s for s, _ in linked} - paged:
            report("no-page", s, text)

    plain = re.sub(r'"[^"]*"|“[^”]*”', " \x00 ", re.sub(r"\[\[[^\]]*\]\]", " \x00 ", text))
    for s in {s for s, _ in linked} | ({own} if own else set()):
        for part in plain.split("\x00"):
            toks = words(part)
            for i in range(len(toks) - COPY_RUN + 1):
                if tuple(toks[i:i + COPY_RUN]) in src[s].runs:
                    report("copied", s, " ".join(toks[i:i + COPY_RUN]))
                    break
    return looked_up, sum(len(ns) for _, _, ns, _ in cites)


def main():
    require_layout()
    found = {k: [] for k in KINDS}
    skipped = {"short": [], "image": [], "uncited": [], "in words": []}
    src = {p.stem: Source(p.read_text(encoding="utf-8")) for p in RAW_DIR.glob("*.txt")}
    for slug in listed_slugs():
        if slug not in src or not src[slug].pages:
            found["no-capture"].append(f"raw/{slug}.txt")
            src.pop(slug, None)
    quotes = cites = 0
    for d in load_wiki():
        own = d["slug"] if d["slug"] in src else None

        def report(kind, what, text):
            found[kind].append(f"{d['rel']}: {what}: {text[:110]}")

        def skip(kind, text):
            skipped[kind].append(f"{d['rel']}: {text}")

        for unit in UNIT_RE.split(d["body"]):
            q, c = check_unit(unit, own, src, report, skip)
            quotes, cites = quotes + q, cites + c
    print(f"Looked up {quotes} quotation(s) and {cites} page number(s) in {len(src)} capture(s).")
    for k, v in found.items():
        print(f"  {k:<11}{len(v):>4} found")
    print("Skipped: " + ", ".join(f"{len(v)} {k}" for k, v in skipped.items()))
    for groups in (found, skipped if "--skipped" in sys.argv[1:] else {}):
        for k, v in groups.items():
            for line in v:
                print(f"{k}: {line}")
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
