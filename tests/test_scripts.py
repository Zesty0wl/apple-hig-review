"""Tests for the plugin's scripts. Standard library only: python3 -m unittest discover tests"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
SAMPLE = os.path.join(HERE, "fixtures", "SampleApp")
sys.path.insert(0, SCRIPTS)

import contrast  # noqa: E402
import fetch_hig  # noqa: E402
import scan_project  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, check=False)


class ContrastTests(unittest.TestCase):
    def test_known_ratios(self):
        self.assertAlmostEqual(contrast.ratio("#ffffff", "#000000"), 21.0, places=1)
        self.assertAlmostEqual(contrast.ratio("#ffffff", "#0284c7"), 4.10, places=2)
        self.assertAlmostEqual(contrast.ratio("#777", "#fff"), 4.48, places=2)

    def test_alpha_blends_over_background(self):
        self.assertLess(contrast.ratio("#ffffff@0.5", "#000000"), contrast.ratio("#ffffff", "#000000"))

    def test_cli(self):
        r = run(os.path.join(SCRIPTS, "contrast.py"), "#5a5a5a", "#1a1a1f")
        self.assertEqual(r.returncode, 0)
        self.assertIn("FAILS", r.stdout)


class ScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = scan_project.scan(SAMPLE)
        cls.ids = {s["id"]: s for s in cls.r["signals"]}

    def test_platforms(self):
        self.assertIn("iOS", self.r["platforms"])
        self.assertEqual(self.r["platforms"]["iOS"], ["17.0"])

    def test_screens(self):
        names = {v["name"] for vs in self.r["screens_by_folder"].values() for v in vs}
        self.assertTrue({"HomeScreen", "SettingsScreen"} <= names)

    def test_planted_signals(self):
        for sid in ("repeat-forever-animation", "tiny-text", "custom-font-no-scaling", "icon-only-button",
                    "small-frame", "tap-gesture-on-view", "silent-try", "inline-title", "forced-color-scheme",
                    "line-limit-1", "destructive-role"):
            self.assertIn(sid, self.ids, sid)

    def test_hits_have_file_and_line(self):
        h = self.ids["repeat-forever-animation"]["hits"][0]
        self.assertTrue(h["file"].endswith("SampleApp.swift"))
        self.assertGreater(h["line"], 1)
        self.assertIn("repeatForever", h["code"])

    def test_labelled_icon_buttons_are_not_reported(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "V.swift"), "w") as f:
                f.write('import SwiftUI\nstruct V: View { var body: some View {\n'
                        'Button { } label: { Image(systemName: "bell") }\n.accessibilityLabel("Notifications")\n} }\n')
            ids = {s["id"] for s in scan_project.scan(d)["signals"]}
            self.assertNotIn("icon-only-button", ids)
        finally:
            shutil.rmtree(d)

    def test_cli_writes_files(self):
        d = tempfile.mkdtemp()
        try:
            r = run(os.path.join(SCRIPTS, "scan_project.py"), SAMPLE, "--out", os.path.join(d, "scan.json"),
                    "--md", os.path.join(d, "PROJECT.md"))
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(d, "PROJECT.md")) as f:
                md = f.read()
            self.assertIn("Platforms: iOS 17.0", md)
            self.assertIn("repeat-forever-animation", md)
        finally:
            shutil.rmtree(d)


class FetchHIGTests(unittest.TestCase):
    def test_converts_docc_page(self):
        with open(os.path.join(HERE, "fixtures", "docc_page.json")) as f:
            page = json.load(f)
        title, abstract, text, unknown = fetch_hig.page_to_markdown(page, "/design/human-interface-guidelines/example-controls")
        self.assertEqual(title, "Example Controls")
        self.assertIn("A made-up page", abstract)
        self.assertIn("## Best practices", text)
        self.assertIn("**44x44 points**", text)
        self.assertIn("[Buttons](buttons.md)", text)
        self.assertIn("- Label icon-only controls.", text)
        self.assertIn("> **Note:**", text)
        self.assertIn("iOS tab text.", text)
        self.assertIn("macOS tab text.", text)
        self.assertIn("Platforms: iOS, iPadOS", text)
        self.assertEqual(unknown, set())

    def test_fresh_cache_skips_download(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "manifest.json"), "w") as f:
                json.dump({"fetched_at": time.time(), "pages": [{"slug": "buttons"}]}, f)
            r = run(os.path.join(SCRIPTS, "fetch_hig.py"), "--out", d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("cache is fresh", r.stdout)
        finally:
            shutil.rmtree(d)

    def test_refuses_other_hosts(self):
        with self.assertRaises(ValueError):
            fetch_hig.fetch_json("https://example.com/data.json")


class ReportPipelineTests(unittest.TestCase):
    def test_merge_verdicts_patch_and_render(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "findings"))
            base = {"severity": "high", "where": [{"file": "Sources/SampleApp.swift", "line": 30}],
                    "hig": {"page": "accessibility", "section": "VoiceOver", "quote": "Label icon-only controls."},
                    "problem": "p", "fix": "f", "fix_type": "safe", "effort": "s", "confidence": "confirmed"}
            with open(os.path.join(d, "findings", "accessibility.json"), "w") as f:
                json.dump({"area": "accessibility", "reviewed": "r", "strengths": ["s"],
                           "findings": [dict(base, id="A11Y-001", title="Unlabelled trash button"),
                                        dict(base, id="A11Y-002", title="Duplicate", severity="low")]}, f)
            with open(os.path.join(d, "findings", "controls-input.json"), "w") as f:
                json.dump({"area": "controls-input", "findings": [dict(base, id="A11Y-001", title="Same id, other area",
                                                                        fix_type="design-call", severity="medium")]}, f)
            m = os.path.join(SCRIPTS, "merge_findings.py")
            self.assertEqual(run(m, d, "--project", "SampleApp", "--platforms", "iOS").returncode, 0)
            with open(os.path.join(d, "findings.json")) as f:
                ids = [x["id"] for x in json.load(f)["findings"]]
            self.assertEqual(len(set(ids)), 3, "duplicate ids are renumbered")
            with open(os.path.join(d, "verdicts.json"), "w") as f:
                json.dump({"A11Y-002": {"verdict": "merged", "into": "A11Y-001", "reason": "same"}}, f)
            self.assertEqual(run(m, d, "--verdicts", os.path.join(d, "verdicts.json")).returncode, 0)
            self.assertEqual(run(m, d, "--patched", "A11Y-001").returncode, 0)
            with open(os.path.join(d, "summary.md"), "w") as f:
                f.write("Overall fine.")
            r = run(os.path.join(SCRIPTS, "render_report.py"), d)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(d, "REPORT.md")) as f:
                rep = f.read()
            self.assertIn("# HIG review: SampleApp", rep)
            self.assertIn("Overall fine.", rep)
            self.assertIn("Unlabelled trash button", rep)
            self.assertNotIn("#### A11Y-002 Duplicate", rep)
            self.assertIn("in fixes.patch", rep)
            self.assertIn("## Design calls for you", rep)
            self.assertIn("developer.apple.com/design/human-interface-guidelines/accessibility", rep)
        finally:
            shutil.rmtree(d)


class PluginLayoutTests(unittest.TestCase):
    def test_manifests_and_agents(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json")) as f:
            plugin = json.load(f)
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")) as f:
            market = json.load(f)
        self.assertEqual(plugin["name"], market["plugins"][0]["name"])
        with open(os.path.join(SCRIPTS, "hig_areas.json")) as f:
            areas = json.load(f)
        agents = {a["agent"] for a in areas["areas"].values()} | set(areas["support"].values())
        for a in agents:
            path = os.path.join(ROOT, "agents", a + ".md")
            self.assertTrue(os.path.exists(path), path)
            with open(path) as f:
                head = f.read().split("---")[1]
            self.assertIn("name: " + a, head)
            self.assertIn("description:", head)

    def test_no_em_dashes_in_prose(self):
        for d, _, files in os.walk(ROOT):
            if ".git" in d:
                continue
            for name in files:
                if name.endswith((".md", ".json")):
                    with open(os.path.join(d, name), encoding="utf-8") as f:
                        self.assertNotIn("—", f.read(), os.path.join(d, name))


if __name__ == "__main__":
    unittest.main()
