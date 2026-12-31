# Running a stack

`subexpert` calibrates one target's raw monochrome lights and stacks them into one linear master per filter, all on the same pixel grid. It needs:

- lights;
- flats for each filter;
- darks of each exposure the lights use;
- bias frames;
- a table of the field's stars.

[Calibration masters](calibration.md#calibration-masters) can be used in place of raw flats, darks and bias.

```bash
# field-2mass.ecsv: the 2MASS stars of the field
subexpert --lights raw/light --object "My target" --flats raw/flat --darks raw/dark --bias raw/bias \
    --catalogue field-2mass.ecsv --out masters/
```

Only files directly inside a folder are read, not those in its subfolders. If no light matches `--object`, the error message lists the frame types and objects that the light folders do contain.

## The star table

`--catalogue` takes either a table of the field or a folder of the all-sky catalogue.

**A table of the field** can be in any format Astropy reads, and should cover a cone slightly wider than the frame. Use the [2MASS Point Source Catalog](https://irsa.ipac.caltech.edu/Missions/2mass.html), with the columns `ra`, `dec` and `j_m` (from IRSA) or `RAJ2000`, `DEJ2000` and `Jmag` (from VizieR). UCAC4 and Gaia DR3 columns are also accepted.

**The all-sky catalogue** comes in six bands of declination. `subexpert-fetch` downloads the bands you need:

```bash
subexpert-fetch --out stars/ --latitude 45
subexpert-fetch --out stars/ --bands n00 n30
subexpert-fetch --out stars/ --all
subexpert ... --catalogue stars/
```

`--latitude` (south is negative) selects the bands containing sky that rises at least 20 degrees above your horizon. `--min-altitude` changes that angle.

| Band | Declination | Size |
| :-- | :-- | --: |
| `s90` | -90 to -60 | 0.08 GB |
| `s60` | -60 to -30 | 0.20 GB |
| `s30` | -30 to 0 | 0.26 GB |
| `n00` | 0 to 30 | 0.25 GB |
| `n30` | 30 to 60 | 0.19 GB |
| `n60` | 60 to 90 | 0.07 GB |

If the field reaches into a band you do not have, SubExpert names the band and the command that downloads it. A dry run makes the same check.

The bands come from the [star catalogue release](https://github.com/EtalonWorks-Support/SubExpert/releases/tag/star-catalog-v1) (version 1.0), which holds up to 3,000 stars per square degree. Another source can be given with `--url` and `--sha256`. The catalogue has its own version number, which the run report records. SubExpert reads catalogue format 1 and refuses any other. The layout is described in [`catalogue.py`](../src/subexpert/catalogue.py).

`subexpert-fetch` checks each file's SHA-256, overwrites nothing and skips files that are already there. If a download fails, the bands already checked are kept, and running the command again fetches the rest. It accepts `--json`, and its exit statuses are 0 (done), 1 (unforeseen error), 2 (invalid command line), 5 (unusable address, checksum or location) and 7 (download or file error). It is the only command that uses the network.

## Headers

Lights need `IMAGETYP`, `OBJECT`, `DATE-OBS`, `RA`, `DEC`, an exposure, a pixel scale and a gain, and `FILTER` if a filter was used. If one of the headers below is missing, SubExpert uses the alternative:

| Missing | Used instead |
| :-- | :-- |
| `EXPOSURE` | `EXPTIME` |
| `SCALE` (arcsec per pixel, lights) | 206.265 × `XPIXSZ` (µm, the binned pixel) / `FOCALLEN` (mm) |
| `ANGLE` (camera angle, lights) | the rotation [found from the stars](frame-alignment.md) |
| `EGAIN` (electrons per ADU of the stored 16-bit counts, lights) | `--egain VALUE`, which also overrides the header |

Substitutions are shown in the run's output and listed in the report under `header_sources`. The input files are never changed.

`RA` and `DEC` are read as degrees. Values written as `hours:minutes:seconds` and `degrees:minutes:seconds`, with colons or spaces and with or without seconds, are converted. If the comment on the `RA` header states a unit, such as `[h]`, `(hours)` or `[deg]`, that unit is used.

A calibration master that lacks a camera setting recorded in the lights (gain, offset, binning or readout mode) is accepted with a warning and listed in the report under `calibration_match.unverified`. A master that records a different value is refused.

## FITS input

FITS files must end in `.fit`, `.fits` or `.fts`. They may be compressed with gzip (`.gz`) or with `fpack` tile compression (`.fz`, or inside a file with an ordinary FITS name). If the primary header holds no image, the first image extension is read. If a compressed file sits beside an uncompressed file of the same name, only the uncompressed file is read.

A file that cannot be read ends the run with exit status 7 and a message naming the file.

## What a run writes

For each filter:

| File | Contents |
| :-- | :-- |
| `{object}_{filter}.fits` | the master, scaled 0 to 1, with a TAN WCS (and SIP distortion terms if the field is curved); NaN where no frame covers |
| `_variance.fits` | the variance of each pixel |
| `_coverage.fits` | the number of frames combined in each pixel |
| `_mask.fits` | bit flags: 1, saturated in a frame covering the pixel; 2, replaced as a hot pixel in more than half of those frames; 4, masked as a satellite trail in a frame; 8, no frame left |

The headers give the units (`BUNIT`), the total exposure of the frames combined (`TOTALEXP`) and the software version (`SWCREATE`).

For the whole run:

- `{object}_report.json` records each frame's weight and rejected fraction, the frames left out and why, and the astrometric residual.
- `{object}_outliers.json` lists the [differences between frames](trails-and-differences.md).
- The [history](history.md) gains an entry.

Nothing is overwritten.

The report begins with `schema`, its format number (now 1), and `tool_version`, the version of SubExpert that wrote it. The format number increases when a key is removed, is renamed or changes meaning. New keys do not increase it, so programs should ignore keys they do not know.

## XISF

**Input.** Lights, flats, darks, bias and calibration masters may be `.xisf` files. Their FITS keywords are read in the same way as a FITS header. Files must be single-file (monolithic) XISF, compressed or not, and only the first image is read, which must be monochrome. If an `.xisf` file and a FITS file have the same name, only the FITS file is read.

**Output.** `--xisf`, on `subexpert` and `subexpert-masters`, also writes each master as XISF beside the FITS file, including the autocrop and drizzle images. The variance, coverage, mask and weight files are written as FITS only. The XISF copy is linear 32-bit float with the same keywords and pixel values, except that:

- pixels no frame covers are 0 instead of NaN;
- a master flat is scaled to lie within 0 to 1. When it is read back, its mean is restored to 1.

The stated range is 0 to 1, but a few bright star cores can be above 1.

`subexpert-stretch` also reads XISF. `subexpert-match` and `subexpert-region` read only FITS, so `subexpert-region --compare` does not work with XISF lights.

[All documentation](README.md)
