#!/usr/bin/env python3
"""Tests for the wiki tools: python3 tools/test_tools.py

Each test builds a small wiki in a temporary folder, plants a mistake, and runs
the real tool on it. No PDF, capture, or Mac is needed. Not tested here:
tools/pdf2txt.swift, which reads the PDFs.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
FOX = "The quick brown fox jumps over the lazy dog"
LONG = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
CAPTURE_A = f"""Title: A
=== PAGE 1 [text] ===
{FOX}. A quote that starts here
=== PAGE 2 [text] ===
and ends there. {LONG}.
=== PAGE 3 [text] ===
Nothing here either.
"""
# Words that a shorter word stands inside: "able" in "unable", "can" in "can't".
CAPTURE_C = """Title: C
=== PAGE 1 [text] ===
He is unable to write every day. He says you can't stop now. Then he rewrites
"""
CAPTURE_B = """Title: B
=== PAGE 1 [transcribed] ===
Some other words entirely, from another writer.
"""


class Wiki(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        shutil.copytree(TOOLS, self.root / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        for d in ("raw", "wiki/sources", "wiki/concepts", "wiki/entities", "wiki/synthesis"):
            (self.root / d).mkdir(parents=True)
        self.write("index.md", "")
        self.write("raw/src.txt", CAPTURE_A)
        self.write("raw/other.txt", CAPTURE_B)
        self.write("sources.tsv", "src\ta.pdf\tA\tscript\nother\tb.pdf\tB\thand\n")
        self.write("a.pdf", "x")
        self.write("b.pdf", "x")
        # A healthy wiki: two source pages and a concept page, all linked.
        self.page("sources/src.md", "See [[topic]].", "source", "Alpha guide",
                  "source_path: raw/src.txt\n")
        self.page("sources/other.md", "See [[topic]].", "source", "Second workbook",
                  "source_path: raw/other.txt\n")
        self.page("concepts/topic.md", "See [[src]] and [[other]].", title="Topic")
        self.assertEqual(self.run_tool("build_index.py")[0], 0)

    def write(self, path, text):
        (self.root / path).write_text(text, encoding="utf-8")

    def page(self, path, body, kind="concept", title="Page", extra="", tags="[t]"):
        self.write(f"wiki/{path}", f"---\ntitle: {title}\ntype: {kind}\ncreated: 2026-12-29\n"
                   f"updated: 2026-12-29\n{extra}tags: {tags}\n---\n\n# {title}\n\n> Summary.\n\n{body}\n")

    def run_tool(self, name, *args):
        r = subprocess.run([sys.executable, str(self.root / "tools" / name), *args],
                           capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


class CheckCitations(Wiki):
    def check(self, body, path="concepts/c.md"):
        self.page(path, body, "source" if path.startswith("sources") else "concept")
        return self.run_tool("check_citations.py")

    def assertFlags(self, kind, body, path="concepts/c.md"):
        code, out = self.check(body, path)
        self.assertEqual(code, 1, out)
        self.assertIn(f"\n{kind}: ", out)

    def assertClean(self, body, path="concepts/c.md"):
        code, out = self.check(body, path)
        self.assertEqual(code, 0, out)
        return out

    def test_good_quotes_pass(self):
        self.assertClean('He says "quick brown fox jumps" ([[src]], p. 1).')
        self.assertClean('He says "quick brown fox jumps" (p. 1).', "sources/src.md")
        self.assertClean('Two pages: "A quote that starts here and ends there" ([[src]], p. 1).')
        self.assertClean('Both: "quick brown fox jumps" ([[src]], p. 3; [[src]], p. 1).')

    def test_page_that_does_not_exist(self):
        self.assertFlags("bad-page", "A claim ([[src]], p. 9).")
        self.assertFlags("bad-page", "A claim (p. 9).", "sources/src.md")
        self.assertFlags("bad-page", "A claim ([[src]] and [[topic]], p. 99).")
        self.assertFlags("bad-page", "A claim ([[src]], pp. 1, 3, and 9).")

    def test_a_named_source_is_the_only_one_that_counts(self):
        # src has 3 pages, and other has 1. The page's own source is no excuse.
        for cite in ("([[other]], p. 3)", "[[other]] (p. 3)", "([[other]], p. 1; p. 3)"):
            self.assertFlags("bad-page", f"A claim {cite}.", "sources/src.md")
        self.assertFlags("quote", 'He says "quick brown fox jumps" ([[other]], p. 1).', "sources/src.md")
        # A bare number is the page's own source, whatever the text links to.
        self.assertClean("As in [[other]], he says so (p. 3). See ([[other]], p. 1) and (p. 2).",
                         "sources/src.md")
        self.assertFlags("bad-page", "A claim by [[src]] that she repeats (p. 3).", "sources/other.md")

    def test_page_numbers_that_the_tool_cannot_read(self):
        forms = ["p. xii", "p. 1ff", "p. 1a", "P. 1", "PP. 1-2", "p 1", "pg. 1", "pgs 1-2", "pp. 3-1",
                 "p. 1 (and 99)", "p. 1, 99ff", "pp. 1 99", "p. 1.99"]
        forms += [f"pp. 1{joint}99" for joint in (" to ", " & ", "—", "; ", ", then ", ", or ", " + ",
                                                  " plus ", " until ", " as well as ", "/", " … ")]
        for form in forms:
            for path in ("concepts/c.md", "sources/src.md"):
                self.assertFlags("unread", f"A claim ([[src]], {form}).", path)
            self.assertFlags("unread", f"A claim ({form}) here.", "sources/src.md")
        for body in ("On p. 1 and then on 99 he says so.", "See p. 1, 2, then 99."):
            self.assertFlags("unread", body, "sources/src.md")

    def test_numbers_in_a_bracket_without_a_page_mark(self):
        for inside in ("999", "999, image", "9-12", "1, 3, and 9", "1984, 3", "page 1", "see pages 1-2"):
            for left, right in ("()", "[]"):
                for path in ("concepts/c.md", "sources/src.md"):
                    self.assertFlags("unread", f"A claim {left}{inside}{right}.", path)
        for inside in ("[[src]], 999", "[[src]] 999", "[[src]], page 1", "[[src]]: 1-2", "999, [[src]]",
                       "[[src]], p. 1; [[other]], 1", "[[topic]], 999", "[[src]], 1984"):
            for path in ("concepts/c.md", "sources/src.md"):
                self.assertFlags("unread", f"A claim ({inside}).", path)
        self.assertFlags("unread", "A claim (p. 1) (99).", "sources/src.md")

    def test_numbers_in_a_bracket_that_are_not_pages(self):
        self.assertClean("Two films (1984) and (1999-2004), and a son (he is 12).", "sources/src.md")
        self.assertClean("## Openings (chapters 5 and 6)", "sources/src.md")

    def test_page_numbers_that_the_tool_reads(self):
        self.assertClean("A claim (ch. 9, p. 1; beats 2-7, pp. 1-2). On p. 1 he says so.", "sources/src.md")
        self.assertIn("2 in words", self.assertClean("Page 1 and pages 2-3 differ.", "sources/src.md"))
        self.assertClean("A claim ([[src]], pp. 1-2, 3; [[other]], p. 1). He starts at 5 p.m. each day.")

    def test_joined_quote_keeps_its_order(self):
        self.assertClean('He says "the quick brown ... the lazy dog" ([[src]], p. 1).')
        self.assertClean('He says "[A fox] jumps over the lazy dog" ([[src]], p. 1).')
        self.assertFlags("quote", 'He says "the lazy dog ... the quick brown" ([[src]], p. 1).')

    def test_quote_starts_and_ends_at_a_whole_word(self):
        self.write("raw/src.txt", CAPTURE_C)
        for path in ("concepts/c.md", "sources/src.md"):
            for quote in ("able to write every day", "He is unable to wri", "he says you can",
                          "able to write ... you can't stop", "is unable to ... says you can",
                          "[He is] able to write every day"):
                self.assertFlags("quote", f'He says "{quote}" ([[src]], p. 1).', path)
            for quote in ("unable to write every day", "you can't stop now", "[un]able to write every day",
                          "[W]rite every day. He says", "is unable to writ[e]", "is unable to ... every day. He"):
                self.assertClean(f'He says "{quote}" ([[src]], p. 1).', path)

    def test_quote_with_too_few_words_to_look_up(self):
        for quote in ("[he always writes in the rain]", "the ... fox ... lazy ... dog",
                      "[he always writes] over the dog [in rain]", "... [always] ... [in the rain]"):
            self.assertFlags("quote", f'He says "{quote}" ([[src]], p. 1).')
            self.assertFlags("quote", f'He says "{quote}" (p. 1).', "sources/src.md")

    def test_page_number_beside_a_page_that_is_not_a_source(self):
        self.assertFlags("bad-page", "A claim ([[topic]], p. 1).", "sources/src.md")
        self.assertFlags("bad-page", "As [[src]] says ([[topic]], p. 1).")

    def test_page_number_with_no_source_beside_it(self):
        self.assertFlags("bad-page", "First ([[src]], p. 1).\n\n- Then this (p. 2).")
        self.assertFlags("bad-page", "| A | B |\n|---|---|\n| [[src]] | (p. 1) |\n| x | (p. 1) |")

    def test_invented_quote(self):
        self.assertFlags("quote", 'He says "always write in the rain" ([[src]], p. 1).')
        self.assertFlags("quote", "He says 'always write in the rain' ([[src]], p. 1).")
        self.assertFlags("quote", 'He says "always write\nin the rain" ([[src]], p. 1).')
        self.assertFlags("quote", 'He says "always write in the rain" here.', "sources/src.md")

    def test_quote_on_the_wrong_page(self):
        for path in ("concepts/c.md", "sources/src.md"):
            self.assertFlags("quote-page", 'He says "quick brown fox jumps" ([[src]], p. 3).', path)
        self.assertFlags("quote-page", 'He says "and ends there" and "one two three four" ([[src]], p. 1).')

    def test_other_citations_in_the_paragraph_do_not_excuse_a_quote(self):
        self.assertFlags("quote-page", 'He says "quick brown fox jumps" ([[src]], p. 3). '
                                       "She differs ([[src]], p. 1).")
        self.assertFlags("quote", 'She says "quick brown fox jumps" ([[other]], p. 1). '
                                  "He agrees ([[src]], p. 1).")

    def test_long_quote(self):
        self.assertFlags("long-quote", f'He says "{LONG}" ([[src]], p. 2).')
        self.assertFlags("long-quote", f'He says "{LONG}" ([[src]], p. 2, image).')

    def test_claim_without_a_page(self):
        claim = "He says that every writer must plan the whole story before the first draft"
        self.assertFlags("no-page", f"{claim} ([[src]]).")
        self.assertFlags("no-page", f"{claim} ([[src]]). She does not ([[other]], p. 1).")
        # A page number on one citation is no excuse for another one.
        self.assertFlags("no-page", f"{claim} ([[src]]). He repeats it ([[src]], p. 1).")
        self.assertFlags("no-page", f"{claim} ([[src]], p. 1). He repeats it ([[src]]).")
        self.assertFlags("no-page", f"{claim} ([[src]]; [[src]], p. 1).")
        self.assertClean(f"In [[src]], {claim} ([[src]], p. 1).")

    def test_copied_words(self):
        copied = LONG.replace("fifteen", "")
        self.assertFlags("copied", f"He says {copied} ([[src]], p. 2).")
        self.assertFlags("copied", f"He says {copied} (p. 2).", "sources/src.md")

    def test_unbalanced_quotation_marks(self):
        self.assertFlags("unbalanced", 'He says "quick brown fox jumps ([[src]], p. 1).')
        self.assertFlags("unbalanced", 'He says “quick brown fox jumps ([[src]], p. 1).')
        self.assertFlags("unbalanced", "A claim ([[src]], p. 1), then 99).")
        self.assertFlags("unbalanced", "A claim ([[src]], p. 1.")
        self.assertClean("Steps a), b), and c) are his (as [[src]] says, p. 1).")
        self.assertFlags("unbalanced", 'He says «quick brown fox jumps» ([[src]], p. 1).')

    def test_image_mark_covers_only_its_own_quote(self):
        out = self.assertClean('He says "words in a picture" ([[src]], p. 1, image).')
        self.assertIn("1 image", out)
        self.assertFlags("quote", 'He says "words in a picture" ([[src]], p. 1, image). '
                                  'He adds "always write in the rain" ([[src]], p. 1).')

    def test_skipped_quotes_are_counted(self):
        self.assertIn("1 short", self.assertClean('He says "brown fox" ([[src]], p. 1).'))
        self.assertIn("1 uncited", self.assertClean('He says "always write in the rain".'))

    def test_missing_or_empty_capture(self):
        self.write("raw/other.txt", "Title: B\n")
        self.assertFlags("no-capture", "Text.")
        (self.root / "raw/other.txt").unlink()
        self.assertFlags("no-capture", "Text.")

    def test_every_kind_of_problem_has_a_test(self):
        source = (TOOLS / "check_citations.py").read_text(encoding="utf-8")
        kinds = re.findall(r'"([\w-]+)"', re.search(r"KINDS = \((.*?)\)", source, re.S).group(1))
        tests = Path(__file__).read_text(encoding="utf-8")
        self.assertEqual([k for k in kinds if f'assertFlags("{k}"' not in tests], [])


class Lint(Wiki):
    def assertFinds(self, check):
        code, out = self.run_tool("lint.py")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, rf"\n{check} \(\d+\):")

    def test_healthy_wiki_passes(self):
        code, out = self.run_tool("lint.py")
        self.assertEqual(code, 0, out)

    def test_frontmatter(self):
        self.page("concepts/topic.md", "[[src]] [[other]]", title="Topic", tags="[]")
        self.assertFinds("frontmatter")

    def test_page_type(self):
        self.page("concepts/topic.md", "[[src]] [[other]]", "entity", "Topic")
        self.assertFinds("page-type")

    def test_broken_links(self):
        self.page("concepts/topic.md", "[[src]] [[other]] [[nowhere]]", title="Topic")
        self.assertFinds("broken-links")

    def test_orphans_and_not_in_index(self):
        self.page("concepts/lonely.md", "[[src]]", title="Lonely")
        self.assertFinds("orphans")
        self.assertFinds("not-in-index")

    def test_no_citation(self):
        self.page("concepts/plain.md", "[[topic]]", title="Plain")
        self.assertFinds("no-citation")

    def test_source_file_and_uncited_raw(self):
        self.page("sources/src.md", "[[topic]]", "source", "Alpha guide",
                  "source_path: raw/gone.txt\n")
        self.assertFinds("source-file")
        self.assertFinds("uncited-raw")

    def test_unsearchable_raw(self):
        self.write("raw/scan.pdf", "x")
        self.assertFinds("unsearchable-raw")

    def test_model_scope(self):
        self.page("concepts/topic.md", "[[src]] [[other]]", title="Topic", extra="models: [m]\n")
        self.assertFinds("model-scope")

    def test_duplicates_and_the_ignore_file(self):
        self.page("concepts/topics.md", "[[src]] [[topic]]", title="Topic")
        self.assertFinds("duplicates")
        self.assertEqual(self.run_tool("dedup.py", "check", "topic", "--title", "Topic")[0], 1)
        self.assertEqual(self.run_tool("dedup.py", "check", "unrelated", "--title", "Zebra")[0], 0)
        self.write("dedup-ignore.txt", "topic topics  # test\n")
        self.assertNotRegex(self.run_tool("lint.py")[1], r"\nduplicates \(")

    def test_duplicate_source_among_several_urls(self):
        self.page("sources/src.md", "See [[topic]].", "source", "Alpha guide",
                  'source_path: raw/src.txt\nsource_url: "https://a.example/1 https://a.example/2"\n')
        for urls, code in (("https://a.example/2", 1), ("https://a.example/9 http://www.a.example/1/", 1),
                           ("https://a.example/3", 0), ("https://a.example", 0)):
            got, out = self.run_tool("dedup.py", "check", "zebra", "--title", "Zebra", "--url", urls)
            self.assertEqual(got, code, f"{urls}: {out}")

    def test_every_check_has_a_test(self):
        source = (TOOLS / "lint.py").read_text(encoding="utf-8")
        checks = re.findall(r'^        \("([\w-]+)", check_', source, re.M)
        self.assertEqual(len(checks), 11)
        tests = Path(__file__).read_text(encoding="utf-8")
        self.assertEqual([c for c in checks if f'assertFinds("{c}")' not in tests], [])


class OtherTools(Wiki):
    def test_index_lists_a_new_page_and_reports_staleness(self):
        self.page("concepts/brand-new.md", "Text.")
        self.assertEqual(self.run_tool("build_index.py", "--check")[0], 1)
        self.assertEqual(self.run_tool("build_index.py")[0], 0)
        self.assertIn("[[brand-new]]", (self.root / "index.md").read_text())
        self.assertEqual(self.run_tool("build_index.py", "--check")[0], 0)

    def test_index_refuses_a_page_with_no_summary(self):
        self.write("wiki/concepts/bare.md", "---\ntitle: Bare\ntype: concept\n---\n\n# Bare\n")
        code, out = self.run_tool("build_index.py")
        self.assertEqual(code, 1, out)

    def test_agents_file_is_copied_and_reports_staleness(self):
        self.write("CLAUDE.md", "# CLAUDE.md\n<!-- sync-note -->x<!-- /sync-note -->\nRules.\n")
        self.assertEqual(self.run_tool("sync_agents.py", "--check")[0], 1)
        self.assertEqual(self.run_tool("sync_agents.py")[0], 0)
        self.assertEqual(self.run_tool("sync_agents.py", "--check")[0], 0)

    def test_search_finds_raw_text_with_its_line(self):
        code, out = self.run_tool("search.py", "lazy dog", "--scope", "raw")
        self.assertEqual(code, 0, out)
        self.assertIn("raw/src.txt:3", out)

    def test_show_page(self):
        self.assertIn("lazy dog", self.run_tool("show_page.py", "src", "1")[1])
        self.assertEqual(self.run_tool("show_page.py", "src", "9")[0], 1)
        self.assertEqual(self.run_tool("show_page.py", "gone", "1")[0], 1)

    def test_shared_text(self):
        self.write("sources.tsv", "x-class-guide\ta.pdf\tA\tscript\ny-class-guide\tb.pdf\tB\tscript\n")
        self.write("raw/x-class-guide.txt", CAPTURE_A)
        self.write("raw/y-class-guide.txt", CAPTURE_B)
        self.assertIn("0 pair(s)", self.run_tool("shared_text.py")[1])
        self.write("raw/y-class-guide.txt", CAPTURE_B + LONG)
        code, out = self.run_tool("shared_text.py")
        self.assertIn("15 words  x-class-guide p. [2]  =  y-class-guide p. [1]", out)
        self.assertIn("1 pair(s) of 2 guides", out)
        (self.root / "raw/y-class-guide.txt").unlink()
        self.assertEqual(self.run_tool("shared_text.py")[0], 1)


class Options(Wiki):
    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}

    def test_every_tool_refuses_an_unknown_option_and_changes_nothing(self):
        self.write("CLAUDE.md", "<!-- sync-note -->x<!-- /sync-note -->\nNew rules.\n")
        self.page("concepts/brand-new.md", "Text.")
        before = self.files()
        names = sorted(p.name for p in TOOLS.glob("*.py") if p.name not in ("test_tools.py", "wikilib.py"))
        self.assertGreater(len(names), 7)
        for name in names:
            # For search.py, a bare word is a query.
            for args in (("--chekc",), ("--check", "--chekc")) + ((("extra",),) if name != "search.py" else ()):
                code, out = self.run_tool(name, *args)
                self.assertNotEqual(code, 0, f"{name} {args}: {out}")
            self.assertRegex(self.run_tool(name, "--help")[1], rf"(?i)tools/{name}|usage")
        self.assertEqual(self.files(), before)


class ExtractPdfs(Wiki):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.check()[0], 0)  # writes captures.tsv

    def test_emptied_cut_or_edited_capture(self):
        for name, whole in (("src", CAPTURE_A), ("other", CAPTURE_B)):
            swapped = re.sub(r"\b(else|entirely)\b", "changed", whole).replace("either", "neither")
            self.assertNotEqual(swapped, whole)
            for broken in ("", "=== PAGE 1 [text] ===\n", whole[:len(whole) * 2 // 3], whole + "more",
                           swapped, re.sub(r"PAGE 1 \[\w+\]", "PAGE 1 [ocr]", whole),
                           whole + "=== PAGE 9 [text] ===\nmore\n"):
                self.write(f"raw/{name}.txt", broken)
                for args in ((), ("--check",)):
                    code, out = self.check(*args)
                    self.assertEqual(code, 1, out)
                    self.assertRegex(out, rf"(raw/{name}.txt differs|empty capture: raw/{name}.txt)")
            self.write(f"raw/{name}.txt", whole)
        self.assertEqual(self.check("--check")[0], 0)

    def test_spaces_and_control_characters_do_not_count(self):
        self.write("raw/src.txt", CAPTURE_A.replace(" fox ", " \x07 fox\n"))
        self.assertEqual(self.check("--check")[0], 0)

    def test_new_ocr_words_give_a_note(self):
        scan = CAPTURE_A.replace("PAGE 3 [text]", "PAGE 3 [ocr]")
        self.write("raw/src.txt", scan)
        (self.root / "captures.tsv").unlink()
        self.assertEqual(self.check()[0], 0)
        self.write("raw/src.txt", scan.replace("Nothing here", "Nothing hcre"))
        code, out = self.check("--check")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"note: raw/src.txt .* p. 3\. Compare")
        self.write("raw/src.txt", scan.replace("and ends there", "and ends now"))
        self.assertIn("raw/src.txt differs from captures.tsv on p. 2", self.check("--check")[1])

    def test_capture_with_no_recorded_fingerprints(self):
        (self.root / "captures.tsv").unlink()
        self.assertIn("no lines in captures.tsv: src", self.check("--check")[1])

    def check(self, *args):
        return self.run_tool("extract_pdfs.py", *args)

    def test_complete_folder_passes(self):
        self.assertEqual(self.check("--check")[0], 0)

    def test_missing_transcription_is_reported_and_not_replaced(self):
        (self.root / "raw/other.txt").unlink()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("no transcription: raw/other.txt", out)
        self.assertFalse((self.root / "raw/other.txt").exists())

    def test_missing_capture_missing_pdf_and_unlisted_pdf(self):
        (self.root / "raw/src.txt").unlink()
        self.assertEqual(self.check("--check")[0], 1)
        self.write("raw/src.txt", CAPTURE_A)
        self.write("new.PDF", "x")
        self.assertIn("not in sources.tsv: new.PDF", self.check("--check")[1])
        (self.root / "new.PDF").unlink()
        (self.root / "a.pdf").unlink()
        self.assertEqual(self.check("--check")[0], 1)

    def test_web_source_needs_a_capture_and_no_pdf(self):
        rows = (self.root / "sources.tsv").read_text(encoding="utf-8")
        one, two = "https://a.example/1", "http://a.example/2"

        def item(n, url, date="Date: 2026-01-01", mark="web"):
            return f"=== PAGE {n} [{mark}] ===\nURL: {url}\n{date}\n\nSome words\n"

        self.write("sources.tsv", f"{rows}post\t{one} {two}\tP\tweb\n")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("no web capture: raw/post.txt", out)
        marks = self.root / "captures.tsv"
        before = marks.read_text(encoding="utf-8")
        for text, message in (
                (item(1, one), "has 1 page(s) for 2 URL(s)"),
                (item(1, one) + item(2, one), "p. 2 does not start with"),
                (item(1, two) + item(2, one), "p. 1 does not start with"),
                (item(1, one) + item(2, two, date=""), "p. 2 does not start with"),
                (item(1, one) + item(2, two, mark="ocr"), "the mark on p. 2 does not fit 'web'")):
            marks.write_text(before, encoding="utf-8")
            self.write("raw/post.txt", text)
            for args in ((), ("--check",)):
                code, out = self.check(*args)
                self.assertEqual(code, 1, out)
                self.assertIn(message, out)
        marks.write_text(before, encoding="utf-8")
        self.write("raw/post.txt", item(1, one) + item(2, two))
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.check("--check")[0], 0)

    def test_second_column_that_is_not_a_web_address(self):
        rows = (self.root / "sources.tsv").read_text(encoding="utf-8")
        for bad in ("post.pdf", "https://", "https://.", "ftp://a.example/1", "https://a", "https://[a"):
            self.write("sources.tsv", f"{rows}post\t{bad}\tP\tweb\n")
            self.assertIn(f"not a web address: {bad}", self.check("--check")[1])

    def test_mark_that_does_not_fit_the_kind_of_capture(self):
        for name, whole, mark in (("src", CAPTURE_A, "transcribed"), ("other", CAPTURE_B, "ocr")):
            (self.root / "captures.tsv").unlink()
            self.write(f"raw/{name}.txt", re.sub(r"PAGE 1 \[\w+\]", f"PAGE 1 [{mark}]", whole))
            self.assertIn(f"raw/{name}.txt: the mark on p. 1 does not fit", self.check()[1])
            self.write(f"raw/{name}.txt", whole)

    def test_bad_manifest_line(self):
        self.write("sources.tsv", "src\ta.pdf\tA\n")
        self.assertEqual(self.check("--check")[0], 1)


if __name__ == "__main__":
    unittest.main()
