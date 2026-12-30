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
    unread      a page number that is not in one of these forms: "p. 5",
                "pp. 5-7", "pp. 5, 7, and 9", each with an optional ", image".
                The tool reports these cases:
                - "p 5", "pg. 5", "P. 5", or "p. xii", in any place
                - other digits in a bracket that holds a link or a page number,
                  unless they stand in the link, or after "ch." or "beats"
                - a bracket that holds only numbers, such as "(5)" or "[5]". A
                  bracket that holds only years from 1500 to 2099 is allowed.
                - "page 5" in a bracket
                - other digits within three words after a page number
                - a range that runs backward
                It does not report "page 5" outside a bracket, but counts it.
    quote       a quotation of 4 or more words that its cited source lacks. If
                "..." or square brackets divide it, each part needs 3 words or
                more, and the parts must stand in the same order in the source.
                A part starts and ends at a whole word of the source, except where
                a square bracket touches it, as in "[w]rite".
    quote-page  a quotation that the source has, but not on the cited page. It
                may start on the cited page and end on the next one.
    long-quote  a quotation of 15 words or more
    no-page     a source link on a concept, entity, overview, or synthesis page
                with no page number, in a unit of more than 12 words. A link in a
                round bracket needs its own page number. A link in the running
                text needs one, or another link to that source that has one.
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

from wikilib import RAW_DIR, ROOT, load_wiki, options, require, require_layout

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
# A bracket that holds only numbers, and the years that such a bracket may hold.
BARE_RE = re.compile(rf"\s*{NUMS}(?:,\s*image)?\s*")
YEAR_RE = re.compile(r"(?:1[5-9]|20)\d\d")
MIN_PIECE = 3
KINDS = ("no-capture", "bad-page", "unread", "quote", "quote-page", "long-quote",
         "no-page", "copied", "unbalanced")
MAX_QUOTE = 14
COPY_RUN = 12


class Text:
    """Text without case, spacing, or punctuation, and where its words start and end."""

    def __init__(self, s=""):
        s = re.sub(r"\[(?:check|X|\?|illegible)\]", " ", s)  # marks in transcriptions
        s = re.sub(r"[-\u00ad]\s*\n\s*", "", s)
        s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi")
        self.s, self.starts, self.ends = "", set(), set()
        parts, at = [], 0
        # "can't" is one word, so that "can" does not match a part of it.
        for word in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", s.lower()):
            plain = re.sub(r"[^a-z0-9]+", "", word)
            self.starts.add(at)
            at += len(plain)
            self.ends.add(at)
            parts.append(plain)
        self.s = "".join(parts)

    def __add__(self, other):
        both, n = Text(), len(self.s)
        both.s = self.s + other.s
        both.starts = self.starts | {n + i for i in other.starts}
        both.ends = self.ends | {n + i for i in other.ends}
        return both

    def find(self, piece, at, cut_start, cut_end):
        """The end of the first match from `at` that starts and ends at a whole word, or -1."""
        while (at := self.s.find(piece, at)) >= 0:
            end = at + len(piece)
            if (cut_start or at in self.starts) and (cut_end or end in self.ends):
                return end
            at += 1
        return -1


def norm(s):
    return Text(s).s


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


def brackets(text):
    """The text in each outermost bracket, round or square. A link is "\x00"."""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "([":
            start = i + 1 if depth == 0 else start
            depth += 1
        elif ch in ")]" and depth:
            depth -= 1
            if depth == 0:
                out.append(text[start:i])
    return out + ([text[start:]] if depth else [])


def unread_pages(text):
    """The page numbers in a unit that are not in a form that CITE_RE reads."""
    text = re.sub(r"\[\[[^\]]*\]\]", "\x00", text)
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
    for inside in brackets(text):
        rest = LABEL_RE.sub("", CITE_RE.sub("", inside))
        bare = BARE_RE.fullmatch(rest) and not all(map(YEAR_RE.fullmatch, re.findall(r"\d+", rest)))
        if bare or IN_WORDS_RE.search(rest) or ("\x00" in inside and re.search(r"\d", rest)):
            out.append(f"({inside})".replace("\x00", "[[...]]"))
    return out


def in_text(quote, hay):
    """True if the pieces of the quotation stand in `hay`, in the same order."""
    at = 0
    for piece in re.finditer(r"(\[[^\]]*\])|((?:(?!\.\.\.|…|\[[^\]]*\]).)+)", quote, re.S):
        if piece.group(1) or not norm(piece.group()):
            continue
        # "[w]rite": the bracket replaces a part of the word that it touches.
        cut_start = re.search(r"\]\w$", quote[:piece.start() + 1])
        cut_end = re.match(r"\w\[", quote[piece.end() - 1:])
        at = hay.find(norm(piece.group()), at, cut_start, cut_end)
        if at < 0:
            return False
    return True


def directly_beside(gap):
    """True if only earlier page numbers and punctuation stand in `gap`."""
    return ")" not in gap and not re.search(r"\w", re.sub(rf"\bpp?\.\s*{NUMS}(?:,\s*image\b)?", "", gap))


class Source:
    def __init__(self, text):
        self.pages = pages_of(text)
        self.text = {n: Text(t) for n, t in self.pages.items()}
        self.all = Text("\n".join(self.pages.values()))
        toks = words("\n".join(self.pages.values()))
        self.runs = {tuple(toks[i:i + COPY_RUN]) for i in range(len(toks) - COPY_RUN + 1)}

    def on_page(self, quote, n):
        here, after = self.text.get(n, Text()), self.text.get(n + 1, Text())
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
                linked.append([slug, False, bracket_around(text, m.start()) is not None])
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
        paged = {s for s, has, _ in linked if has}
        for s in sorted({s for s, has, cited in linked if not has and (cited or s not in paged)}):
            report("no-page", s, text)

    plain = re.sub(r'"[^"]*"|“[^”]*”', " \x00 ", re.sub(r"\[\[[^\]]*\]\]", " \x00 ", text))
    for s in {s for s, *_ in linked} | ({own} if own else set()):
        for part in plain.split("\x00"):
            toks = words(part)
            for i in range(len(toks) - COPY_RUN + 1):
                if tuple(toks[i:i + COPY_RUN]) in src[s].runs:
                    report("copied", s, " ".join(toks[i:i + COPY_RUN]))
                    break
    return looked_up, sum(len(ns) for _, _, ns, _ in cites)


def main():
    show = "--skipped" in options(__doc__, "--skipped")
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
    for groups in (found, skipped if show else {}):
        for k, v in groups.items():
            for line in v:
                print(f"{k}: {line}")
    return 1 if any(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
