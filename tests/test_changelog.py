"""tools/changelog_page.py: the web changelog is built from CHANGELOG.md, every bullet, escaped."""
import _harness_env  # noqa: F401
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import changelog_page as cp  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def test_every_bullet_of_the_real_changelog_is_on_the_page():
    md = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    page = cp.render(md)
    assert page.count("<li>") == sum(1 for l in md.splitlines() if l.startswith("- "))
    assert page.count('<section class="entry" id=') == sum(1 for l in md.splitlines() if l.startswith("## "))


def test_markup_and_escaping():
    page = cp.render("## 2026-01-01\n\n- **Bold** `x<y` and [link](https://example.com/a)\n  continued <b>here</b>\n")
    assert "<b>Bold</b>" in page and "<code>x&lt;y</code>" in page
    assert '<a href="https://example.com/a">link</a>' in page
    assert "continued &lt;b&gt;here&lt;/b&gt;" in page


def test_only_https_links_become_links():
    page = cp.render("## d\n\n- [bad](javascript:alert(1))\n")
    assert "href" not in page.split("<ul>")[1].split("</ul>")[0]


def test_each_day_has_an_anchor_the_features_page_can_link_to():
    assert '<section class="entry" id="2026-11-23">' in cp.render("## 2026-11-23\n\n- x\n")


def test_commit_markers_link_only_when_a_repo_is_given():
    md = "## d\n\n- thing (commit 92137cb)\n"
    assert "href" not in cp.render(md).split("<ul>")[1]
    assert '<a href="https://example.com/r/commit/92137cb">92137cb</a>' in cp.render(md, "https://example.com/r")


def test_repo_flag_must_be_https():
    import pytest
    with pytest.raises(SystemExit):
        cp.args(["x.md", "--repo", "javascript:alert(1)"], "CHANGELOG.md")


def test_footer_is_escaped():
    assert "<footer>a &lt;b&gt;</footer>" in cp.render("## d\n\n- x\n", footer="a <b>")


def test_the_intro_line_and_its_commit_link_are_kept():
    md = "## 2026-12-12\n\nA second opinion on finished turns. (commit 9fd37e3)\n\n- **Turn judge.** x\n"
    page = cp.render(md, "https://example.com/r")
    assert '<p class="intro">A second opinion on finished turns. <a href="https://example.com/r/commit/9fd37e3">9fd37e3</a></p>' in page
    assert page.count("<li>") == 1


def test_every_intro_and_commit_marker_of_the_real_changelog_is_on_the_page():
    md = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
    page = cp.render(md, "https://example.com/r")
    import re
    for sha in re.findall(r"\(commit ([0-9a-f]{7,40})\)", md):
        assert f"/commit/{sha}" in page, sha
    assert "Plain-English notes" not in page          # text above the first date is not an entry


def test_only_text_before_the_first_bullet_is_the_intro():
    (_d, intro, items), = cp.parse("## d\n\nIntro.\n\n- a\nstray line after the bullets\n")
    assert intro == "Intro." and items == ["a"]
