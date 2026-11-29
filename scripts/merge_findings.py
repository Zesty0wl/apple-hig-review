#!/usr/bin/env python3
"""Combine the specialists' findings and apply the verifier's verdicts.

Usage:
    python3 merge_findings.py REVIEW_DIR --project NAME [--platforms iOS,iPadOS] [--hig-dir DIR]
    python3 merge_findings.py REVIEW_DIR --verdicts REVIEW_DIR/verdicts.json
    python3 merge_findings.py REVIEW_DIR --patched ID,ID,...

Step 1 reads REVIEW_DIR/findings/*.json and writes REVIEW_DIR/findings.json
(every finding "pending"), renumbering duplicate ids. Step 2 applies
verdicts.json, a map of id to {"verdict": "kept"|"dropped"|"merged",
"reason": "...", "into": "ID", "severity": "...", "fix_type": "..."}. Step 3
marks the findings the fixer's patch covers. Standard library only.
"""

import argparse
import glob
import json
import os
import sys
import time


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def area_titles():
    try:
        d = load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hig_areas.json"))
        return {k: v.get("title", k) for k, v in d["areas"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def combine(review_dir, project, platforms, hig_dir):
    areas, findings, seen, problems = {}, [], set(), []
    titles = area_titles()
    for path in sorted(glob.glob(os.path.join(review_dir, "findings", "*.json"))):
        try:
            d = load(path)
        except (OSError, ValueError) as e:
            problems.append("%s: %s" % (os.path.basename(path), e))
            continue
        area = d.get("area") or os.path.splitext(os.path.basename(path))[0]
        areas[area] = {"title": d.get("title") or titles.get(area) or area.replace("-", " ").capitalize(),
                       "reviewed": d.get("reviewed", ""), "strengths": d.get("strengths", [])}
        for f in d.get("findings", []):
            f.setdefault("area", area)
            base = f.get("id") or area.upper()
            fid, n = base, 2
            while fid in seen:
                fid, n = "%s-%d" % (base, n), n + 1
            f["id"] = fid
            seen.add(fid)
            f["verdict"] = "pending"
            f["in_patch"] = False
            findings.append(f)
    fetched = ""
    if hig_dir and os.path.exists(os.path.join(hig_dir, "manifest.json")):
        fetched = time.strftime("%Y-%m-%d", time.localtime(load(os.path.join(hig_dir, "manifest.json")).get("fetched_at", 0)))
    out = {"project": project, "platforms": platforms, "hig_fetched": fetched,
           "areas": areas, "findings": findings, "dropped": []}
    save(os.path.join(review_dir, "findings.json"), out)
    print("combined %d findings from %d areas" % (len(findings), len(areas)))
    for p in problems:
        print("could not read " + p, file=sys.stderr)
    return 0


def apply_verdicts(review_dir, verdicts_path):
    path = os.path.join(review_dir, "findings.json")
    d = load(path)
    v = load(verdicts_path)
    kept = []
    for f in d["findings"]:
        verdict = v.get(f["id"], {})
        f["verdict"] = verdict.get("verdict", "kept")
        for k in ("severity", "fix_type", "title", "fix", "problem", "confidence"):
            if verdict.get(k):
                f[k] = verdict[k]
        if f["verdict"] in ("dropped", "merged"):
            d["dropped"].append({"id": f["id"], "reason": verdict.get("reason", ""),
                                 "into": verdict.get("into")})
        else:
            if verdict.get("reason"):
                f["verifier_note"] = verdict["reason"]
            kept.append(f)
    d["findings"] = kept
    save(path, d)
    print("kept %d, dropped or merged %d" % (len(kept), len(d["dropped"])))
    return 0


def mark_patched(review_dir, ids):
    path = os.path.join(review_dir, "findings.json")
    d = load(path)
    want = {i.strip() for i in ids.split(",") if i.strip()}
    n = 0
    for f in d["findings"]:
        if f["id"] in want:
            f["in_patch"] = True
            n += 1
    save(path, d)
    print("marked %d findings as fixed in the patch" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("review_dir")
    ap.add_argument("--project", default="")
    ap.add_argument("--platforms", default="")
    ap.add_argument("--hig-dir", default="")
    ap.add_argument("--verdicts")
    ap.add_argument("--patched")
    a = ap.parse_args()
    if a.verdicts:
        return apply_verdicts(a.review_dir, a.verdicts)
    if a.patched is not None:
        return mark_patched(a.review_dir, a.patched)
    plats = [p.strip() for p in a.platforms.split(",") if p.strip()]
    return combine(a.review_dir, a.project or os.path.basename(os.path.abspath(os.path.join(a.review_dir, ".."))), plats, a.hig_dir)


if __name__ == "__main__":
    sys.exit(main())
