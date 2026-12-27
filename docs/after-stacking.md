# After stacking

> **Work in progress.** SubExpert is not released yet. Commands, settings, output formats and results may still change.

## Matching star sizes between filters

For colour pictures, `subexpert-match` blurs the masters of the filters you choose until their stars have one shape, so that combined colours have no rims. Nothing runs it unless you do, and it changes no master: it writes new files.

```bash
subexpert-match --report masters/M_74_report.json --filters Red Green Blue --out matched/
```

Leave luminance out of `--filters` to keep it sharp. **Matched files are for pictures, not for measurement or science:** blurring loses detail, correlates the noise of neighbouring pixels and changes the point spread function, so do not do photometry on them or model a point spread function from them. Their headers carry `PSFMATCH = T` and a comment saying so, and `subexpert-match` will not match them again.

The filter with the widest stars is matched to (`--target` names another). The whole point spread function is matched, wings and elongation with it, not the width alone: each other master is convolved with a kernel fitted to the two filters' stars. A kernel is never negative and sums to 1, so it cannot sharpen or ring, and it keeps flux. Where another filter cannot be brought to the target by blurring alone, as when two filters are elongated differently, the target is blurred a little too, and the run says by how much. Where one kernel per filter does not match every part of the field, several are used and blended (`--grid` sets how many each way).

Blurring cannot take wings away. If a sharper filter has wider wings than the target (a halo from its optics or filter, say), the report gives `matched: false` with the reason, and the screen says so too. Saturated star cores are clipped before matching, so their colours are not matched.

For each filter it writes `{master}_matched.fits`, `_matched_variance.fits`, `_matched_mask.fits` (the last two where the master has its own variance and mask; it says where not) and `_matched_kernels.fits`, and one `{object}_match_report.json` with each filter's star width and ellipticity before and after. The variance is carried through the kernels, for each pixel on its own; because neighbouring pixels are now correlated, a sum over many pixels has more noise than those variances add up to, by up to `noise_area_factor` in the report. No coverage map is written: a count of frames does not describe a blurred pixel. In the mask, bits 1, 2 and 4 spread with the blur and bit 16 marks pixels whose kernel reached where there is no data. It needs at least five bright, unsaturated stars standing alone. `--describe` prints the interface, and `--json` the report.

## Synthetic luminance

`subexpert-luminance` combines the broadband filters of one run into one extra image, so that the light of all of them counts. Its signal to noise is usually higher than the luminance filter's alone. Nothing runs it unless you do, and it changes no master.

```bash
subexpert-luminance --report masters/M_74_report.json --out synthlum/
```

It takes the filters of the report that are broadband (luminance, clear, red, green, blue, V, r', g', i', and their one-letter names) and lists those it leaves out; narrowband goes in only when you name it with `--filters`, which takes any two or more. It works without a luminance filter. All masters must come from one run, which puts them on one pixel grid, and matched files are refused.

**The weights need no filter curves.** Each filter is weighted by `s / sigma^2`: `s` is a star's flux through it over its flux through the reference filter (luminance, or else the filter with the most signal to noise), measured on stars all the filters share, and `sigma` is its sky noise, from differences of neighbouring sky pixels, which a galaxy or nebula does not inflate. A noisy or faint filter gets a small weight. These weights are the best for a star of the field's typical colour. An object of another colour, or one that shines mostly in emission lines, gets less than its own best, and could in principle get less than from one filter alone.

**Star size.** Filters often have stars of different widths, and the combined star is their weighted mix. `--sharpness` (0 to 1, default 0) means what it does between frames: each filter's weight is also multiplied by `(best width / width)^(2 x sharpness)`. It trades a little signal to noise for narrower stars. On two targets 0.5 narrowed them by about 1% for up to 4% less signal to noise, and 1 by 1 to 2.5% for up to 6% less, so the default is 0.

**What it gained** on the two targets measured (L, R, G and B), against luminance alone: sky noise per pixel about 1.3 times lower, and a star's signal to noise 1.29 and 1.14 times higher in an aperture 1.2 star widths in radius. The gain shrinks over larger areas, where faint stars and sky structure that every filter sees set the noise. Measure it on your own data rather than assuming a figure.

**What it is not.** A higher signal to noise does not make it a better image for measuring shapes: the filters' point spread functions are mixed, in proportions that depend a little on each object's colour. On the two targets the bluest and the reddest stars differed in width by under 2%.

It writes `{object}_SynthLum.fits` with `_variance`, `_coverage` and `_mask` beside it, and `{object}_synthlum_report.json`. A pixel value is on the reference filter's scale and sky level, so a star of typical colour reads as it does there. The header lists the filters (`SLFILTn`), their weights (`SLWGTn`), flux ratios (`SLSCLn`), sky noise (`SLSIGn`) and star widths (`SLFWHMn`), the reference (`SLREF`) and the sharpness factor (`SLSHARP`). `TOTALEXP` sums every filter's exposure; `DATE-OBS` is the reference filter's, and there is no `EXPOSURE`. `EGAIN` times 65535 times `NCOMBINE` is the image's gain. A pixel that some filter does not cover, or covers with one frame only, is made from the others and marked with mask bit 32; its noise is higher, as the variance map says. A pixel saturated in any filter is marked with bit 1. `--describe` prints the interface, and `--json` the report. `predicted_snr_gain` there is computed from the sky noise, not measured on stars, and leaves out star widths and the correlation between neighbouring pixels.

## Looking at a piece of an image

Agents cannot read FITS. `subexpert-region` hands a square of a frame or master back as a PNG picture, with statistics:

```bash
subexpert-region --image masters/M_74_Lum.fits --radec 24.174 15.784 --size 128 --out look --json
subexpert-region --report masters/M_74_report.json --item Lum-3-3833-2661 --compare --out look --json
```

The place is `--pixel X Y`, `--radec RA DEC`, or `--item` (a listed outlier). `--compare` adds one picture of the same sky from every frame of the filter beside the master, on one stretch; `--cutout` adds the pixels as FITS with their sky coordinates. The statistics are of the unstretched pixels, in two blocks of the same fields: **`region`** is of the extracted pixels only, **`whole_image`** of the whole image they came from. Each gives the pixel counts, minimum, maximum, mean, median, standard and robust deviation, percentiles, the background and its gradient, and the stars with their width, elongation and angle (with uncertainties; none where fewer than three stars can be measured, with the reason; a caution where the stars are few or disagree). The angle is of the long axis, from +x towards +y of the array. The scatter figures include structure; on a SubExpert master, `noise_from_variance` is the predicted noise. The frames of a comparison are raw, not calibrated, resampled to the master's grid, and say so. `--describe` prints the interface.

## Stretched (nonlinear) copies

A master is linear: it looks almost black until it is stretched. `subexpert-stretch` writes a stretched copy to look at, share or work on, and never changes the linear file:

```bash
subexpert-stretch --image masters/My_target_Ha.fits --out stretched/
```

The image may be FITS or XISF. In a floating point XISF, a pixel of exactly 0 is taken to have no data.

For each image it writes a 32-bit float FITS from 0 to 1 (`_stretched.fits`, which keeps the sky coordinates), a 16-bit grey PNG (first row is image row 0) and a `_stretched.json` with the values and checks. Black and the curve are worked out from the image: black is `--shadows` noise levels (default 2.8) below the darkest sky, and the sky comes out at the `--target` grey (default 0.25). `--curve mtf` (default, the midtones transfer function) shows faint signal most; `--curve asinh` keeps bright cores and star shapes better. Each file is stretched on its own; `--link` gives all the files one curve, which keeps their relative brightness (no colour combination is done). Gradients are not removed, and a stretched image is not for measurement.

The report passes or fails four checks: at most 0.5% of covered pixels clipped to black, at most 0.01% made pure white that were not the brightest, the sky within 0.005 of the target, and every value from 0 to 1. A failed check is a warning; the files are written. It also gives `black_clipped_fraction`, `bright_fraction`, `bright_tail` (how far the brightest pixels stand above the bright ones: 3 or more says there are compact bright things, which stars alone can cause) and the star width before and after.

[All documentation](README.md)
