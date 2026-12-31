# Settings

Each setting has a flag and can also be set in a JSON file given with `--config`. A flag overrides the file. A run prints each setting's current value beside its default, and the report records the values used.

| Setting (config key) | Flag | Default | What it does |
| :-- | :-- | :-- | :-- |
| `egain` | `--egain` | 0 | electrons per ADU of the stored 16-bit counts, in place of the lights' `EGAIN` header; 0: use the header |
| `mask_trails` | `--mask-trails` | false | leave the satellite trails found in each frame out of the combine |
| `local_normalization` | `--local-normalization` | off | `off`, `plane` or `quadratic`: match each frame's sky to the quietest night's ([gradients](#gradients-that-differ-between-nights)) |
| `reference_filter` | `--reference-filter` | auto | filter that provides the reference frame; by default, the one with the most stars |
| `rejection` | `--rejection` | `noise-model` | `noise-model`, `winsorized` (winsorized sigma clipping) or `none` |
| `reject_sigma` | `--reject-sigma` | 4 | rejection threshold in standard deviations |
| `signal_term` | `--signal-term` | 0.5 | `noise-model`: tolerated change in bright signal, as a fraction of that signal |
| `protect_peak_sigma` | `--protect-peak-sigma` | 50 | `noise-model`: stars at least this many sky σ high are never clipped |
| `protect_radius_fwhm` | `--protect-radius-fwhm` | 2 | `noise-model`: radius protected around such a star, in FWHM |
| `scale_darks` | `--scale-darks` | false | if no dark has a light's exposure or temperature, scale another ([darks](calibration.md#darks-of-another-exposure-or-temperature)) |
| `hot_sigma` | `--hot-sigma` | 5 | master dark pixels this many sigma above the dark's median are replaced |
| `temperature_tolerance` | `--temperature-tolerance` | 2 | degrees C a light or the bias may differ from the darks |
| `sharpness` | `--sharpness` | 0 | 0 to 1: how much narrower stars raise a frame's weight |
| `filter_sharpness` | `--filter-sharpness` | none | `NAME=F`: one filter's own sharpness factor |
| `match_star_sizes` | `--match-star-sizes` | false | choose each filter's factor to bring star sizes together |
| `nightly_flats` | `--nightly-flats` | false | use each light's own night's flat |
| `flats_for` | `--flats-for` | none | `[FILTER:]NIGHT=SET[+SET]`: the flats used for a night's lights |
| `autocrop` | `--autocrop` | false | also write each master cropped to the well-covered rectangle |
| `drizzle` | `--drizzle` | off | `off`, `auto` or a scale from 1 to 3: also write a drizzled master |
| `drizzle_pixfrac` | `--drizzle-pixfrac` | 0 | drop size as a fraction of an input pixel, up to 1; 0: chosen automatically |
| `flag_outliers` | `--no-flag-outliers` | true | list the differences between frames and remove those away from stars |
| `flag_sigma` | `--flag-sigma` | 5 | sigma above the noise for an item to be listed |
| `min_trail_length` | `--min-trail-length` | 90 | length in arcsec from which a trail counts as a satellite's; 0: every trail found does |
| `keep_flagged` | `--keep-flagged` | false | keep every listed item in the master |
| `keep_outliers` | `--keep-outlier` | none | ids of listed items to keep |
| `remove_outliers` | `--remove-outlier` | none | ids of listed items to remove |
| `min_weight` | `--min-weight` | 0.05 | leave out a frame whose weight is below this fraction of its filter's best |
| `max_fwhm` | `--max-fwhm` | 0 | leave out a frame whose stars are wider than this many times its filter's median; 0: no limit |
| `max_eccentricity` | `--max-eccentricity` | 0 | leave out a frame whose stars exceed this eccentricity; 0: no limit |

```json
{"rejection": "noise-model", "signal_term": 0.25}
```

## Rejection

`noise-model`, the default, is recommended. It allows for seeing that changes between frames: using each frame's measured star width, it lets a sharper frame stand higher at a star's peak, and a broader one in its wings, before treating the difference as an outlier. It does not touch the cores of bright stars, and on bright signal it removes only large excesses. A trail crossing a galaxy or star can therefore remain unless you use `--mask-trails` ([satellite trails](trails-and-differences.md)).

`winsorized` estimates each pixel's spread from its own frames. It does not use the signal term or star protection.

`none` rejects nothing, which is useful for seeing what rejection changes. Listed items are still removed unless you use `--keep-flagged`.

## Frame weights and frame limits

A frame's weight is `1 / noise²`, where the noise is its sky noise on the common flux scale. This gives the deepest master. With `sharpness` above 0, the weight is also multiplied by `(best width / width)^(2 × sharpness)`, where width is the frame's star width, measured on bright stars it shares with the filter's best frame. At 1, the weight is proportional to `1 / (noise × width)²`, which favours a sharper master over a deeper one. The report gives each frame's weight and star width, and the master's header gives the factor (`SHARPWT`).

For every frame, the report gives the star width (`fwhm_px`), `eccentricity` (the median over bright stars; 0 is round) and `relative_snr` (1 for the filter's best frame). A frame left out by `min_weight`, `max_fwhm` or `max_eccentricity` is listed under `excluded` with the reason and its measurements, which are relative to the full set of frames.

Noise makes the stars in faint frames measure as slightly elongated, so check a few reports before choosing `max_eccentricity`.

## Star sizes across filters

If stars are wider in one filter than in another, they have coloured rims when the masters are combined. Two flags reduce this by weighting:

- `--filter-sharpness NAME=F` gives one filter its own sharpness factor.
- `--match-star-sizes` chooses every filter's factor to bring the masters' star widths as close as weighting allows. No filter is weighted to be wider. A filter set with `--filter-sharpness` keeps its factor and the others are matched to its width. For the rest, matching replaces `sharpness`.

On real frames in four filters, `--match-star-sizes` closed about a third of the gap. [`subexpert-match`](after-stacking.md#matching-star-sizes-between-filters) matches stars more closely, by blurring.

For each filter, the report gives `star_size`: the factor, the predicted width at 0 and at that factor, the width measured on the master, and the noise relative to factor 0. `star_size_ratio` is the widest divided by the narrowest.

## Autocrop

Registered frames leave uneven edges. With `autocrop`, each filter also gets `{object}_{filter}_autocrop.fits`, cropped to the largest upright rectangle that at least half the frames of every filter cover (found to 4 px). The rectangle is the same for all filters. The sky coordinates are adjusted, and `CROPX0` and `CROPY0` give its origin in the full master, counted from 0. The full master and its variance, coverage and mask are still written.

## Drizzle

With `drizzle`, each filter also gets two files, made with the [drizzle](https://github.com/spacetelescope/drizzle) library from the calibrated frames' own pixels:

- `{object}_{filter}_drizzle.fits`, the master on a finer grid;
- `{object}_{filter}_drizzle_weight.fits`, the amount of data that reached each output pixel.

Hot pixels, rejected pixels and masked trails are left out. Surface brightness is preserved, so a star's summed flux is `scale²` times as large.

`--drizzle 2` sets the scale, which can be anything from 1 to 3. `--drizzle auto` follows the advice in the report and writes nothing if that is scale 1, although a dry run still lists the files. `--drizzle-pixfrac` sets the drop size. At 0, SubExpert uses the smallest value from 0.6 to 1 that keeps the weight even enough, or 1 if none does. If the weight is still uneven, the master is written with a warning, on screen and in the report.

Every run's report includes `drizzle_advice` for each filter, whether or not you drizzle:

- **1** if stars are at least 3 px wide, there are fewer than 15 frames, the frames are not dithered by sub-pixel amounts, or they cover the finer grid too unevenly;
- **2** if stars are narrower than 2 px;
- **1.5** otherwise.

**Expect a small gain.** On simulated stars 1.5 px wide in 30 dithered frames, stars measured 1.75 px with 2x drizzle, 1.78 px in the ordinary master and 1.90 px with drizzle at scale 1.

## Gradients that differ between nights

`--local-normalization plane` (or `quadratic`) matches each frame's sky to a reference with a smooth surface, before rejection and combining. The reference is the mean of up to 20 of the quietest frames from the quietest night. The surface is fitted to the difference between the frame and the reference, so stars and nebulae present in both are not mistaken for sky. A frame that overlaps the reference only in a narrow strip gets a simpler surface, down to a single constant.

The master keeps the reference's own gradient, which you can remove in later processing. Each frame's flux scale is still a single number. The report lists the reference frames and each frame's surface.

[All documentation](README.md)
