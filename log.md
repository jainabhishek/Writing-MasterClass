# Log

Append-only. Newest at the bottom.

## [2026-12-29] schema | Wiki created
- pattern: Karpathy, llm-wiki.md (gist 442a6bf555914893e9891c11519de94f)
- tools: search, dedup, lint, and sync_agents come from ai-agent-wiki; the others are new

## [2026-12-29] ingest | Amanda Gorman Teaches Writing and Performing Poetry
## [2026-12-29] ingest | Amy Tan Teaches Fiction, Memory, and Imagination
## [2026-12-29] ingest | Bob Woodward Teaches Investigative Journalism
## [2026-12-29] ingest | David Baldacci: handwritten outline for The Fix
## [2026-12-29] ingest | David Baldacci: handwritten outline for The Innocent
## [2026-12-29] ingest | Shonda Rhimes: Scandal pilot, early draft (Damage Control)
## [2026-12-29] ingest | Shonda Rhimes: Grey's Anatomy pilot script
## [2026-12-29] ingest | Shonda Rhimes: Scandal pilot, final draft
## [2026-12-29] ingest | Shonda Rhimes: Scandal episode 301 script (It's Handled)
## [2026-12-29] ingest | Shonda Rhimes: Grey's Anatomy story bible
## [2026-12-29] ingest | Shonda Rhimes: Grey's Anatomy original pitch (Surgeons)
## [2026-12-29] ingest | Billy Collins Teaches Reading and Writing Poetry
## [2026-12-29] ingest | Dan Brown Teaches Writing Thrillers
## [2026-12-29] ingest | David Mamet Teaches Dramatic Writing
## [2026-12-29] ingest | R.L. Stine: character cheat sheet for Give Me a K-I-L-L
## [2026-12-29] ingest | James Patterson and Howard Roughan: outline for Honeymoon
## [2026-12-29] ingest | R.L. Stine: I Am Slappy's Evil Twin, original outline
## [2026-12-29] ingest | R.L. Stine: I Am Slappy's Evil Twin, revised outline
## [2026-12-29] ingest | Judy Blume Teaches Writing
## [2026-12-29] ingest | Joy Harjo Teaches Poetic Thinking
## [2026-12-29] ingest | James Patterson Teaches Writing
## [2026-12-29] ingest | Skillen: Labor Day, revised draft
## [2026-12-29] ingest | Skillen: Labor Day, original draft
## [2026-12-29] ingest | Skillen: Labor Day, tracked changes
## [2026-12-29] ingest | Margaret Atwood Teaches Creative Writing
## [2026-12-29] ingest | Malcolm Gladwell Teaches Writing
## [2026-12-29] ingest | N. K. Jemisin Teaches Fantasy and Science Fiction Writing
## [2026-12-29] ingest | Corey Waite Arnold: Near Death (short story)
## [2026-12-29] ingest | Bob Woodward: interview with Barack Obama, July 10, 2010
## [2026-12-29] ingest | Roxane Gay Teaches Writing for Social Change
## [2026-12-29] ingest | R.L. Stine Teaches Writing for Young Audiences
## [2026-12-29] ingest | Shonda Rhimes Teaches Writing for Television
## [2026-12-29] ingest | Salman Rushdie Teaches Storytelling and Writing
## [2026-12-29] ingest | Shonda Rhimes: Scandal alternative opening scenes
## [2026-12-29] ingest | Bob Woodward and Robert Costa: interview with Donald Trump, 2016
## [2026-12-29] ingest | Walter Mosley Teaches Fiction and Storytelling
## [2026-12-29] ingest | David Baldacci Teaches Mystery and Thriller Writing
## [2026-12-29] ingest | David Sedaris Teaches Storytelling and Humor
## [2026-12-29] ingest | Joyce Carol Oates Teaches the Art of the Short Story
- one batch of 39 PDFs; each has a page in wiki/sources/ with the same slug as its capture
- also written: 20 writer pages, 36 concept pages, overview, exercise-catalog, shared-house-text
- the two Baldacci outlines are transcriptions from page images

## [2026-12-29] lint | First full check
- tools/lint.py: 0 problems
- tools/check_citations.py: no wrong page numbers. One quote is not in any capture: the title of a poem that gorman-class-guide prints only as an image (p. 12).
- 24 random claims from concept pages compared by hand with their cited pages: all supported
- error in the sources: the "magic lantern" remark is credited to Gladwell in one guide and to Woodward in another

## [2026-12-29] schema | Rules about speakers, exceptions, and copies
- CLAUDE.md: added "Name the real speaker", "Add nothing", the assumption about chapter quotes with no name, the writer's own exception, the limit of 12 copied words, and the `(p. N, image)` mark
- sources.tsv: a fourth column says how each capture is made
- tools: rewrote check_citations and extract_pdfs; added shared_text and test_tools; pdf2txt now retries OCR and stops if it fails

## [2026-12-29] lint | Review of the whole wiki, round 1
- an independent reviewer compared about 900 claims and found eight blockers: staff text and outsiders' ideas credited to the writer, added causes, missing exceptions, and tools that missed what they said they caught
- every page was then compared with its sources again, for the same kinds of mistake
- several disagreements were not real, and are gone or corrected
- all 37 captures made by the script match a new extraction word for word

## [2026-12-29] schema | One meaning for a page number on a source page
- CLAUDE.md: `(p. N)` on a source page always means that page's own source; also corrected the rule about chapter quotes, which said that the signed ones always name the teacher
- captures.tsv is new: it held the number of pages and words in each capture (round 3 replaced this)
- check_citations: a named source is the only one that counts, and a page number that it cannot read is a problem

## [2026-12-29] lint | Review of the whole wiki, round 2
- a second reviewer compared about 700 claims and found two blockers: the rule about chapter quotes, and a gap in check_citations. No quote was invented or credited to the wrong person.
- 52 page numbers on source pages now name the other source that they mean
- six paraphrases were a little simpler than their pages, and are corrected

## [2026-12-29] schema | Strict page numbers, and a fingerprint for each page
- check_citations: only the forms in CLAUDE.md count as page numbers; any other form is a problem. Before, the tool looked for known bad forms, and each review found another one.
- check_citations: a quotation needs enough words outside square brackets to look up
- captures.tsv: a fingerprint of the words on each page, so that extract_pdfs finds one changed word. OCR pages get a note, because OCR varies between runs.

## [2026-12-29] lint | Review of the whole wiki, round 3
- a third reviewer compared about 850 claims. It found no invented quote, no false number, and no false disagreement; its three blockers were in the tools
- 28 sentences credited a writer with text that MasterClass staff wrote; they now credit the writer's guide or workbook
- two sentences about the evil twin in Stine's first outline now say when the twin is revealed

## [2026-12-29] schema | Numbers in brackets, whole words, and unknown options
- check_citations: "(5)", "[5]", "(page 5)", and "([[src]], 5)" are now problems. The entry "Strict page numbers" says that any other form is a problem, but the tool missed these. It still only counts "page 5" outside a bracket.
- check_citations: each citation in brackets needs its own page number; another citation of the same source is no excuse
- check_citations: a quotation must start and end at a whole word of the source, so "able to write" no longer matches "unable to write"
- every tool refuses an unknown option before it writes a file

## [2026-12-29] lint | Review of the whole wiki, round 4
- a fourth reviewer found no invented quote, no false number, no wrong page number, and no false disagreement. Its three blockers were in check_citations.
- 19 sentences presented advice in a guide as the writer's own habit; they now say who gives the advice
- the publishing page now has the exception that Gay's guide allows for self-publishing

## [2026-12-29] schema | Web pages can be sources
- sources.tsv: a source can now be `web`, with URLs in place of a PDF; extract_pdfs reports a missing web capture
- CLAUDE.md: how to capture a web page, and what a page number means there

## [2026-12-29] ingest | First, Make Me Care
## [2026-12-29] ingest | Four posts on writing
- an essay by Gwern, and four posts by Dwarkesh Patel; replies by other people were left out
- new concept page: finding-your-point. No page taught a nonfiction writer to find the claim and put it first.
- also changed: openings, titles, drafting-and-revision, self-doubt-and-writers-block, overview, exercise-catalog

## [2026-12-30] lint | Review of the two web sources
- a reviewer compared both captures with the live pages, and found no difference in the words. The verdict was "not yet": three blockers.
- CLAUDE.md still said that every source is a PDF, and that only two captures need a backup. It now covers web sources.
- finding-your-point: removed a disagreement about openings that Gladwell's guide does not support. Two remarks by Patel are no longer presented as Patel's methods.
- the entry "Four posts on writing" says that no page taught a nonfiction writer to find the claim first. That was too strong: the Woodward and Gladwell guides teach parts of it, and no concept page joined them.

## [2026-12-30] schema | Checks for web captures
- extract_pdfs: the mark on each page must fit the kind of capture. A web capture needs one page for each URL, with its URL and date. Both web captures were changed: one got its URL line, and one got a note about an image.
- dedup: a source_url can hold several URLs, and one shared URL is enough for a match
