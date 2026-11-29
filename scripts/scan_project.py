#!/usr/bin/env python3
"""Map an Apple-platform app project for a HIG review.

Finds the platforms, targets and UI frameworks, lists the screens (SwiftUI
views, UIKit/AppKit view controllers), and collects evidence for common HIG
issues with file and line, so the review agents start from facts instead of
guesses. Nothing is modified.

Usage:
    python3 scan_project.py PROJECT_DIR --out scan.json --md PROJECT.md

Standard library only. Signals are heuristics: each hit is a lead for an
agent to confirm in context, not a finding on its own.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

SKIP_DIRS = {".git", "build", "Build", "DerivedData", ".build", "Pods", "Carthage",
             "node_modules", ".swiftpm", "vendor", "hig-review", "fastlane", ".venv"}
SOURCE_EXT = {".swift", ".m", ".mm", ".h"}
MAX_HITS = 25          # per signal in the JSON
MAX_FILE_BYTES = 1_500_000

# --------------------------------------------------------------------------
# Signals: (id, area, description, regex). Areas match the review agents.
# --------------------------------------------------------------------------

SIGNALS = [
    # Motion and performance
    ("repeat-forever-animation", "motion-performance",
     "Animation that never stops: redraws every frame while on screen (heat, battery)",
     r"repeatForever\("),
    ("periodic-timeline", "motion-performance",
     "TimelineView/Timer on a fixed period: check it only updates when the content changes",
     r"TimelineView\(\s*\.(periodic|animation)|Timer\.(scheduledTimer|publish)\("),
    ("large-blur", "motion-performance",
     "Large blur radius: an offscreen pass whenever the screen redraws or scrolls",
     r"\.blur\(\s*radius:\s*([2-9]\d|\d{3,})"),
    ("polling-loop", "motion-performance",
     "Sleep-and-repeat loop: check it stops in the background and off screen",
     r"while\s+!Task\.isCancelled|while\s+true\s*\{"),
    # Typography
    ("fixed-font-size", "typography-color",
     "Fixed point size: text that does not follow Dynamic Type",
     r"\.system\(size:\s*\d|Font\.custom\([^)]*fixedSize:|\.custom\([^)]*fixedSize:|UIFont\.systemFont\(ofSize:|UIFont\(name:[^)]*size:"),
    ("custom-font-no-scaling", "typography-color",
     "Custom font without relativeTo: (SwiftUI) or UIFontMetrics (UIKit): may not scale",
     r"\.custom\(\s*\"[^\"]+\"\s*,\s*size:\s*[\d.]+\s*\)"),
    ("tiny-text", "typography-color",
     "Text smaller than 11pt (HIG minimum on iOS/iPadOS)",
     r"(size|fixedSize|ofSize):\s*([1-9]|10)(\.\d+)?\b(?!\d)"),
    ("dynamic-type-cap", "accessibility",
     "Dynamic Type capped: fine for dense chrome, but check text people need to read",
     r"dynamicTypeSize\(\s*\.\.\.|\.dynamicTypeSize\(\s*\.(xSmall|small|medium|large)\b"),
    ("forced-color-scheme", "typography-color",
     "Colour scheme forced: check both appearances, or that dark-only is deliberate",
     r"preferredColorScheme\(|overrideUserInterfaceStyle|UIUserInterfaceStyle"),
    ("hex-colour", "typography-color",
     "Hard-coded colour: check contrast against its background (4.5:1 for text)",
     r"#[0-9a-fA-F]{6}\b|Color\(\s*red:|UIColor\(\s*red:"),
    # Accessibility
    ("icon-only-button", "accessibility",
     "Image-only button: needs an accessibilityLabel (VoiceOver reads the symbol name)",
     r"Button\s*(\([^)]*\))?\s*\{[^}]{0,200}\}\s*label:\s*\{\s*Image\(systemName:"),
    ("tap-gesture-on-view", "accessibility",
     "onTapGesture on a plain view: not a button to VoiceOver or keyboard users",
     r"\.onTapGesture\s*(\(|\{)"),
    ("small-frame", "controls-input",
     "Control frame under 44pt: check the hit area (HIG minimum 44x44pt)",
     r"\.frame\([^)]*(height|minHeight|width):\s*(1\d|2\d|3\d|4[0-3])(\.\d+)?\b"),
    ("line-limit-1", "accessibility",
     "lineLimit(1): truncates at large text sizes; check names and labels people need",
     r"\.lineLimit\(\s*1\s*\)"),
    ("minimum-scale-factor", "accessibility",
     "minimumScaleFactor: shrinks text instead of reflowing; fine for numbers, risky for words",
     r"\.minimumScaleFactor\("),
    # Feedback and flows
    ("silent-try", "feedback-flows",
     "try? on an action: a failure the person never hears about",
     r"try\?\s+await\s+\w+\.(?!sleep)\w+"),
    ("destructive-role", "feedback-flows",
     "Destructive action: check it asks first or can be undone",
     r"role:\s*\.destructive"),
    ("interactive-dismiss", "feedback-flows",
     "Sheet that can't be swiped away: check there's a clear way out",
     r"interactiveDismissDisabled\(\s*(true)?\s*\)"),
    ("alert", "feedback-flows",
     "Alert: check it's for something important, not routine confirmation",
     r"\.alert\(|UIAlertController\("),
    # Layout and navigation
    ("inline-title", "layout-navigation",
     "Inline navigation title: top-level screens usually use large titles on iPhone",
     r"navigationBarTitleDisplayMode\(\s*\.inline\s*\)"),
    ("custom-bar-appearance", "layout-navigation",
     "Custom navigation/tab bar background: on iOS 26 this replaces Liquid Glass",
     r"UINavigationBarAppearance\(\)|UITabBarAppearance\(\)|toolbarBackground\("),
    ("ignores-safe-area", "layout-navigation",
     "ignoresSafeArea: fine for backgrounds; check no content or controls go under bars",
     r"\.ignoresSafeArea\(|edgesIgnoringSafeArea\("),
    ("top-inset", "layout-navigation",
     "safeAreaInset at the top: check it doesn't cover the navigation bar or hide large titles",
     r"safeAreaInset\(\s*edge:\s*\.top"),
]

# Hits followed closely by one of these are already handled: not reported.
UNLESS_NEAR = {
    "icon-only-button": re.compile(r"accessibilityLabel|accessibilityHidden|Label\("),
    "tap-gesture-on-view": re.compile(r"accessibilityAddTraits\(\s*\.isButton|accessibilityAction"),
}
NEAR_CHARS = 400

# Counted, not listed: shows what the app already does well (or never does).
POSITIVE = {
    "accessibilityLabel": r"\.accessibilityLabel\(|accessibilityLabel\s*=",
    "accessibilityHint": r"\.accessibilityHint\(",
    "accessibilityElement": r"\.accessibilityElement\(",
    "accessibilityAction": r"\.accessibilityAction\(",
    "accessibilityAddTraits": r"\.accessibilityAddTraits\(",
    "reduceMotion": r"accessibilityReduceMotion|isReduceMotionEnabled",
    "reduceTransparency": r"accessibilityReduceTransparency|isReduceTransparencyEnabled",
    "increaseContrast": r"colorSchemeContrast|accessibilityContrast|darkerSystemColorsEnabled",
    "boldText": r"legibilityWeight|isBoldTextEnabled",
    "dynamicTypeEnvironment": r"\\\.dynamicTypeSize|preferredContentSizeCategory|ScaledMetric|UIFontMetrics",
    "largeContentViewer": r"accessibilityShowsLargeContentViewer|UILargeContentViewer",
    "sensoryFeedback": r"\.sensoryFeedback\(|UIImpactFeedbackGenerator|UINotificationFeedbackGenerator|UISelectionFeedbackGenerator",
    "confirmationDialog": r"\.confirmationDialog\(",
    "undo": r"undoManager|UndoManager",
    "contextMenu": r"\.contextMenu\b",
    "swipeActions": r"\.swipeActions\(",
    "searchable": r"\.searchable\(",
    "refreshable": r"\.refreshable\(",
    "largeTitle": r"navigationBarTitleDisplayMode\(\s*\.large|prefersLargeTitles\s*=\s*true",
    "localizedStrings": r"String\(localized:|NSLocalizedString\(|LocalizedStringKey",
}

VIEW_DECL = re.compile(r"^\s*(?:public |private |fileprivate |internal |final )*struct\s+(\w+)(?:<[^>]*>)?\s*:\s*[^{]*\bView\b", re.M)
VC_DECL = re.compile(r"^\s*(?:public |private |fileprivate |internal |final |open )*class\s+(\w+)\s*:\s*(\w*(?:ViewController|UIView|NSView|UIHostingController)\w*)", re.M)
SCREEN_HINT = re.compile(r"(Screen|View|Page|Tab|Sheet|Controller)$")


def walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.endswith((".xcarchive", ".app", ".framework", ".xcassets"))]
        for f in files:
            yield os.path.join(d, f)


def read(path):
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return None
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def detect_platforms(root, files):
    """Platforms and deployment targets from Xcode, XcodeGen and SwiftPM files."""
    plats = Counter()
    targets = defaultdict(set)
    notes = []
    for path in files:
        name = os.path.basename(path)
        if name == "project.pbxproj":
            t = read(path) or ""
            for key, plat in (("IPHONEOS_DEPLOYMENT_TARGET", "iOS"), ("MACOSX_DEPLOYMENT_TARGET", "macOS"),
                              ("WATCHOS_DEPLOYMENT_TARGET", "watchOS"), ("TVOS_DEPLOYMENT_TARGET", "tvOS"),
                              ("XROS_DEPLOYMENT_TARGET", "visionOS")):
                for v in re.findall(key + r"\s*=\s*([\d.]+)", t):
                    plats[plat] += 1
                    targets[plat].add(v)
            fam = set(re.findall(r'TARGETED_DEVICE_FAMILY\s*=\s*"?([\d,]+)"?', t))
            if any("2" in f.split(",") for f in fam):
                plats["iPadOS"] += 1
            for kind, label in (("com.apple.product-type.app-extension", "app extension"),
                                ("com.apple.product-type.watchkit2-extension", "watch app"),
                                ("com.apple.product-type.application.watchapp2", "watch app"),
                                ("com.apple.product-type.app-clip", "App Clip")):
                if kind in t:
                    notes.append(label)
        elif name == "project.yml":
            t = read(path) or ""
            for m in re.findall(r"(iOS|macOS|watchOS|tvOS|visionOS)\s*:\s*\"?([\d.]+)", t):
                plats[m[0]] += 1
                targets[m[0]].add(m[1])
        elif name == "Package.swift":
            t = read(path) or ""
            for m in re.findall(r"\.(iOS|macOS|watchOS|tvOS|visionOS)\(\s*(?:\.v|\")([\d_.]+)", t):
                plats[m[0]] += 1
                targets[m[0]].add(m[1].replace("_", "."))
        elif name == "Info.plist":
            t = read(path) or ""
            if "UISupportedInterfaceOrientations~ipad" in t:
                plats["iPadOS"] += 1
            if "NSExtensionPointIdentifier" in t and "widgetkit" in t.lower():
                notes.append("widgets")
    return ({p: sorted(targets[p]) for p in plats}, sorted(set(notes)))


def scan(root):
    root = os.path.abspath(root)
    files = list(walk(root))
    platforms, extra_targets = detect_platforms(root, files)

    sources = [f for f in files if os.path.splitext(f)[1] in SOURCE_EXT]
    frameworks = Counter()
    features = Counter()
    screens = []
    hits = defaultdict(list)
    counts = Counter()
    positive = Counter()
    loc = 0

    compiled = [(sid, area, desc, re.compile(rx, re.S)) for sid, area, desc, rx in SIGNALS]
    pos_compiled = {k: re.compile(v) for k, v in POSITIVE.items()}

    for path in sources:
        text = read(path)
        if text is None:
            continue
        rel = os.path.relpath(path, root)
        loc += text.count("\n") + 1
        if "Tests/" in rel or "Tests" in rel.split(os.sep)[0] or rel.endswith("Tests.swift"):
            continue
        for fw in ("SwiftUI", "UIKit", "AppKit", "WidgetKit", "ActivityKit", "AppIntents", "Charts",
                   "MapKit", "AVKit", "StoreKit", "AuthenticationServices", "UserNotifications", "AlarmKit",
                   "RealityKit", "SpriteKit", "GameKit", "HealthKit", "WebKit", "SafariServices"):
            if re.search(r"^\s*import\s+" + fw + r"\b", text, re.M):
                frameworks[fw] += 1
        for feat, rx in (("Live Activities", r"ActivityConfiguration|Activity<"),
                         ("widgets", r"\bWidgetConfiguration\b|: Widget\b"),
                         ("controls (iOS 18)", r"ControlWidget"),
                         ("App Intents / Shortcuts", r"AppIntent\b|AppShortcutsProvider"),
                         ("Sign in with Apple", r"SignInWithAppleButton|ASAuthorizationAppleIDProvider"),
                         ("push notifications", r"registerForRemoteNotifications|UNUserNotificationCenter"),
                         ("in-app purchase", r"\bProduct\.products|SKPaymentQueue|StoreView|SubscriptionStoreView"),
                         ("web views", r"WKWebView|SFSafariViewController|WebView\("),
                         ("charts", r"\bChart\s*\{"),
                         ("maps", r"\bMap\s*\(|MKMapView"),
                         ("iPad split view / sidebar", r"NavigationSplitView|UISplitViewController|sidebarAdaptable"),
                         ("tab bar", r"\bTabView\b|UITabBarController"),
                         ("search", r"\.searchable\(|UISearchController"),
                         ("onboarding", r"(?i)onboarding|welcome screen"),
                         ("account deletion", r"(?i)delete (my )?account|deleteAccount")):
            if re.search(rx, text):
                features[feat] += 1

        for m in VIEW_DECL.finditer(text):
            name = m.group(1)
            if name.endswith(("Style", "Modifier", "Previews", "Preview")):
                continue
            screens.append({"name": name, "file": rel, "line": line_of(text, m.start()),
                            "kind": "SwiftUI view", "likely_screen": bool(SCREEN_HINT.search(name))})
        for m in VC_DECL.finditer(text):
            screens.append({"name": m.group(1), "file": rel, "line": line_of(text, m.start()),
                            "kind": m.group(2), "likely_screen": "Controller" in m.group(2)})

        for sid, area, desc, rx in compiled:
            for m in rx.finditer(text):
                unless = UNLESS_NEAR.get(sid)
                if unless and unless.search(text, m.end(), m.end() + NEAR_CHARS):
                    continue
                counts[sid] += 1
                if len(hits[sid]) < MAX_HITS:
                    ln = line_of(text, m.start())
                    snippet = text.splitlines()[ln - 1].strip()[:160] if text else ""
                    hits[sid].append({"file": rel, "line": ln, "code": snippet})
        for k, rx in pos_compiled.items():
            positive[k] += len(rx.findall(text))

    signals = []
    for sid, area, desc, _ in SIGNALS:
        if counts[sid]:
            signals.append({"id": sid, "area": area, "description": desc, "count": counts[sid], "hits": hits[sid]})

    by_dir = defaultdict(list)
    for s in screens:
        by_dir[os.path.dirname(s["file"]) or "."].append(s)

    return {
        "root": root,
        "platforms": platforms,
        "extra_targets": extra_targets,
        "frameworks": dict(frameworks.most_common()),
        "features": dict(features.most_common()),
        "source_files": len(sources),
        "lines_of_code": loc,
        "views": len(screens),
        "screens_by_folder": {d: [{"name": s["name"], "line": s["line"], "file": s["file"], "kind": s["kind"]}
                                  for s in v] for d, v in sorted(by_dir.items())},
        "signals": signals,
        "positive_patterns": dict(positive),
    }


def to_markdown(r):
    out = ["# Project map for the HIG review", ""]
    out.append("Root: `%s`  " % r["root"])
    plats = ", ".join("%s %s" % (p, "/".join(v)) if v else p for p, v in r["platforms"].items()) or "not detected"
    out.append("Platforms: %s  " % plats)
    if r["extra_targets"]:
        out.append("Other targets: %s  " % ", ".join(r["extra_targets"]))
    out.append("Frameworks: %s  " % (", ".join("%s (%d files)" % kv for kv in r["frameworks"].items()) or "none detected"))
    out.append("Features: %s  " % (", ".join(r["features"]) or "none detected"))
    out.append("Size: %d source files, %d lines, %d view types" % (r["source_files"], r["lines_of_code"], r["views"]))
    out += ["", "## Screens and views by folder", ""]
    for d, views in r["screens_by_folder"].items():
        names = ", ".join("%s (L%d)" % (v["name"], v["line"]) for v in views[:30])
        more = " and %d more" % (len(views) - 30) if len(views) > 30 else ""
        out.append("- `%s`: %s%s" % (d, names, more))
    out += ["", "## Evidence by signal", "",
            "Heuristic leads with file:line. Agents confirm each one in context before reporting it.", ""]
    for s in sorted(r["signals"], key=lambda s: (s["area"], -s["count"])):
        out.append("### %s (%s): %d" % (s["id"], s["area"], s["count"]))
        out.append(s["description"])
        out.append("")
        for h in s["hits"][:12]:
            out.append("- `%s:%d` `%s`" % (h["file"], h["line"], h["code"].replace("`", "'")))
        if s["count"] > 12:
            out.append("- ... %d more in scan.json" % (s["count"] - 12) if s["count"] <= MAX_HITS
                       else "- ... %d more (first %d in scan.json; grep for the rest)" % (s["count"] - 12, MAX_HITS))
        out.append("")
    out += ["## Patterns already in use", "",
            "| Pattern | Uses |", "| --- | --- |"]
    for k, v in sorted(r["positive_patterns"].items(), key=lambda kv: -kv[1]):
        out.append("| %s | %d |" % (k, v))
    out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project")
    ap.add_argument("--out", help="write the JSON here")
    ap.add_argument("--md", help="write the Markdown summary here")
    args = ap.parse_args()
    if not os.path.isdir(args.project):
        print("not a directory: " + args.project, file=sys.stderr)
        return 2
    r = scan(args.project)
    for path, data in ((args.out, json.dumps(r, indent=1)), (args.md, to_markdown(r))):
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(data)
    if not args.out and not args.md:
        print(json.dumps(r, indent=1))
    else:
        print("scanned %d source files, %d views, %d signal types" % (r["source_files"], r["views"], len(r["signals"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
