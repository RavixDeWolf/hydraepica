#!/usr/bin/env python3
"""features_page.py [FEATURES.md] [out.html] - the web feature list, built from FEATURES.md so the two never drift.

FEATURES.md uses '## group' headings and '- **name** (YYYY-MM-DD...): text' bullets. Each date links to that day
in the web changelog. Inline markup and escaping are the changelog page's."""
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from changelog_page import CSS, args, inline, links, parse  # noqa: E402

DATE = re.compile(r"\((\d{4}-\d{2}-\d{2})")


def item(text, repo=""):
    """The bullet with every date turned into a link to its changelog entry."""
    return DATE.sub(lambda m: f'(<a class="d" href="../changelog/#{m.group(1)}">{m.group(1)}</a>', inline(text, repo))


def code(repo):
    return f' The code is on <a href="{html.escape(repo)}">GitHub</a>.' if repo else ""


def render(md, repo="", footer=""):
    groups = [(g, items) for g, _intro, items in parse(md)]
    body = "\n".join(f'<section class="entry"><h2>{html.escape(g)}</h2><ul>'
                     + "".join(f"<li>{item(b, repo)}</li>" for b in items) + "</ul></section>" for g, items in groups)
    n = sum(len(i) for _, i in groups)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HydraEpica features</title>
<meta name="description" content="Everything HydraEpica does, grouped by what you'd use it for.">
<style>{CSS}
.entry h2{{color:var(--acc)}} a.d{{color:var(--acc2);text-decoration:none;font-size:.9em}}</style>
</head>
<body>
<div class="wrap">
<header style="padding:56px 0 8px">
  <p><a href="../">&larr; HydraEpica</a></p>
  <h1>Features</h1>
  <p class="lede">All {n} things it does, grouped by what you'd use them for. Each date links to its entry in the
  <a href="../changelog/">changelog</a>.{code(repo)}</p>
</header>
{body}
<footer>{html.escape(footer)}</footer>
</div>
</body>
</html>
"""


def main(argv=None):
    a = args(sys.argv[1:] if argv is None else argv, "FEATURES.md")
    with open(a.src, encoding="utf-8") as f:
        page = render(f.read(), a.repo.rstrip("/"), a.footer)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(page)
    else:
        sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
