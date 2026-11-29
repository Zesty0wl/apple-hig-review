---
name: review
description: Review an iOS, iPadOS, macOS, watchOS, tvOS or visionOS app against Apple's Human Interface Guidelines. It downloads the current HIG, maps the project, sends specialist reviewers over each area (accessibility, typography and colour, layout and navigation, controls, feedback and flows, motion and performance, system features), verifies their findings, and writes a report plus a patch of recommended code fixes. Use when asked for a HIG review, an Apple design or UX audit, or to check an app against Apple's guidelines.
argument-hint: "[path] [--areas a,b] [--screens DIR] [--no-fix] [--include-design] [--build-check CMD] [--refresh-hig]"
allowed-tools: Read, Glob, Grep, Write, Bash(python3:*), Bash(git:*), Bash(mkdir:*), Bash(ls:*), Agent
---

# Apple HIG review

You are running a multi-agent review of an app against Apple's Human Interface Guidelines. Follow these steps in order. Keep the user posted with one short line per step.

Arguments: `$ARGUMENTS`

## 0. Settings

Parse the arguments:

- `path`: the project root. If it's missing, use the current working directory.
- `--areas`: a comma-separated subset of `accessibility, typography-color, layout-navigation, controls-input, feedback-flows, motion-performance, platform-features`. All of them by default.
- `--screens DIR`: a folder of screenshots for the specialists to look at.
- `--no-fix`: report only. Don't run the fixer.
- `--include-design`: let the fixer implement `design-call` fixes too.
- `--build-check CMD`: a build command for the fixer to run, for example `xcodebuild -scheme App -destination 'generic/platform=iOS Simulator' build`.
- `--refresh-hig`: download the HIG again even if the cache is fresh.

Set these and use absolute paths everywhere:

- `PROJECT_ROOT`: the absolute project path.
- `REVIEW_DIR`: `PROJECT_ROOT/hig-review`.
- `HIG_DIR`: `${CLAUDE_PLUGIN_DATA}/hig`.

Create `REVIEW_DIR/findings/`. If `REVIEW_DIR` already holds an earlier review, move it to `REVIEW_DIR/previous/` first.

## 1. Get the HIG

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/fetch_hig.py" --out "HIG_DIR" --max-age-days 30
```

Add `--force` for `--refresh-hig`. The first download takes about two minutes, and later runs use the cache. If it fails and there's no cache, stop and tell the user: the review needs the HIG.

## 2. Map the project

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scan_project.py" "PROJECT_ROOT" --out "REVIEW_DIR/scan.json" --md "REVIEW_DIR/PROJECT.md"
```

Read `REVIEW_DIR/PROJECT.md`. Note the platforms, the features and the size.

- If no Swift or Objective-C sources were found, tell the user this reviewer covers native Apple-platform apps, and stop.
- If the project is large (over about 150 view types), tell each specialist to cover the design system and the main screens first and to say what it didn't reach.

## 3. Plan

Read `${CLAUDE_PLUGIN_ROOT}/scripts/hig_areas.json`. For each chosen area, build its page list:

- `pages`, plus `platform_pages` for the detected platforms.
- For `platform-features`, `feature_pages` for the detected features.

Skip `platform-features` if the scan found none of its features.

## 4. Review

Dispatch the specialists **in parallel**: one message with one Agent call per area. Use `subagent_type` `apple-hig-review:<agent>`, for example `apple-hig-review:hig-accessibility`. If that type isn't available, use the bare agent name. Give each this prompt:

```
PROJECT_ROOT: <abs path>
HIG_DIR: <abs path>
REVIEW_DIR: <abs path>
PLATFORMS: <list>
PAGES: <slugs for this area>
SCREENSHOTS: <abs path or none>
Review the project for your area and write REVIEW_DIR/findings/<area>.json as your instructions describe.
```

When they finish, check that each findings file exists and is valid JSON. Re-run any specialist that failed once, then carry on without it and mention it in the summary.

## 5. Verify

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/merge_findings.py" "REVIEW_DIR" --project "<app name>" --platforms "<comma list>" --hig-dir "HIG_DIR"
```

Dispatch `apple-hig-review:hig-verifier` with `PROJECT_ROOT`, `HIG_DIR` and `REVIEW_DIR`. Then apply its verdicts:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/merge_findings.py" "REVIEW_DIR" --verdicts "REVIEW_DIR/verdicts.json"
```

## 6. Fix

Skip this step for `--no-fix`. Also skip it if the project isn't a git repository (`git -C PROJECT_ROOT rev-parse --is-inside-work-tree`), and say in the report that fixes need git.

Otherwise dispatch `apple-hig-review:hig-fixer`, with `isolation: worktree` if your Agent tool takes it. Give it:

```
REVIEW_DIR: <abs path>
FINDINGS: <abs path>/findings.json
INCLUDE: safe            (or "safe, design-call" with --include-design)
BUILD_CHECK: <command or none>
```

If the user's working tree has uncommitted changes, warn them in the summary: the patch is made against `HEAD`.

## 7. Report

Write `REVIEW_DIR/summary.md`: four to eight sentences for the app's owner, in plain words. Cover:

- the overall state of the app
- the three things that matter most and why
- what the patch already fixes
- which design calls need their decision

Don't use a heading. Then render:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_report.py" "REVIEW_DIR"
```

## 8. Hand over

Tell the user, briefly:

- Where the report is (`hig-review/REPORT.md`) and what it covers.
- The finding counts by severity, and the top three findings in one line each.
- The patch: how many fixes, and the command to apply it, `git apply --3way hig-review/fixes.patch`. They should build, run, and check with VoiceOver and at large text sizes before committing.
- The design calls waiting for their decision.

Suggest adding `hig-review/` to `.gitignore` if it isn't already.

Never edit the user's project yourself during a review. Code changes only reach it through the patch, and only when they apply it.
