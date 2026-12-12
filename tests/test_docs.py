"""Every relative link of the documentation leads to a file that exists,
and every #anchor to a heading of that file (GitHub's anchor rules)."""
import os
import re
import unicodedata

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
DOCS = ["README.md"] + ["docs/" + f for f in sorted(os.listdir(os.path.join(ROOT, "docs")))
                        if f.endswith(".md")]
LINK = re.compile(r"\]\(([^)\s]+)\)")


def slug(heading):
    s = heading.strip().lower().replace("`", "")
    s = "".join(c for c in s if c in " -_" or unicodedata.category(c)[0] in "LN")
    return s.replace(" ", "-")


def anchors(path):
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return {slug(m.group(1)) for m in re.finditer(r"^#{1,6} (.+)$", text, flags=re.M)}


@pytest.mark.parametrize("doc", DOCS)
def test_links(doc):
    base = os.path.dirname(os.path.join(ROOT, doc))
    text = open(os.path.join(ROOT, doc), encoding="utf-8").read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for target in LINK.findall(text):
        if re.match(r"[a-z]+://", target):
            continue
        path, _, anchor = target.partition("#")
        full = os.path.normpath(os.path.join(base, path)) if path else os.path.join(ROOT, doc)
        assert os.path.exists(full), (doc, target)
        if anchor:
            assert anchor in anchors(full), (doc, target, sorted(anchors(full)))


def test_every_chapter_is_in_the_summary():
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    for d in DOCS[1:]:
        assert "(" + d + ")" in readme, d
