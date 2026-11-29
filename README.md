<p align="center"><img src=".claude-plugin/icon.png" width="128" height="128" alt=""></p>

# Apple HIG Review

A Claude Code plugin that reviews your iPhone, iPad, Mac, Apple Watch, Apple TV or Vision Pro app against Apple's Human Interface Guidelines. It gives you two things:

- a report of what to fix, with each point traced to the line of code and the HIG page behind it
- a patch with the safe fixes already made, which you can review and apply

It works like a design review by a team of specialists. One reviewer covers accessibility, another typography and colour, another navigation, and so on. Each reads the parts of the HIG for their area and then reads your code. A verifier checks every finding before it reaches you, and a fixer prepares the code changes on a separate copy of your project.

## What you get

After a run, your project has a `hig-review/` folder:

| File | What it is |
| --- | --- |
| `REPORT.md` | The review: a summary, a table by area, and every finding with where it is, why it matters, how to fix it and the HIG passage it rests on. |
| `fixes.patch` | The safe fixes as one patch, ready for `git apply`. Your files are not touched until you apply it. |
| `FIXES.md` | What the patch changes, finding by finding, and what was left out and why. |
| `PROJECT.md` | A map of your project: platforms, screens, frameworks and the evidence the reviewers started from. |
| `findings.json` | Every finding as data, for your own tools or tracking. |

A finding in the report looks like this:

> #### A11Y-003 Toolbar buttons have no VoiceOver label
> _Accessibility · safe fix · effort small · in fixes.patch_
>
> - **Where:** `App/HomeView.swift:61`, `App/HomeView.swift:65` (Home)
> - **Problem:** VoiceOver reads "bell" and "person badge plus" instead of what the buttons do.
> - **Fix:** Add `.accessibilityLabel("Notifications")` and `.accessibilityLabel("Invite a friend")`.
> - **HIG:** [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility) › VoiceOver: "…"

Findings that would change your app's look, brand or flow are not patched. They're listed as **design calls** for you to decide.

## What it reviews

| Area | Covers |
| --- | --- |
| Accessibility | VoiceOver, Dynamic Type, hit targets, contrast, Reduce Motion, Bold Text, Increase Contrast |
| Typography, colour and materials | Type scale and minimum sizes, font scaling, colour contrast, dark mode, Liquid Glass, SF Symbols |
| Layout and navigation | Safe areas, tab bars, navigation bars and titles, sidebars and split views, sheets, lists, iPad |
| Controls and input | Buttons, menus, segmented controls, text fields and keyboards, gestures, focus |
| Feedback, flows and data | Errors and success messages, loading and empty states, undo and confirmation, unsaved data, onboarding, permissions, accounts, haptics |
| Motion and performance | Animations and redraws that drain the battery, timers and polling, blur and shadow cost |
| System features | Notifications, widgets, Live Activities, controls, App Intents, Sign in with Apple, web views, app icons (only those your app uses) |

It reads Swift and Objective-C projects: SwiftUI, UIKit and AppKit, Xcode projects, XcodeGen and Swift packages.

## Install

You need [Claude Code](https://code.claude.com), Python 3 (built into macOS) and git.

In Claude Code, run:

```
/plugin marketplace add Zesty0wl/apple-hig-review
/plugin install apple-hig-review@bzwrd
```

Or from a terminal:

```sh
claude plugin marketplace add Zesty0wl/apple-hig-review
claude plugin install apple-hig-review@bzwrd
```

## Use

Open Claude Code in your app's folder and run:

```
/apple-hig-review:review
```

You can also just ask: "review this app against Apple's HIG".

Options:

| Option | Does |
| --- | --- |
| `path` | Review another folder: `/apple-hig-review:review ~/Code/MyApp` |
| `--areas accessibility,feedback-flows` | Review only some areas. |
| `--screens ~/Desktop/shots` | Give the reviewers screenshots of your app too (strongly recommended: they see what code alone can't). |
| `--no-fix` | The report only, no patch. |
| `--include-design` | Also make the design-call fixes in the patch. |
| `--build-check "xcodebuild -scheme MyApp -destination 'generic/platform=iOS Simulator' build"` | The fixer builds the patched copy and repairs anything it broke. |
| `--refresh-hig` | Download the guidelines again now instead of using the cached copy. |

Then apply the fixes you want:

```sh
git apply --3way hig-review/fixes.patch
```

Build, run, and try the app with VoiceOver and a large text size before you commit. Add `hig-review/` to your `.gitignore` if you don't want to keep reviews in the repo.

A full review of a medium-sized app takes 10 to 20 minutes and runs nine agents, so it uses a fair amount of your Claude Code usage. Use `--areas` to review one area at a time.

## How it works

```mermaid
flowchart LR
  A[Download the HIG] --> B[Map the project]
  B --> C1[Accessibility]
  B --> C2[Typography and colour]
  B --> C3[Layout and navigation]
  B --> C4[Controls and input]
  B --> C5[Feedback and flows]
  B --> C6[Motion and performance]
  B --> C7[System features]
  C1 & C2 & C3 & C4 & C5 & C6 & C7 --> D[Verify]
  D --> E[Fix in a separate worktree]
  E --> F[Report and patch]
```

1. **Download the HIG.** `scripts/fetch_hig.py` fetches the current guidelines from developer.apple.com and converts every page to Markdown, including each platform's section. It's cached on your machine for 30 days.
2. **Map the project.** `scripts/scan_project.py` finds your platforms, targets, frameworks and screens. It also flags likely problems with file and line: animations that never stop, fixed text sizes, small tap areas, icon buttons without labels, errors that are silently ignored, and more. These are leads for the reviewers, not findings.
3. **Review.** Seven specialist agents run in parallel. Each reads its HIG pages first (`scripts/hig_areas.json` says which), then your design system, then your screens. Each writes its findings with the HIG passage it rests on.
4. **Verify.** A verifier opens the code behind every finding and drops the false positives. It also merges duplicates between areas, checks each quotation is really in the HIG, and makes severities consistent.
5. **Fix.** A fixer works in a temporary git worktree, a separate checkout, so your files are never touched. It makes the safe fixes, checks they still parse (and build, if you ask), and writes `fixes.patch`.
6. **Report.** `scripts/render_report.py` writes `REPORT.md`.

## Privacy

The guidelines are downloaded straight from developer.apple.com. Your code is read by Claude Code in the same way as any other task you give it. The plugin sends nothing anywhere else, and keeps no data beyond the cached HIG and the `hig-review/` folder in your project.

## Limits

- It reads code (and screenshots, if you give them). It doesn't run your app, so some findings are marked "likely" when they depend on runtime behaviour.
- It's advice, not Apple's App Review. Passing it doesn't mean an app will be approved, and Apple's own guidance always wins.
- Fixes are suggestions made by a model. Read the patch before you apply it, and test on a device.

## Development

```sh
python3 -m unittest discover tests        # the scripts' tests, no network needed
claude plugin validate . --strict          # the plugin's manifest and components
claude --plugin-dir .                      # try it locally
```

`tests/fixtures/SampleApp` is a small app with known problems, listed in its `EXPECTED.md`. Run a review on a git copy of it to check the agents end to end.

## Licence and notices

MIT, see [LICENSE](LICENSE). The Human Interface Guidelines are © Apple Inc. This project contains none of their text. It downloads them to your machine for your own reference while you review your own app, and links to Apple's pages in its reports.

This is an independent project, not affiliated with or endorsed by Apple Inc. Apple, iPhone, iPad, Mac, Apple Watch, Apple TV, Apple Vision Pro, SwiftUI and Liquid Glass are trademarks of Apple Inc. See [NOTICE.md](NOTICE.md).

---

Designed by [bzwrd](https://bzwrd.co.uk)
