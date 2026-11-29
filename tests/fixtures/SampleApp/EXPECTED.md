# Problems planted in SampleApp

A good review of this app should find at least these:

1. The "LIVE" dot animates forever (`repeatForever`), redrawing every frame while Home is on screen, and ignores Reduce Motion.
2. "LIVE" is 9pt fixed text: under the 11pt minimum, and doesn't follow Dynamic Type. Row titles use a custom font with no `relativeTo:`.
3. The trash buttons are icon-only with no accessibility label, and only 28x28pt.
4. The toolbar bell is icon-only with no label, and does nothing.
5. Row text `#5a5a5a` on a near-black row fails contrast (about 2.6:1).
6. "Tap to refresh" is a tap gesture on text, not a button; its failure is swallowed by `try?`.
7. Deleting a row happens instantly with no undo. "Delete account" has no confirmation, and its failure is swallowed.
8. Home is a top-level tab screen with an inline title.
9. The text field's only label is its placeholder.
