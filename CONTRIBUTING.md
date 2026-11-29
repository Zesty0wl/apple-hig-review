# Contributing

Issues are welcome: bugs, findings the reviewers got wrong, HIG areas they miss, and ideas. A good report says what you ran, what you expected and what happened, and includes the relevant part of `hig-review/REPORT.md` if you can share it.

Pull requests are by invitation: please open an issue first so we can agree the change.

Before sending code, run:

```sh
python3 -m unittest discover tests
claude plugin validate . --strict
```

House style for prose: plain British English and no em dashes.
