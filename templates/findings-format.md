# Findings format

Every specialist writes one JSON file, `hig-review/findings/<area>.json`:

```json
{
  "area": "accessibility",
  "reviewed": "One or two sentences: which screens, files and HIG pages were covered.",
  "strengths": ["Things the app already does well, briefly, with a file reference."],
  "findings": [
    {
      "id": "A11Y-001",
      "area": "accessibility",
      "severity": "high",
      "title": "Icon-only toolbar buttons have no VoiceOver label",
      "where": [{"file": "App/HomeView.swift", "line": 61}],
      "screens": ["Home"],
      "hig": {
        "page": "accessibility",
        "section": "VoiceOver",
        "quote": "A short quotation (under 30 words) from the HIG page that supports this finding."
      },
      "problem": "What is wrong and who it affects, in plain words.",
      "fix": "The concrete change: which modifier, value or structure, in which file.",
      "fix_type": "safe",
      "effort": "s",
      "confidence": "confirmed"
    }
  ]
}
```

Field rules:

- `id`: area prefix plus a number. Prefixes: `A11Y` accessibility, `TYPE` typography and colour, `NAV` layout and navigation, `CTRL` controls and input, `FLOW` feedback and flows, `PERF` motion and performance, `SYS` system features.
- `severity`:
  - `high`: blocks or misleads people (data loss, unusable with VoiceOver or large text, content hidden, a failure shown as success, battery drain).
  - `medium`: real friction or a clear HIG departure most people will notice.
  - `low`: polish and consistency.
- `where`: at least one `file` and `line` you have read and confirmed. Paths are relative to the project root.
- `hig.quote`: copied from the cached HIG page, not paraphrased. Keep it short.
- `fix_type`:
  - `safe`: keeps the look, the brand and the app's structure. Use it for:
    - accessibility labels, traits and actions
    - bigger hit areas that look the same
    - showing errors that were swallowed, loading states and retry
    - standard system confirmations for destructive actions, and undo
    - haptics
    - text that scales (with a cap where layout needs one)
    - Reduce Motion handling
    - performance fixes that look the same (an endless animation made occasional or moved to Core Animation, a gradient in place of a blur)
    - keyboard and text-field settings
  - `design-call`: changes what people see or how the app is organised: colours and fonts, sizes that change the layout, navigation structure, which controls a screen has, or removing or adding a feature. The owner decides.
  - `large`: needs a redesign or a new component; describe it, don't patch it.
- `effort`: `s` (minutes), `m` (an hour or so), `l` (more).
- `confidence`: `confirmed` (you read the code and it is wrong) or `likely` (strong evidence, but runtime-dependent).

After verification the merged file `hig-review/findings.json` holds:

```json
{
  "project": "Name",
  "platforms": ["iOS", "iPadOS"],
  "hig_fetched": "2026-11-29",
  "areas": {"accessibility": {"title": "Accessibility", "reviewed": "...", "strengths": ["..."]}},
  "findings": [ { "...": "as above, plus:", "verdict": "kept", "in_patch": true } ],
  "dropped": [ {"id": "CTRL-004", "reason": "Already has a 44pt content shape (Controls.swift:22)"} ]
}
```
