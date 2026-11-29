# Security

Please report security problems privately: use GitHub's "Report a vulnerability" button on this repository's Security tab, or email neil@bzwrd.co.uk. Please don't open a public issue for them.

The plugin's scripts fetch only from developer.apple.com, use only the Python standard library, and never execute or import anything they download. The fixer agent makes its changes in a temporary git worktree and hands them back as a patch. It never writes to your working tree.
