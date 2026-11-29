#!/usr/bin/env python3
"""WCAG 2 contrast ratios for colour pairs, as the HIG's accessibility page uses.

Usage:
    python3 contrast.py FOREGROUND BACKGROUND [FOREGROUND BACKGROUND ...]
    python3 contrast.py "#94a3b8" "#0f172a" "#ffffff" "#0284c7"
    python3 contrast.py "#ffffff@0.6" "#020617"      # foreground with alpha, over the background

Colours are #RGB, #RRGGBB or #RRGGBBAA; an "@0.6" suffix sets the alpha.
Prints the ratio and whether it meets 4.5:1 (text up to 17pt) and 3:1
(larger or bold text, and essential non-text elements). Standard library only.
"""

import sys


def parse(c):
    alpha = 1.0
    if "@" in c:
        c, a = c.split("@", 1)
        alpha = float(a)
    c = c.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) == 8:
        alpha *= int(c[6:8], 16) / 255
        c = c[:6]
    if len(c) != 6:
        raise ValueError("not a hex colour: " + c)
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)), alpha


def blend(fg, alpha, bg):
    return tuple(f * alpha + b * (1 - alpha) for f, b in zip(fg, bg))


def luminance(rgb):
    def ch(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg, bg):
    (f, fa), (b, _) = parse(fg), parse(bg)
    f = blend(f, fa, b)
    l1, l2 = sorted((luminance(f), luminance(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def main(argv):
    if len(argv) < 2 or len(argv) % 2:
        print(__doc__.strip())
        return 2
    for fg, bg in zip(argv[0::2], argv[1::2]):
        r = ratio(fg, bg)
        verdict = "passes 4.5:1" if r >= 4.5 else ("passes 3:1 only (large/bold text, non-text)" if r >= 3 else "FAILS 3:1")
        print("%-14s on %-10s %5.2f:1  %s" % (fg, bg, r, verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
