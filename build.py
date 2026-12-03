#!/usr/bin/env python3
"""Build the homepage into _site/.

Inputs:  content/site.toml, content/papers.bib, templates/index.html, static/
Output:  _site/ (static/ copied as-is, plus the generated pages)

Standard library only. Run: python3 build.py
"""

from __future__ import annotations

import datetime
import html
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"

# Fields in papers.bib that drive the page and are not real BibTeX.
CUSTOM_FIELDS = {
    "abbr", "abstract", "arxiv", "bibtex_show", "code", "pdf", "poster",
    "preview", "selected", "slides", "supp", "video", "website",
}
# Marks appended to an author's surname: * equal contribution, † corresponding.
AUTHOR_MARKS = "*†‡§"


class BibError(ValueError):
    pass


# --------------------------------------------------------------------------
# BibTeX
# --------------------------------------------------------------------------

def parse_bibtex(text: str) -> list[dict]:
    """Parse @type{key, field = {value}, ...} entries.

    Handles brace-delimited, quote-delimited and bare values, with nested
    braces. Does not expand @string macros or LaTeX commands.
    """
    entries = []
    pos = 0
    while True:
        at = text.find("@", pos)
        if at < 0:
            break
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,").match(text, at)
        if not m:
            raise BibError(f"malformed entry near: {text[at:at + 40]!r}")
        entry = {"type": m.group(1).lower(), "key": m.group(2), "fields": {}}
        pos = m.end()
        while True:
            pos = _skip_ws(text, pos)
            if pos >= len(text):
                raise BibError(f"entry {entry['key']}: missing closing brace")
            if text[pos] == "}":
                pos += 1
                break
            fm = re.compile(r"([\w-]+)\s*=\s*").match(text, pos)
            if not fm:
                raise BibError(f"entry {entry['key']}: cannot read field near {text[pos:pos + 40]!r}")
            value, pos = _read_value(text, fm.end(), entry["key"])
            entry["fields"][fm.group(1).lower()] = value
            pos = _skip_ws(text, pos)
            if pos < len(text) and text[pos] == ",":
                pos += 1
        entry["raw"] = text[at:pos]
        entries.append(entry)
    return entries


def _skip_ws(text: str, pos: int) -> int:
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def _read_value(text: str, pos: int, key: str) -> tuple[str, int]:
    if pos >= len(text):
        raise BibError(f"entry {key}: field has no value")
    if text[pos] == "{":
        depth, start = 0, pos + 1
        for i in range(pos, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    return _clean(text[start:i]), i + 1
        raise BibError(f"entry {key}: unbalanced braces")
    if text[pos] == '"':
        end = text.find('"', pos + 1)
        if end < 0:
            raise BibError(f"entry {key}: unterminated quote")
        return _clean(text[pos + 1:end]), end + 1
    m = re.compile(r"[^,}\s]+").match(text, pos)
    if not m:
        raise BibError(f"entry {key}: field has no value")
    return m.group(0), m.end()


def _clean(value: str) -> str:
    """Collapse whitespace and drop the braces BibTeX uses to protect case."""
    value = re.sub(r"\s+", " ", value).strip()
    return value.replace("{", "").replace("}", "").replace("--", "–")


def parse_authors(field: str) -> list[dict]:
    """Split 'Last, First and Last, First' into name parts plus trailing marks."""
    authors = []
    for chunk in re.split(r"\s+and\s+", field.strip()):
        if "," in chunk:
            last, first = (p.strip() for p in chunk.split(",", 1))
        else:
            first, _, last = chunk.strip().rpartition(" ")
        marks = ""
        while last and last[-1] in AUTHOR_MARKS:
            marks = last[-1] + marks
            last = last[:-1]
        authors.append({"first": first.strip(), "last": last.strip(), "marks": marks})
    return authors


def public_bibtex(raw: str) -> str:
    """The entry as readers should copy it: no page-only fields, no author marks."""
    lines = []
    for line in raw.strip().splitlines():
        m = re.match(r"\s*([\w-]+)\s*=", line)
        if m and m.group(1).lower() in CUSTOM_FIELDS:
            continue
        if m and m.group(1).lower() == "author":
            line = line.translate({ord(c): None for c in AUTHOR_MARKS})
        lines.append(line.rstrip())
    out = "\n".join(lines)
    # The last remaining field may be left with a trailing comma; that is valid BibTeX.
    return out


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def inline_markdown(text: str) -> str:
    """Escape text, then turn [label](url) into links."""
    out, pos = [], 0
    for m in re.finditer(r"\[([^\]]+)\]\(([^)\s]+)\)", text):
        out.append(esc(text[pos:m.start()]))
        out.append(link(m.group(2), esc(m.group(1))))
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


def link(url: str, inner_html: str, cls: str = "") -> str:
    attrs = f' class="{cls}"' if cls else ""
    if re.match(r"https?://", url) or url.lower().endswith(".pdf"):
        attrs += ' target="_blank" rel="noopener"'
    return f'<a href="{esc(url)}"{attrs}>{inner_html}</a>'


def icon(name: str) -> str:
    return f'<svg class="icon" aria-hidden="true"><use href="#icon-{esc(name)}"></use></svg>'


def asset_url(value: str, folder: str) -> str:
    return value if "://" in value else f"/assets/{folder}/{value}"


def render_authors(authors: list[dict], site: dict, coauthors: dict) -> str:
    parts = []
    for a in authors:
        name = f"{a['first']} {a['last']}".strip()
        marks = f"<sup>{esc(a['marks'])}</sup>" if a["marks"] else ""
        if a["first"] == site["first_name"] and a["last"] == site["last_name"]:
            parts.append(f'<strong class="me">{esc(name)}{marks}</strong>')
        elif name in coauthors:
            parts.append(link(coauthors[name], esc(name)) + marks)
        else:
            parts.append(esc(name) + marks)
    if len(parts) > 1:
        parts[-1] = "and " + parts[-1]
    return ", ".join(parts)


def render_publication(entry: dict, site: dict, coauthors: dict) -> str:
    f = entry["fields"]
    for required in ("title", "author", "year"):
        if required not in f:
            raise BibError(f"entry {entry['key']}: missing '{required}'")

    thumb = ""
    if f.get("preview"):
        src = asset_url(f["preview"], "img/publication_preview")
        check_local(src, entry["key"])
        thumb = f'<img src="{esc(src)}" alt="" loading="lazy">'

    venue = f.get("abbr") or " ".join(x for x in (f.get("booktitle") or f.get("journal"), f["year"]) if x)

    buttons = []
    if f.get("pdf"):
        src = asset_url(f["pdf"], "pdf")
        check_local(src, entry["key"])
        buttons.append(link(src, icon("file") + "Paper", "btn"))
    if f.get("arxiv"):
        buttons.append(link(f"https://arxiv.org/abs/{f['arxiv']}", icon("arxiv") + "arXiv", "btn"))
    if f.get("website"):
        buttons.append(link(f["website"], icon("globe") + "Project Page", "btn"))
    if f.get("code"):
        buttons.append(link(f["code"], icon("github") + "Code", "btn"))
    for field, label in (("supp", "Supp"), ("video", "Video"), ("poster", "Poster"), ("slides", "Slides")):
        if f.get(field):
            buttons.append(link(asset_url(f[field], "pdf"), icon("file") + label, "btn"))
    bib_block = ""
    if f.get("bibtex_show", "").lower() == "true":
        bib_id = f"bib-{esc(entry['key'])}"
        buttons.append(
            f'<button type="button" class="btn" data-bibtex aria-expanded="false" aria-controls="{bib_id}">'
            f'{icon("quote")}BibTeX</button>'
        )
        bib_block = f'<pre class="bibtex" id="{bib_id}" hidden><code>{esc(public_bibtex(entry["raw"]))}</code></pre>'

    return f"""<li class="pub" id="{esc(entry['key'])}">
  <div class="pub-thumb">{thumb}</div>
  <div class="pub-body">
    <div class="pub-title">{esc(f['title'])}</div>
    <div class="pub-authors">{render_authors(parse_authors(f['author']), site, coauthors)}</div>
    <div class="pub-venue">{esc(venue)}</div>
    <div class="pub-links">{''.join(buttons)}</div>
    {bib_block}
  </div>
</li>"""


def render_news(items: list[dict]) -> str:
    rows = []
    for item in sorted(items, key=lambda n: n["date"], reverse=True):
        rows.append(
            f'<li class="news-item"><time class="news-date" datetime="{item["date"].isoformat()}">'
            f'{item["date"].strftime("%b %Y")}</time><span>{inline_markdown(item["text"])}</span></li>'
        )
    return "\n".join(rows)


def render_experience(items: list[dict]) -> str:
    rows = []
    for item in items:
        logo = ""
        if item.get("logo"):
            check_local(item["logo"], item["institution"])
            logo = f'<img src="{esc(item["logo"])}" alt="" loading="lazy">'
        name = esc(item["institution"])
        if item.get("url"):
            name = link(item["url"], name)
        dates = esc(item["start"]) + (f' – {esc(item["end"])}' if item.get("end") else "")
        advisor = f'<div class="exp-advisor">Advisor: {esc(item["advisor"])}</div>' if item.get("advisor") else ""
        rows.append(f"""<li class="exp">
  <div class="exp-logo">{logo}</div>
  <div class="exp-body">
    <div class="exp-head"><h3 class="exp-institution">{name}</h3><span class="exp-date">{dates}</span></div>
    <div class="exp-title">{esc(item["title"])}</div>
    {advisor}
  </div>
</li>""")
    return "\n".join(rows)


def render_links(items: list[dict]) -> str:
    return "\n".join(f'<li>{link(i["url"], icon(i["icon"]) + esc(i["label"]))}</li>' for i in items)


def check_local(url: str, owner: str) -> None:
    """Fail the build when a page references a local file that does not exist."""
    if url.startswith("/") and not (ROOT / "static" / url.lstrip("/")).is_file():
        raise BibError(f"{owner}: file not found: static{url}")


def redirect_page(target: str) -> str:
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0; url={esc(target)}">'
        f'<link rel="canonical" href="{esc(target)}"><title>Redirecting…</title></head>'
        f'<body><p>This page has moved to <a href="{esc(target)}">{esc(target)}</a>.</p></body></html>\n'
    )


def render_json_ld(data: dict) -> str:
    """Schema.org description of the site owner, for search engines."""
    site = data["site"]
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": site["name"],
        "givenName": site["first_name"],
        "familyName": site["last_name"],
        "url": site["url"] + "/",
        "image": site["url"] + site["photo"],
        "email": "mailto:" + site["email"],
        "sameAs": [l["url"] for l in data.get("links", []) if re.match(r"https?://", l["url"])],
    }
    experience = data.get("experience", [])
    if experience:
        person["affiliation"] = {"@type": "CollegeOrUniversity", "name": experience[0]["institution"]}
    # "</" must not appear inside a script element.
    return json.dumps(person, ensure_ascii=False).replace("</", "<\\/")


def render_index(data: dict, entries: list[dict]) -> str:
    site = data["site"]
    coauthors = data.get("coauthors", {})
    values = {
        "name": esc(site["name"]),
        "description": esc(site["description"]),
        "url": esc(site["url"]),
        "email": esc(site["email"]),
        "photo": esc(site["photo"]),
        "og_image": esc(site["url"] + site["photo"]),
        "favicon_emoji": esc(site.get("favicon_emoji", "")),
        "bio": "\n".join(f"<p>{inline_markdown(p)}</p>" for p in data["bio"]["paragraphs"]),
        "links": render_links(data.get("links", [])),
        "news": render_news(data.get("news", [])),
        "publications": "\n".join(render_publication(e, site, coauthors) for e in entries),
        "experience": render_experience(data.get("experience", [])),
        "json_ld": render_json_ld(data),
        "updated": datetime.date.today().strftime("%b %Y"),
    }
    template = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    def substitute(m: re.Match) -> str:
        if m.group(1) not in values:
            raise BibError(f"templates/index.html: unknown placeholder {m.group(0)}")
        return values[m.group(1)]

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", substitute, template)


def build() -> None:
    with open(ROOT / "content" / "site.toml", "rb") as fh:
        data = tomllib.load(fh)
    entries = parse_bibtex((ROOT / "content" / "papers.bib").read_text(encoding="utf-8"))
    check_local(data["site"]["photo"], "site.photo")
    check_local(data["site"]["cv"], "site.cv")

    page = render_index(data, entries)

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "static", OUT)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    # Addresses the previous site served; keep them working.
    redirects = {"publications": "/#publications", "news": "/#news", "cv": data["site"]["cv"]}
    for path, target in redirects.items():
        (OUT / path).mkdir(exist_ok=True)
        (OUT / path / "index.html").write_text(redirect_page(target), encoding="utf-8")

    base = data["site"]["url"]
    (OUT / "robots.txt").write_text(f"User-agent: *\nDisallow:\n\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    pages = ["/"] + [f"/{p.parent.relative_to(ROOT / 'static').as_posix()}/" for p in (ROOT / "static").glob("*/index.html")]
    urls = "".join(f"  <url><loc>{esc(base + p)}</loc></url>\n" for p in pages)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
        encoding="utf-8",
    )
    print(f"Built {len(entries)} publications into {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    try:
        build()
    except (BibError, KeyError, tomllib.TOMLDecodeError) as exc:
        sys.exit(f"Build failed: {exc!r}" if isinstance(exc, KeyError) else f"Build failed: {exc}")
