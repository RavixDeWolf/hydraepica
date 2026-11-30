"""tools/features_page.py: the web feature list is built from FEATURES.md; dates link to real changelog days."""
import _harness_env  # noqa: F401
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import features_page as fp  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MD = open(os.path.join(ROOT, "FEATURES.md"), encoding="utf-8").read()


def test_every_feature_and_group_of_the_real_file_is_on_the_page():
    page = fp.render(MD)
    assert page.count("<li>") == sum(1 for l in MD.splitlines() if l.startswith("- "))
    assert page.count('<section class="entry">') == sum(1 for l in MD.splitlines() if l.startswith("## "))
    assert f"All {page.count('<li>')} things" in page


def test_every_feature_date_is_a_day_in_the_changelog():
    days = set(re.findall(r"^## (\S+)", open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read(), re.M))
    linked = set(re.findall(r'href="\.\./changelog/#([^"]+)"', fp.render(MD)))
    assert linked and linked <= days, linked - days


def test_dates_become_links_and_markup_is_escaped():
    page = fp.render("## g\n\n- **A** (2026-11-15, off): `x<y`\n")
    assert '(<a class="d" href="../changelog/#2026-11-15">2026-11-15</a>, off)' in page
    assert "<code>x&lt;y</code>" in page
