"""The README is the whole documentation, on one page: every link leads to
a section (GitHub's anchor rules) or a file that exists, no two sections
share a name, and every section is in the table of contents."""
import os
import re
import unicodedata

ROOT = os.path.join(os.path.dirname(__file__), "..")
README = os.path.join(ROOT, "README.md")


def slug(heading):
    s = heading.strip().lower().replace("`", "")
    s = "".join(c for c in s if c in " -_" or unicodedata.category(c)[0] in "LN")
    return s.replace(" ", "-")


def _text():
    text = open(README, encoding="utf-8").read()
    return re.sub(r"```.*?```", "", text, flags=re.S)


def _headings():
    return [(len(m.group(1)), m.group(2))
            for m in re.finditer(r"^(#{1,6}) (.+)$", _text(), flags=re.M)]


def test_links_lead_somewhere():
    anchors = {slug(h) for _, h in _headings()}
    for target in re.findall(r"\]\(([^)\s]+)\)", _text()):
        if re.match(r"[a-z]+://", target):
            continue
        path, _, anchor = target.partition("#")
        if path:
            assert os.path.exists(os.path.join(ROOT, path)), target
        if anchor:
            assert anchor in anchors, target


def test_section_names_are_unique():
    slugs = [slug(h) for _, h in _headings()]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    assert not dupes, dupes


def test_every_section_is_in_the_table_of_contents():
    text = _text()
    toc = text.split("## Table des matières", 1)[1].split("\n---", 1)[0]
    listed = set(re.findall(r"\]\(#([^)]+)\)", toc))
    for level, h in _headings():
        if level in (2, 3) and h != "Table des matières":
            assert slug(h) in listed, h
