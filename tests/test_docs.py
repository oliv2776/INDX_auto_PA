"""The README is the whole documentation, on one page, in French
(README.md) and in English (README.en.md): every link leads to a section
(GitHub's anchor rules) or a file that exists, no two sections share a
name, every section is in the table of contents, and both have the same
chapters."""
import os
import re
import unicodedata

ROOT = os.path.join(os.path.dirname(__file__), "..")
import pytest

DOCS = [("README.md", "Table des matières"), ("README.en.md", "Table of contents")]


def slug(heading):
    s = heading.strip().lower().replace("`", "")
    s = "".join(c for c in s if c in " -_" or unicodedata.category(c)[0] in "LN")
    return s.replace(" ", "-")


def _text(name):
    text = open(os.path.join(ROOT, name), encoding="utf-8").read()
    return re.sub(r"```.*?```", "", text, flags=re.S)


def _headings(name):
    return [(len(m.group(1)), m.group(2))
            for m in re.finditer(r"^(#{1,6}) (.+)$", _text(name), flags=re.M)]


@pytest.mark.parametrize("name,toc", DOCS)
def test_links_lead_somewhere(name, toc):
    anchors = {slug(h) for _, h in _headings(name)}
    for target in re.findall(r"\]\(([^)\s]+)\)", _text(name)):
        if re.match(r"[a-z]+://", target):
            continue
        path, _, anchor = target.partition("#")
        if path:
            assert os.path.exists(os.path.join(ROOT, path)), target
        if anchor:
            assert anchor in anchors, target


@pytest.mark.parametrize("name,toc", DOCS)
def test_section_names_are_unique(name, toc):
    slugs = [slug(h) for _, h in _headings(name)]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    assert not dupes, dupes


@pytest.mark.parametrize("name,toc", DOCS)
def test_every_section_is_in_the_table_of_contents(name, toc):
    text = _text(name)
    part = text.split("## " + toc, 1)[1].split("\n---", 1)[0]
    listed = set(re.findall(r"\]\(#([^)]+)\)", part))
    for level, h in _headings(name):
        if level in (2, 3) and h != toc:
            assert slug(h) in listed, (name, h)


def test_both_languages_have_the_same_chapters():
    fr = [lvl for lvl, _ in _headings("README.md")]
    en = [lvl for lvl, _ in _headings("README.en.md")]
    assert fr == en, (len(fr), len(en))
