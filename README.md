# SubExpert: an agent-first calibration and stacking tool

> **Work in progress.** SubExpert is not released yet. Commands, settings, output formats and results may still change.

`subexpert` is a command-line tool that calibrates and stacks one target's raw monochrome frames into linear masters, one per filter. It is designed to be run by AI agents as well as people: it takes flags and files, reports results as JSON, and is safe to run again.

## Why

- **Unattended work.** Stacking is a long, repeatable job with only a few real decisions. An agent can run it, check the result and try again.
- **Control.** Every setting that shapes the result can be chosen, and is recorded in the report.
- **Linear output.** Masters stay linear, with their noise measured, ready for photometry and other measurements.

## Features

- Reads FITS and XISF frames and calibration masters, and writes FITS masters with optional [XISF](docs/usage.md#xisf) copies.
- Builds master bias, darks and flats, corrects hot pixels, and can [scale darks](docs/calibration.md#darks-of-another-exposure-or-temperature).
- Checks that darks and bias match the lights in gain, offset, binning, readout mode and sensor temperature.
- Registers every filter to one reference frame, including frames taken after a meridian flip.
- Finds [satellite trails and other differences between frames](docs/trails-and-differences.md), and can remove them.
- Matches flux and sky level, then combines weighted frames with a choice of [rejection methods](docs/settings.md#rejection).
- Adds sky coordinates (WCS) by [plate solving](docs/plate-solving.md) against a local star table.
- Can combine the broadband masters into a [synthetic luminance](docs/after-stacking.md#synthetic-luminance).
- Writes a master, variance map, coverage map and pixel mask for each filter, and one JSON report of the inputs, the settings, the frame weights and the frames left out.
- Takes settings from flags or a JSON file.
- Stacks without network access, never overwrites a file, and removes incomplete image and report files if a run fails.
- Returns a distinct [exit status](docs/agents.md) for each kind of failure.

The supported interface is the commands: their options, exit statuses, JSON output and the files they write. The Python modules are internal and may change at any time.

## Requirements and limits

- Linux, with Python 3.11 or later.
- Monochrome cameras only. Lights with a `BAYERPAT` header are refused.
- Raw frames must hold unsigned 16-bit counts, in FITS or XISF, with the [headers](docs/usage.md#headers) written by the capture software.
- All lights of a filter must have the same exposure length.
- Plate solving needs approximate pointing and pixel scale from the headers, and at least 20 matched stars.
- The satellite trail check often fails trails that have in fact been removed. Treat a "fail" as a place to inspect.
- With the default settings, four filters of 50 lights each at 26 megapixels need about 5 GB of memory and 16 GB of temporary disk. Disk use grows with the frame size and the number of lights, and is much higher with `--drizzle` or `--match-star-sizes`. `--dry-run` estimates both for your data.

## Install

From a clone of this repository:

```bash
git clone https://github.com/EtalonWorks-Support/SubExpert
cd SubExpert
pip install .          # or: uv tool install .
```

Without a clone:

```bash
uv tool install git+https://github.com/EtalonWorks-Support/SubExpert
```

To update a clone, run `git pull`, then `pip install .` or `uv tool install --reinstall .`. To update without a clone:

```bash
uv tool install --reinstall git+https://github.com/EtalonWorks-Support/SubExpert
```

To use SubExpert from Claude Code, install the [plugin](docs/agents.md#claude-code-plugin).

## First run

You need lights, flats for each filter, darks of each exposure the lights use, bias frames, and a table of the field's stars:

```bash
# field-2mass.ecsv: the 2MASS stars of the field
subexpert --lights raw/light --object "My target" --flats raw/flat --darks raw/dark --bias raw/bias \
    --catalogue field-2mass.ecsv --out masters/
```

[Running a stack](docs/usage.md) explains the inputs, including how to get the star table.

## Documentation

See the [documentation index](docs/README.md).

## Feedback, bugs and feature requests

[Open a GitHub issue](https://github.com/EtalonWorks-Support/SubExpert/issues/new/choose) and choose a form.

## License

SubExpert is licensed under the [Apache License 2.0](LICENSE). Copyright 2026 EtalonWorks LLC (see [NOTICE](NOTICE)). The license does not grant any right to the EtalonWorks name or logos. Contributions are accepted under the same license.

The star catalog files in the separate `star-catalog-v1` release are dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). They are selected and repackaged by EtalonWorks LLC from the public-domain 2MASS All-Sky Point Source Catalog, without endorsement by NASA or Caltech.

## Acknowledgments

This tool can use the 2MASS Point Source Catalog. This publication makes use of data products from the Two Micron All Sky Survey, which is a joint project of the University of Massachusetts and the Infrared Processing and Analysis Center/California Institute of Technology, funded by the National Aeronautics and Space Administration and the National Science Foundation. (Skrutskie et al. 2006, AJ 131, 1163.)

Thank you to Pleiades Astrophoto S.L. for creating the [XISF specification](https://pixinsight.com/doc/docs/XISF-1.0-spec/XISF-1.0-spec.html) and making it publicly available. SubExpert's XISF support was written independently from that specification. Pleiades Astrophoto has not reviewed or endorsed it.
