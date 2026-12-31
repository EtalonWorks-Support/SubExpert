# Calibration

## Flats

By default, each filter gets one flat, combined from all the nights you supply. With `--nightly-flats`, each light is divided by its own night's flat instead. A light takes the combined flat if:

- its night has no flats, or has fewer than three while another night has three or more (a warning, also in the report as `flat_warning`, names those nights);
- it has no readable time;
- any flat of its filter has no readable time.

A night runs from noon to noon by `DATE-LOC`, or by `DATE-OBS` (UTC) if that is missing. The report gives each frame's `flat_night`, which is empty for the combined flat. With `--nightly-flats`, a dry run shows which flat each night takes.

If a filter has no flats, the run stops and lists the flat sets available. Another filter's flats are never used instead.

### Matching flats to lights

A dry run with `--json` reports what you need to match flats to lights:

- `flat_sets` lists every set of flats, with its night, folders, first and last file for each filter, focus position, temperatures and camera settings. A night's flats form one set, named by its date. If the file names show two sets of one filter, each is named by date and name (`2026-09-09/M 31`).
- `light_ranges`, for each filter and night of lights, gives the first and last file, the camera's angle and focus, and the flats it would take. `not_taken` names files captured within the range that are not part of it, and `missing_numbers` lists gaps in the frame numbers. The report of a run also includes `light_ranges`.

`--flats-for 2026-09-07=2026-10-14` assigns a set of flats to one night's lights. `SET+SET` combines sets, and `Ha:NIGHT=SET` applies to one filter. The flag can be given more than once. Nights you do not name are unaffected.

### Calibration dates

The dry run, the report and the project history include `calibration_dates`: the first and last evening of the lights, bias, darks and each filter's flats, and how many days each kind of calibration frame is from the lights (nearest and farthest). SubExpert does not reject calibration frames for their age. Frames without a readable date are counted as `undated`. A master carries the date of only one of its frames, and is marked `from_master`.

## Camera checks

A run is refused if the darks or bias differ from the lights in gain, offset, binning or readout mode. A setting that no frame records is not checked. One that only some frames record counts as a difference.

A light is left out if its sensor temperature differs from the darks' by more than `temperature_tolerance`. If this removes every light of a filter, the run is refused. The temperature is not checked if the darks or any light do not record it. When lights are left out, `temperature_left_out` says how many are within 10 °C of the darks, so that [dark scaling](#darks-of-another-exposure-or-temperature) could be tried, and whether the bias frames it needs are present.

The report lists the headers that were checked and each light left out, with the reason.

## Master cache

`--cache FOLDER` keeps the master bias, darks and flats so that later runs can reuse them. A master is rebuilt if the path, size or modification time of any of its frames changes, or if NumPy or the code that builds it changes. SubExpert never clears the folder.

## Calibration masters

`subexpert-masters` builds the master bias, darks and flats without any lights, for use in later runs:

```bash
subexpert-masters --bias raw/bias --darks raw/dark --flats raw/flat --out calibration/
subexpert --lights raw/light --object "My target" --flats calibration --darks calibration --bias calibration \
    --catalogue stars/ --out masters/
```

It writes `master_bias.fits`, a `master_dark_{exposure}s.fits` for each exposure and a `master_flat_{filter}.fits` for each filter (or for each filter and night, with `--nightly-flats`). Each master records the camera settings, temperature, exposure, filter and date of its frames, so later runs can check it as they check raw frames.

A master can be used wherever a set of raw frames can, and gives the same pixels. Giving both the raw frames and the master of one set is refused. Building flats requires the bias, raw or master. A run that uses master flats and darks does not need `--bias`, unless darks are scaled.

`--describe` prints the interface and `--json` prints the result.

## Darks of another exposure or temperature

By default, a run stops if there is no dark of the lights' exposure, and lights at another temperature than the darks are left out. `--scale-darks` calibrates these lights by scaling the dark current (the dark's signal above the bias) by a factor for each light. This needs the bias, raw or master, taken at a dark's temperature. Gain, offset, binning and readout mode must still match.

- A dark with the light's own exposure and temperature is always used unscaled.
- Otherwise, SubExpert prefers a dark at the light's temperature. Among those, it prefers one of the light's exposure, then the nearest longer exposure, then the longest available.
- The factor is measured on the light itself, by comparing the sensor's hot pixels with their neighbours, so it covers both exposure and temperature. If there are too few hot pixels to measure, the ratio of the exposures is used. In that case, a light at another temperature than the dark stops the run.
- A light more than 10 °C from every dark is left out.

The report records each frame's `dark_exposure_s`, `dark_factor` and `dark_factor_from` (`hot pixels`, `exposure ratio` or `not scaled`). The master's header records `DARKSCL` (the median factor), `DARKSRC` (the exposure of most of the scaled darks) and `DARKHOW` (how the factors were found).

A warning, also in the report as `dark_warning`, is given if a dark was scaled up from a shorter exposure, a factor fell outside 0.5 to 2, a light was more than 5 °C from its dark, or a factor could not be measured.

Darks of the lights' own exposure and temperature are still the better choice, especially for measurement. Scaling adds the scaled dark's noise and does not account for amplifier glow. In tests on one cooled camera, darks of 120, 150, 240 and 300 s scaled to 180 s came within 0.05 ADU of a real 180 s dark at the median. Scaling between temperatures has been tested only on simulated darks.

[All documentation](README.md)
