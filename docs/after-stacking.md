# After stacking

These optional commands work on finished masters. They write new files and never change the masters. Each accepts `--describe`, which prints its interface, and `--json`, which prints its report.

## Matching star sizes between filters

`subexpert-match` blurs the masters of the filters you choose until their stars have the same shape, so that stars in a colour image have no coloured rims.

```bash
subexpert-match --report masters/M_74_report.json --filters Red Green Blue --out matched/
```

Leave luminance out of `--filters` to keep it sharp.

**Matched files are for pictures, not for measurement.** Blurring loses detail, correlates the noise of neighbouring pixels and changes the point spread function (PSF), so do not use them for photometry or PSF modelling. Their headers carry `PSFMATCH = T`, and `subexpert-match` will not match them again.

### How it works

The other filters are matched to the one with the widest stars, or to the one named with `--target`. Each master is convolved with a kernel fitted to the two filters' stars, which matches the whole PSF, including its wings and elongation. A kernel is never negative and sums to 1, so it cannot sharpen or cause ringing, and it preserves flux.

If blurring alone cannot bring a filter to the target, for example when the two are elongated differently, the target is also blurred slightly and the run says by how much. If one kernel per filter does not match the whole field, several are used and blended. `--grid` sets how many in each direction.

Blurring cannot remove wings. If a sharper filter has wider wings than the target, such as a halo from its optics or filter, the run and the report (`matched: false`) say so and give the reason. Saturated star cores are clipped before matching, so their colours are not matched.

At least five bright, unsaturated, isolated stars are needed.

### Output

- `{master}_matched.fits`, the matched master.
- `{master}_matched_variance.fits` and `{master}_matched_mask.fits`, if the master has a variance and mask.
- `{master}_matched_kernels.fits`, the kernels.
- `{object}_match_report.json`, with each filter's star width and ellipticity before and after.

The variance is that of each pixel on its own. Because neighbouring pixels are correlated, the noise of a sum over many pixels is higher than those variances suggest, by up to `noise_area_factor` in the report. In the mask, bits 1, 2 and 4 spread with the blur, and bit 16 marks pixels whose kernel reached an area without data. No coverage map is written, because a frame count does not describe a blurred pixel.

## Synthetic luminance

`subexpert-luminance` combines the broadband filters of one run into one image that uses the light of all of them. Its signal to noise is usually higher than that of the luminance filter alone.

```bash
subexpert-luminance --report masters/M_74_report.json --out synthlum/
```

It uses the report's broadband filters (luminance, clear, red, green, blue, V, r', g', i', and their one-letter names) and lists those it leaves out. `--filters` selects two or more filters instead, and can include narrowband. A luminance filter is not required. All masters must come from one run, and matched files are refused.

**Weights.** Each filter is weighted by `s / sigma^2`. Here `s` is a star's flux through the filter divided by its flux through the reference filter, measured on stars that all the filters share. The reference is luminance, or otherwise the filter with the highest signal to noise. `sigma` is the filter's sky noise, measured from differences between neighbouring sky pixels so that a galaxy or nebula does not inflate it. These weights are best for a star of the field's typical colour. Objects of another colour, or that shine mostly in emission lines, gain less, and could in principle have a lower signal to noise than in one filter alone.

**Star size.** Stars often differ in width between filters, and the combined star is a weighted mix. `--sharpness` (0 to 1, default 0) multiplies each filter's weight by `(best width / width)^(2 x sharpness)`, which trades signal to noise for narrower stars. On two test targets, 0.5 narrowed stars by about 1% for up to 4% less signal to noise, and 1 narrowed them by 1 to 2.5% for up to 6% less.

**Gain.** On two test targets (L, R, G and B), compared with luminance alone, sky noise per pixel was about 1.3 times lower. A star's signal to noise was 1.29 and 1.14 times higher in an aperture with a radius of 1.2 star widths. The gain is smaller over larger areas, where faint stars and sky structure set the noise.

**Shape measurements.** The image mixes the filters' PSFs in proportions that depend slightly on each object's colour, so it is not necessarily better for measuring shapes. On the two test targets, the bluest and reddest stars differed in width by less than 2%.

### Output

It writes `{object}_SynthLum.fits`, with `_variance`, `_coverage` and `_mask` files, and `{object}_synthlum_report.json`. Pixel values are on the reference filter's scale and sky level. The header records:

| Keyword | Contents |
| :-- | :-- |
| `SLFILTn`, `SLWGTn`, `SLSCLn`, `SLSIGn`, `SLFWHMn` | each filter's name, weight, flux ratio, sky noise and star width |
| `SLREF`, `SLSHARP` | the reference filter and the sharpness factor |
| `TOTALEXP` | the total exposure of all the filters |
| `DATE-OBS` | that of the reference filter; there is no `EXPOSURE` |
| `EGAIN`, `NCOMBINE` | `EGAIN` × 65535 × `NCOMBINE` is the image's gain |

A pixel that some filter does not cover, or covers with only one frame, is made from the other filters and marked with mask bit 32. Its noise is higher, as the variance map shows. A pixel saturated in any filter is marked with bit 1.

`predicted_snr_gain` in the report is calculated from the sky noise. It does not include star widths or the correlation between neighbouring pixels.

## Looking at part of an image

`subexpert-region` writes a square of a frame or master as a PNG picture with statistics, so that an agent can inspect it without reading FITS:

```bash
subexpert-region --image masters/M_74_Lum.fits --radec 24.174 15.784 --size 128 --out look --json
subexpert-region --report masters/M_74_report.json --item Lum-3-3833-2661 --compare --out look --json
```

- `--pixel X Y`, `--radec RA DEC` or `--item` (a listed outlier) sets the position.
- `--compare` adds a picture of the same sky from every frame of the filter beside the master, all with the same stretch. The frames are raw, not calibrated, and resampled to the master's grid.
- `--cutout` adds the pixels as FITS, with their sky coordinates.

The statistics are of the unstretched pixels, in two blocks with the same fields: **`region`** for the extracted pixels and **`whole_image`** for the whole image. Each gives:

- the pixel counts, minimum, maximum, mean, median, standard and robust deviation, and percentiles;
- the background and its gradient;
- the stars, with their width, elongation and angle (from +x towards +y of the array), and uncertainties. At least three measurable stars are needed, and a caution is given if the stars are few or disagree.

The deviations include real structure as well as noise. On a SubExpert master, `noise_from_variance` gives the predicted noise.

## Stretched (nonlinear) copies

A linear master looks almost black until it is stretched. `subexpert-stretch` writes a stretched copy to view, share or process further:

```bash
subexpert-stretch --image masters/My_target_Ha.fits --out stretched/
```

The image may be FITS or XISF. In a floating-point XISF, pixels of exactly 0 are treated as having no data.

For each image it writes a 32-bit float FITS scaled 0 to 1 (`_stretched.fits`, with the sky coordinates), a 16-bit grey PNG (its first row is image row 0) and a `_stretched.json` with the values and checks.

| Flag | Default | Effect |
| :-- | :-- | :-- |
| `--shadows` | 2.8 | how many noise levels black lies below the darkest sky |
| `--target` | 0.25 | the grey level of the sky |
| `--curve` | `mtf` | `mtf` (midtones transfer function) shows the most faint signal; `asinh` preserves bright cores and star shapes better |
| `--link` | off | uses one curve for all the files, which keeps their relative brightness |

Gradients are not removed, and colours are not combined. Do not use a stretched image for measurement.

The report includes four checks. A failed check is a warning, and the files are still written:

- at most 0.5% of covered pixels are clipped to black;
- at most 0.01% become pure white that were not the brightest;
- the sky is within 0.005 of the target;
- every value is from 0 to 1.

It also gives the star width before and after, `black_clipped_fraction`, `bright_fraction` and `bright_tail`. The last is how far the brightest pixels stand above the bright ones: 3 or more indicates compact bright objects, which can be ordinary stars.

[All documentation](README.md)
