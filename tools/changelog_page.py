#!/usr/bin/env python3
"""changelog_page.py [CHANGELOG.md] [out.html] - the web changelog, built from CHANGELOG.md so the two never drift.

Understands the small subset CHANGELOG.md uses: '## date' headings, an optional intro paragraph, '- ' bullets (continued on indented lines),
**bold**, `code`, [text](https://...) links and "(commit abc1234)", which links to the commit when --repo is given.
Everything else is escaped. Names and addresses of your install come from the flags, never from this file:
  changelog_page.py CHANGELOG.md out.html --repo https://github.com/you/repo --footer "A project by you."
"""
import argparse
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = r"""
:root{--bg:#0d1117;--panel:#151b23;--line:#2a3340;--ink:#e6edf3;--dim:#9aa7b4;--acc:#5ec4b6;--acc2:#e0a85a}
@media (prefers-color-scheme: light){:root:not([data-theme="dark"]){--bg:#f7f8fa;--panel:#fff;--line:#dde2e8;--ink:#141a21;--dim:#55606c;--acc:#14877a;--acc2:#a8661a}}
*{box-sizing:border-box}
html{scrollbar-color:var(--line) var(--bg);scrollbar-width:thin}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-track{background:var(--bg)}::-webkit-scrollbar-thumb{background:var(--line);border-radius:5px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:880px;margin:0 auto;padding:0 16px}
h1{font-size:clamp(2rem,6vw,2.8rem);margin:0;letter-spacing:-.02em}
.lede{font-size:1.1rem;color:var(--dim);max-width:640px}
code{font:.9em ui-monospace,Menlo,monospace;color:var(--acc2);overflow-wrap:anywhere}
a{color:var(--acc)}
.entry h2{margin:40px 0 10px;font-size:1.1rem;color:var(--acc2)}
.entry .intro{margin:0 0 8px;color:var(--ink)}
.entry ul{margin:0;padding-left:1.2rem}.entry li{margin:.55rem 0;color:var(--dim)}.entry li b{color:var(--ink)}
footer{margin:64px 0 40px;color:var(--dim);font-size:.9rem;border-top:1px solid var(--line);padding-top:20px}
"""


def inline(text, repo=""):
    t = html.escape(text, quote=False)
    if repo:
        t = re.sub(r"\(commit ([0-9a-f]{7,40})\)", lambda m: f'<a href="{html.escape(repo)}/commit/{m.group(1)}">{m.group(1)}</a>', t)
    t = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def parse(md):
    """-> [(date, intro, [bullet text, ...])], in file order. The intro is the plain text between a date heading and
    its first bullet (often where the entry's "(commit SHA)" sits)."""
    out, cur = [], None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = [line[3:].strip(), "", []]
            out.append(cur)
        elif cur is None or not line.strip():
            continue
        elif line.startswith("- "):
            cur[2].append(line[2:].strip())
        elif line.startswith("  ") and cur[2]:
            cur[2][-1] += " " + line.strip()
        elif not cur[2]:
            cur[1] = (cur[1] + " " + line.strip()).strip()
    return [tuple(e) for e in out]


def links(repo):
    return f' Each links to its commit on <a href="{html.escape(repo)}">GitHub</a>.' if repo else ""


def render(md, repo="", footer=""):
    body = "\n".join(f'<section class="entry" id="{html.escape(d)}"><h2>{html.escape(d)}</h2>'
                     + (f'<p class="intro">{inline(intro, repo)}</p>' if intro else "") + "<ul>"
                     + "".join(f"<li>{inline(b, repo)}</li>" for b in items) + "</ul></section>" for d, intro, items in parse(md))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HydraEpica changelog</title>
<meta name="description" content="Every HydraEpica update in plain English, newest first.">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header style="padding:56px 0 8px">
  <p><a href="../">&larr; HydraEpica</a></p>
  <h1>Changelog</h1>
  <p class="lede">Every update in plain English, newest first.{links(repo)}</p>
</header>
{body}
<footer>{html.escape(footer)}</footer>
</div>
</body>
</html>
"""


def args(argv, default_src):
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default=os.path.join(HERE, default_src))
    ap.add_argument("out", nargs="?")
    ap.add_argument("--repo", default="", help="https URL of the public repo; commit markers link there")
    ap.add_argument("--footer", default="", help="plain text for the page footer")
    a = ap.parse_args(argv)
    if a.repo and not a.repo.startswith("https://"):
        ap.error("--repo must be an https URL")
    return a


def main(argv=None):
    a = args(sys.argv[1:] if argv is None else argv, "CHANGELOG.md")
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
