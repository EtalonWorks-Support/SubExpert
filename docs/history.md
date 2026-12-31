# Processing history

Every command that works on your frames or masters records what it did in `subexpert-history.jsonl`, with one line when it starts and one when it ends. Entries are only ever added, so you can see later how a dataset was processed. An entry holds:

- the time, the SubExpert version, the command line and every setting;
- the frames used, the lights left out and why, and the flats used for each night;
- the alignment residual of each light stacked;
- the files written and any warnings;
- whether the command finished, failed or was stopped. A command that was killed is shown as unfinished.

`--note TEXT` records why something was done, such as why flats from another night were used. It can be given more than once.

A command uses the nearest history in its output folder or above it, or starts a new one in the output folder. A history in your home folder is not used for the folders below it. For a project with several output folders, give `--project FOLDER` the first time, and later commands that write inside that folder will find it. Dry runs and `subexpert-fetch` are not recorded.

```bash
subexpert-history my-project                 # every entry, oldest first
subexpert-history my-project --show ID       # one entry in full
subexpert-history my-project --json          # every entry as JSON
subexpert-history my-project --add-note "Flats of 2026-10-02: the nearest set."
```

[All documentation](README.md)
