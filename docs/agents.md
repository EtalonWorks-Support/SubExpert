# Using SubExpert from an AI agent

```bash
subexpert --describe             # inputs, settings, outputs and exit statuses as JSON; no other argument needed
subexpert ... --dry-run --json   # make a run's checks; list its outputs, disk and memory needs
subexpert ... --json             # one JSON object on standard output; progress on standard error
```

## Results

With `--json`, a successful run prints `{"status": "ok", ...}` with:

- for each filter, the master's path, the frames used, the mean rejected fraction, the master's median noise (0 to 1 scale) and its satellite trail counts, plus the paths of the XISF copies (`xisf`) with `--xisf`;
- `outliers`: how many differences between frames were listed and removed, and the five strongest;
- the astrometry, with its `warning`;
- the lights left out, and the report's path.

## Dry runs

A dry run writes nothing, not even the output folder. It does not read pixels, so it cannot tell whether frames will register or the field will plate-solve. Its JSON has `"dry_run": true`, the frames and outputs, and:

| Key | Meaning |
| :-- | :-- |
| `temporary_disk_bytes` | estimated temporary disk needed |
| `free_disk_bytes` | free space in `--out` |
| `peak_memory_bytes` | estimated peak memory |
| `disk_warning` | present when free space looks too small |
| `leftover_temporary` | present when a killed run left a `.stack-*` folder in `--out`; SubExpert never deletes it |

## Errors and exit statuses

With `--json`, a failure prints `{"status": "error", "code": ..., "message": ...}`. The exit status is the same with or without `--json`:

| Exit status | Code | Meaning |
| --: | :-- | :-- |
| 0 | | done |
| 1 | `internal` | an unforeseen error, such as running out of memory or a truncated frame; a traceback is on standard error |
| 2 | | the command line is invalid; usage is printed, never JSON |
| 3 | `inputs` | the frames cannot be stacked: missing or mismatched calibration frames, too few usable lights, or an output that already exists |
| 4 | `astrometry` | the star table cannot be used, or no plate solution is firmly supported |
| 5 | `settings` | a setting or the `--config` file cannot be used |
| 6 | `header` | a required FITS header is missing |
| 7 | `io` | a file or folder cannot be read or written, is not a FITS or XISF file, or the disk is full |

Ctrl-C stops any command except `subexpert-history`, removes its temporary files and exits with status 130, without printing JSON. This can take a few seconds while frames in progress finish. SIGTERM (143) and, outside Windows, closing the terminal (129) do the same.

## Claude Code plugin

This repository is also a plugin marketplace for [Claude Code](https://code.claude.com/docs). The plugin holds the skill file below, not the tool: the skill asks before it installs the tool.

```bash
claude plugin marketplace add EtalonWorks-Support/SubExpert
claude plugin install subexpert@etalonworks
```

Then start a new session, or run `/reload-plugins` in an open one, and ask Claude to stack your frames. To update the plugin:

```bash
claude plugin marketplace update etalonworks
claude plugin update subexpert@etalonworks
```

The plugin has no version number yet, so each new commit on `main` counts as an update. Updating the plugin does not update the tool: see [Install](../README.md#install).

## The skill file

[`plugin/skills/subexpert/SKILL.md`](../plugin/skills/subexpert/SKILL.md) teaches an AI agent how to use these tools: which calibration masters to use, what to ask you first, when to warn about scaled darks, and how to read the results.

[All documentation](README.md)
