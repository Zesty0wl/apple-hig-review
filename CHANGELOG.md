# Changelog

## 1.0.0 (2026-11-29)

First release.

- `/apple-hig-review:review`: downloads the HIG, maps the project and runs seven specialist reviewers in parallel. A verifier checks their findings and a fixer makes a patch of safe fixes in a separate worktree. The result is `hig-review/REPORT.md` plus `fixes.patch`.
- Areas covered: accessibility, typography and colour, layout and navigation, controls and input, feedback and flows, motion and performance, and system features.
- Scripts (standard library only): HIG fetcher and converter, project scanner, contrast checker, findings merger and report renderer.
