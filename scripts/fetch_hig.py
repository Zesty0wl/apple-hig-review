#!/usr/bin/env python3
"""Fetch Apple's Human Interface Guidelines and convert each page to Markdown.

The HIG is published as DocC render JSON on developer.apple.com. This walks it
from the root page, converts every page (including the content of every tab,
such as the per-platform sections) to Markdown, and writes INDEX.md plus a
machine-readable manifest.json for the review agents.

Usage:
    python3 fetch_hig.py --out DIR [--max-age-days 30] [--delay 0.3] [--force]

The guidelines are (c) Apple Inc. This script downloads them to the user's
own machine for reference while reviewing their own app; the content is never
bundled with or redistributed by this project.

Standard library only. Fetches only from developer.apple.com and only parses
the JSON it fetches (nothing downloaded is executed or imported).
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import deque

HOST = "https://developer.apple.com"
DATA_ROOT = HOST + "/tutorials/data"
ROOT_PATH = "/design/human-interface-guidelines"
HIG_PREFIX = "doc://com.apple.HIG/design/Human-Interface-Guidelines/"
USER_AGENT = "apple-hig-review/1.0 (+https://github.com/Zesty0wl/apple-hig-review)"

SECTION_ORDER = ["Getting started", "Foundations", "Patterns", "Components",
                 "Inputs", "Technologies"]


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------

def fetch_json(url, retries=5):
    if not url.startswith(HOST + "/"):
        raise ValueError("refusing to fetch non-developer.apple.com URL: " + url)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                json.JSONDecodeError) as e:
            last = e
        time.sleep(1.5 * (2 ** attempt))
    raise last


def page_json_url(path):
    return DATA_ROOT + path + ".json"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def slug_from_path(path):
    """'/design/human-interface-guidelines/tab-bars' -> 'tab-bars'."""
    p = path.split("#")[0].rstrip("/")
    if p.lower() == ROOT_PATH:
        return "human-interface-guidelines"
    rest = p[len(ROOT_PATH) + 1:] if p.lower().startswith(ROOT_PATH + "/") else p.strip("/")
    return rest.replace("/", "-")


def is_hig_ref(ref):
    url = (ref or {}).get("url", "")
    return (ref or {}).get("type") == "topic" and url.lower().startswith(ROOT_PATH + "/")


def esc_cell(s):
    return s.replace("|", "\\|").replace("\n", "<br>")


def indent(text, prefix):
    return "\n".join((prefix + line) if line.strip() else line
                     for line in text.split("\n"))


# --------------------------------------------------------------------------
# DocC -> Markdown
# --------------------------------------------------------------------------

class Converter:
    def __init__(self, page):
        self.page = page
        self.refs = page.get("references", {})
        self.unknown = set()

    # ---- links ----------------------------------------------------------
    def ref_target(self, ident):
        ref = self.refs.get(ident)
        if not ref:
            return None, None
        title = ref.get("title") or ident
        url = ref.get("url")
        if is_hig_ref(ref):
            frag = ""
            if "#" in url:
                frag = "#" + url.split("#", 1)[1]
            return title, slug_from_path(url) + ".md" + frag
        if url:
            if url.startswith("/"):
                url = HOST + url
            return title, url
        return title, None

    # ---- inline ---------------------------------------------------------
    def inline(self, nodes):
        return "".join(self.inline_node(n) for n in nodes or [])

    def inline_node(self, n):
        t = n.get("type")
        if t == "text":
            return n.get("text", "")
        if t == "emphasis":
            inner = self.inline(n.get("inlineContent"))
            return "*" + inner + "*" if inner.strip() else inner
        if t == "strong":
            inner = self.inline(n.get("inlineContent"))
            return "**" + inner + "**" if inner.strip() else inner
        if t == "newTerm":
            return "*" + self.inline(n.get("inlineContent")) + "*"
        if t == "inlineHead":
            return "**" + self.inline(n.get("inlineContent")) + "**"
        if t == "strikethrough":
            return "~~" + self.inline(n.get("inlineContent")) + "~~"
        if t in ("superscript", "subscript"):
            return self.inline(n.get("inlineContent"))
        if t == "codeVoice":
            code = n.get("code", "")
            return "``" + code + "``" if "`" in code else "`" + code + "`"
        if t == "reference":
            ident = n.get("identifier", "")
            title, target = self.ref_target(ident)
            if n.get("overridingTitleInlineContent"):
                title = self.inline(n["overridingTitleInlineContent"])
            elif n.get("overridingTitle"):
                title = n["overridingTitle"]
            if title is None:
                title = ident
            if target and n.get("isActive", True):
                return "[" + title + "](" + target + ")"
            return title
        if t == "link":
            title = n.get("title") or n.get("destination", "")
            dest = n.get("destination", "")
            return "[" + title + "](" + dest + ")" if dest else title
        if t == "image":
            return self.media(n, "Image")
        if t == "video":
            return self.media(n, "Video")
        self.unknown.add("inline:" + str(t))
        if "inlineContent" in n:
            return self.inline(n["inlineContent"])
        return n.get("text", "")

    def media(self, n, kind):
        ref = self.refs.get(n.get("identifier", ""), {})
        alt = (ref.get("alt") or "").strip()
        caption = ""
        md = n.get("metadata") or {}
        if md.get("abstract"):
            caption = self.inline(md["abstract"]).strip()
        label = alt or caption
        if alt and caption and caption not in alt:
            label = alt + " (" + caption + ")"
        return "[" + kind + (": " + label if label else "") + "]"

    # ---- blocks ---------------------------------------------------------
    def blocks(self, nodes):
        out = []
        for n in nodes or []:
            s = self.block(n)
            if s is not None and s.strip():
                out.append(s.rstrip())
        return "\n\n".join(out)

    def block(self, n):
        t = n.get("type")
        if t == "heading":
            lvl = max(2, min(6, int(n.get("level", 2))))
            return "#" * lvl + " " + n.get("text", "")
        if t == "paragraph":
            return self.inline(n.get("inlineContent"))
        if t == "unorderedList":
            return self.list_block(n, ordered=False)
        if t == "orderedList":
            return self.list_block(n, ordered=True)
        if t == "aside":
            return self.aside(n)
        if t == "table":
            return self.table(n)
        if t == "row":
            parts = [self.blocks(c.get("content")) for c in n.get("columns", [])]
            return "\n\n".join(p for p in parts if p.strip())
        if t == "tabNavigator":
            parts = []
            for tab in n.get("tabs", []):
                body = self.blocks(tab.get("content"))
                parts.append("**Tab: " + tab.get("title", "") + "**\n\n" + body)
            return "\n\n".join(parts)
        if t == "links":
            return self.links_block(n.get("items", []))
        if t == "image":
            return self.media(n, "Image")
        if t == "video":
            return self.media(n, "Video")
        if t == "codeListing":
            return "```" + (n.get("syntax") or "") + "\n" + "\n".join(n.get("code", [])) + "\n```"
        if t == "termList":
            items = []
            for it in n.get("items", []):
                term = self.inline((it.get("term") or {}).get("inlineContent"))
                defn = self.blocks((it.get("definition") or {}).get("content"))
                items.append("**" + term + "**\n\n" + indent(defn, "  "))
            return "\n\n".join(items)
        if t == "small":
            return self.inline(n.get("inlineContent"))
        if t == "thematicBreak":
            return "---"
        self.unknown.add("block:" + str(t))
        if "content" in n:
            return self.blocks(n["content"])
        if "inlineContent" in n:
            return self.inline(n["inlineContent"])
        return None

    def list_block(self, n, ordered):
        lines = []
        num = int(n.get("start", 1)) if ordered else 0
        for it in n.get("items", []):
            body = self.blocks(it.get("content")).strip() or ""
            marker = (str(num) + ". ") if ordered else "- "
            pad = " " * len(marker)
            first, _, rest = body.partition("\n")
            item = marker + first
            if rest:
                item += "\n" + indent(rest, pad)
            lines.append(item)
            num += 1
        return "\n".join(lines)

    def aside(self, n):
        name = n.get("name") or (n.get("style") or "note").capitalize()
        body = self.blocks(n.get("content")).strip()
        text = "**" + name + ":** " + body
        return "\n".join("> " + line if line else ">" for line in text.split("\n"))

    def table(self, n):
        rows = []
        for r in n.get("rows", []):
            rows.append([esc_cell(self.blocks(cell).replace("\n\n", "<br>"))
                         for cell in r])
        if not rows:
            return ""
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        header = n.get("header")
        if header in ("row", "both"):
            head, body = rows[0], rows[1:]
        else:
            head, body = [""] * width, rows
        if header in ("column", "both"):
            body = [["**" + r[0] + "**" if r[0] else ""] + r[1:] for r in body]
        out = ["| " + " | ".join(head) + " |",
               "|" + "|".join([" --- "] * width) + "|"]
        out += ["| " + " | ".join(r) + " |" for r in body]
        return "\n".join(out)

    def links_block(self, idents):
        lines = []
        for ident in idents:
            ref = self.refs.get(ident, {})
            title, target = self.ref_target(ident)
            title = title or ident
            abstract = self.inline(ref.get("abstract")).strip()
            item = "- " + ("[" + title + "](" + target + ")" if target else title)
            if abstract:
                item += " — " + abstract
            lines.append(item)
        return "\n".join(lines)


# --------------------------------------------------------------------------
# Page assembly
# --------------------------------------------------------------------------

def collect_child_paths(page):
    """Every HIG page this page points to via topicSections, links blocks,
    or references (in document order where possible)."""
    refs = page.get("references", {})
    idents = []
    for ts in page.get("topicSections", []) or []:
        idents += ts.get("identifiers", [])

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "links":
                idents.extend(node.get("items", []))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(page.get("primaryContentSections", []))
    idents += [k for k in refs if k.startswith(HIG_PREFIX)]
    paths = []
    for ident in idents:
        ref = refs.get(ident)
        if is_hig_ref(ref):
            p = ref["url"].split("#")[0].rstrip("/")
            if p not in paths:
                paths.append(p)
    return paths


def section_of(page, slug, title):
    for path in (page.get("hierarchy") or {}).get("paths", []):
        hig = [p for p in path if p.lower().startswith(HIG_PREFIX.lower())]
        if hig:
            ref = page.get("references", {}).get(hig[0])
            if ref and ref.get("title"):
                return ref["title"]
            return hig[0].rsplit("/", 1)[-1].replace("-", " ").capitalize()
    if slug == "human-interface-guidelines":
        return "Overview"
    return title  # a top-level section page


def page_to_markdown(page, path):
    conv = Converter(page)
    md = page.get("metadata", {})
    title = md.get("title") or slug_from_path(path)
    abstract = conv.inline(page.get("abstract")).strip()
    parts = ["# " + title,
             "Source: " + HOST + path]
    meta = md.get("customMetadata") or {}
    if meta.get("supported-platforms"):
        parts[-1] += "  \nPlatforms: " + meta["supported-platforms"]
    if meta.get("alert-text"):
        parts[-1] += "  \nUpdate note (" + meta.get("alert-date", "") + "): " + meta["alert-text"]
    if abstract:
        parts.append("> " + abstract)
    linked = set()

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "links":
                linked.update(node.get("items", []))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(page.get("primaryContentSections", []))

    for sec in page.get("primaryContentSections", []) or []:
        body = conv.blocks(sec.get("content"))
        if body.strip():
            parts.append(body)

    for ts in page.get("topicSections", []) or []:
        ids = [i for i in ts.get("identifiers", []) if i not in linked]
        if ids:
            parts.append("## " + (ts.get("title") or "Topics") + "\n\n" + conv.links_block(ids))
    for ss in page.get("seeAlsoSections", []) or []:
        ids = ss.get("identifiers", [])
        if ids:
            parts.append("## " + (ss.get("title") or "See also") + "\n\n" + conv.links_block(ids))

    text = "\n\n".join(parts)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return title, abstract, text, conv.unknown


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.expanduser("~/.cache/apple-hig-review/hig"))
    ap.add_argument("--delay", type=float, default=0.3)
    ap.add_argument("--max-age-days", type=float, default=30,
                    help="skip the download if the cached copy is newer than this")
    ap.add_argument("--force", action="store_true", help="download even if the cache is fresh")
    args = ap.parse_args()
    out = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(out, exist_ok=True)

    manifest_path = os.path.join(out, "manifest.json")
    if not args.force and os.path.exists(manifest_path):
        try:
            with open(manifest_path, encoding="utf-8") as f:
                cached = json.load(f)
            age_days = (time.time() - cached.get("fetched_at", 0)) / 86400
            if age_days < args.max_age_days and cached.get("pages"):
                print("HIG cache is fresh (%d pages, %.1f days old): %s" % (len(cached["pages"]), age_days, out))
                return 0
        except (OSError, ValueError):
            pass

    queue = deque([ROOT_PATH])
    seen = {ROOT_PATH.lower()}
    pages = []      # (slug, title, abstract, section, order)
    failed = []
    unknown_all = set()
    order = 0

    while queue:
        path = queue.popleft()
        url = page_json_url(path)
        try:
            page = fetch_json(url)
        except Exception as e:  # noqa: BLE001 - report and continue
            failed.append((path, repr(e)))
            print("FAILED", path, e, file=sys.stderr)
            time.sleep(args.delay)
            continue
        slug = slug_from_path(path)
        title, abstract, text, unknown = page_to_markdown(page, path)
        unknown_all |= unknown
        with open(os.path.join(out, slug + ".md"), "w", encoding="utf-8") as f:
            f.write(text)
        meta = (page.get("metadata") or {}).get("customMetadata") or {}
        pages.append((slug, title, abstract, section_of(page, slug, title), order,
                      meta.get("supported-platforms", "")))
        order += 1
        print("ok %4d %s" % (order, slug))
        for child in collect_child_paths(page):
            if child.lower() not in seen:
                seen.add(child.lower())
                queue.append(child)
        time.sleep(args.delay)

    # INDEX.md
    groups = {}
    for p in pages:
        groups.setdefault(p[3], []).append(p)
    names = [s for s in ["Overview"] + SECTION_ORDER if s in groups]
    names += sorted(s for s in groups if s not in names)
    lines = ["# Apple Human Interface Guidelines: index", "",
             "%d pages, fetched from %s%s. See README.md." % (len(pages), HOST, ROOT_PATH), ""]
    for s in names:
        lines += ["## " + s, "", "| Page | Slug | Abstract |", "| --- | --- | --- |"]
        for slug, title, abstract, _, _, _ in sorted(groups[s], key=lambda p: (p[0] != slugify_title(s), p[1].lower())):
            lines.append("| [%s](%s.md) | `%s` | %s |" % (esc_cell(title), slug, slug, esc_cell(abstract)))
        lines.append("")
    if failed:
        lines += ["## Failed to fetch", ""] + ["- `%s`: %s" % f for f in failed] + [""]
    with open(os.path.join(out, "INDEX.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    manifest = {
        "source": HOST + ROOT_PATH,
        "fetched_at": time.time(),
        "copyright": "Apple Inc. Downloaded for local reference only; do not redistribute.",
        "pages": [{"slug": p[0], "title": p[1], "abstract": p[2], "section": p[3],
                   "platforms": p[5], "file": p[0] + ".md"} for p in pages],
        "failed": [f[0] for f in failed],
    }
    if pages:
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=1)

    print("\npages: %d, failed: %d" % (len(pages), len(failed)))
    if unknown_all:
        print("unhandled node types (fell back to plain text):", sorted(unknown_all))
    return 1 if failed else 0


def slugify_title(s):
    return s.lower().replace(" ", "-")


if __name__ == "__main__":
    sys.exit(main())
