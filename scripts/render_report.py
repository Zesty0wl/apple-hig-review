#!/usr/bin/env python3
"""Render hig-review/findings.json as REPORT.md.

Usage:
    python3 render_report.py REVIEW_DIR

Reads REVIEW_DIR/findings.json, plus REVIEW_DIR/summary.md (the overview the
orchestrator writes) and REVIEW_DIR/FIXES.md (what the patch contains) when
they exist, and writes REVIEW_DIR/REPORT.md. Standard library only.
"""

import json
import os
import sys
import time

HIG_URL = "https://developer.apple.com/design/human-interface-guidelines/"
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}
SEV_LABEL = {"high": "High", "medium": "Medium", "low": "Low"}
AREA_ORDER = ["accessibility", "typography-color", "layout-navigation", "controls-input",
              "feedback-flows", "motion-performance", "platform-features"]


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def where_text(f):
    parts = []
    for w in f.get("where") or []:
        if w.get("file"):
            parts.append("`%s:%s`" % (w["file"], w["line"]) if w.get("line") else "`%s`" % w["file"])
    return ", ".join(parts)


def render(d, summary, fixes):
    findings = [f for f in d.get("findings", []) if f.get("verdict", "kept") != "dropped"]
    findings.sort(key=lambda f: (SEV_ORDER.get(f.get("severity"), 3),
                                 AREA_ORDER.index(f["area"]) if f.get("area") in AREA_ORDER else 99,
                                 f.get("id", "")))
    areas = d.get("areas", {})
    out = ["# HIG review: %s" % d.get("project", "app"), ""]
    meta = ["Reviewed %s" % time.strftime("%-d %B %Y")]
    if d.get("platforms"):
        meta.append("platforms: %s" % ", ".join(d["platforms"]))
    if d.get("hig_fetched"):
        meta.append("HIG as of %s" % d["hig_fetched"])
    out += [" · ".join(meta), ""]

    if summary:
        out += ["## Summary", "", summary, ""]

    # At a glance
    out += ["## At a glance", "", "| Area | High | Medium | Low |", "| --- | ---: | ---: | ---: |"]
    keys = [a for a in AREA_ORDER if a in areas] + sorted(a for a in areas if a not in AREA_ORDER)
    keys += sorted({f["area"] for f in findings if f.get("area") and f["area"] not in keys})
    totals = [0, 0, 0]
    for a in keys:
        counts = [sum(1 for f in findings if f.get("area") == a and f.get("severity") == s) for s in ("high", "medium", "low")]
        totals = [t + c for t, c in zip(totals, counts)]
        title = (areas.get(a) or {}).get("title", a)
        out.append("| %s | %d | %d | %d |" % (title, *counts))
    out.append("| **Total** | **%d** | **%d** | **%d** |" % tuple(totals))
    patched = sum(1 for f in findings if f.get("in_patch"))
    design = [f for f in findings if f.get("fix_type") == "design-call"]
    out += ["", "%d findings. %d are fixed in `fixes.patch`; %d are design calls for you." % (len(findings), patched, len(design)), ""]

    if fixes:
        out += ["## Recommended code fixes", "", fixes, ""]

    # Findings
    out += ["## Findings", ""]
    current = None
    for f in findings:
        sev = f.get("severity", "low")
        if sev != current:
            current = sev
            out += ["### %s priority" % SEV_LABEL.get(sev, sev.title()), ""]
        tags = [(areas.get(f.get("area")) or {}).get("title", f.get("area", ""))]
        tags.append({"safe": "safe fix", "design-call": "design call", "large": "larger change"}.get(f.get("fix_type"), f.get("fix_type", "")))
        if f.get("effort"):
            tags.append("effort " + {"s": "small", "m": "medium", "l": "large"}.get(f["effort"], f["effort"]))
        if f.get("in_patch"):
            tags.append("in fixes.patch")
        if f.get("confidence") == "likely":
            tags.append("likely (check at runtime)")
        out.append("#### %s %s" % (f.get("id", ""), f.get("title", "")))
        out.append("")
        out.append("_%s_" % " · ".join(t for t in tags if t))
        out.append("")
        w = where_text(f)
        if w:
            out.append("- **Where:** %s%s" % (w, (" (%s)" % ", ".join(f["screens"])) if f.get("screens") else ""))
        out.append("- **Problem:** %s" % f.get("problem", ""))
        out.append("- **Fix:** %s" % f.get("fix", ""))
        h = f.get("hig") or {}
        if h.get("page"):
            link = "[%s](%s%s)" % (h["page"].replace("-", " ").capitalize(), HIG_URL, h["page"])
            sect = " › %s" % h["section"] if h.get("section") else ""
            quote = ": “%s”" % h["quote"].strip().strip("\"“”") if h.get("quote") else ""
            out.append("- **HIG:** %s%s%s" % (link, sect, quote))
        out.append("")

    if design:
        out += ["## Design calls for you", "",
                "These change the look, the brand or a flow, so they are not in the patch.", ""]
        for f in design:
            out.append("- **%s** %s: %s" % (f.get("id"), f.get("title"), f.get("fix")))
        out.append("")

    strengths = [(areas[a].get("title", a), s) for a in keys if a in areas for s in areas[a].get("strengths", [])]
    if strengths:
        out += ["## Already done well", ""] + ["- %s: %s" % (t, s) for t, s in strengths] + [""]

    reviewed = [(areas[a].get("title", a), areas[a].get("reviewed")) for a in keys if a in areas and areas[a].get("reviewed")]
    out += ["## How this review was done", "",
            "A project scan collected evidence (`scan.json`, `PROJECT.md`). Specialist reviewers each read their "
            "part of Apple's Human Interface Guidelines and the relevant code, a verifier rechecked every finding "
            "against the source and removed duplicates and false positives, and a fixer prepared the safe fixes as "
            "a patch in a separate git worktree. Nothing in your working tree was changed.", ""]
    for t, r in reviewed:
        out.append("- **%s:** %s" % (t, r))
    if d.get("dropped"):
        out += ["", "%d candidate findings were dropped in verification (see `findings.json`)." % len(d["dropped"])]
    out += ["", "HIG quotations are © Apple Inc. and link to the original pages. This report is advice, "
            "not Apple's review: test changes on device, with VoiceOver and at large text sizes.", ""]
    return "\n".join(out)


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip())
        return 2
    d_dir = argv[0]
    with open(os.path.join(d_dir, "findings.json"), encoding="utf-8") as f:
        d = json.load(f)
    text = render(d, read(os.path.join(d_dir, "summary.md")), read(os.path.join(d_dir, "FIXES.md")))
    path = os.path.join(d_dir, "REPORT.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
