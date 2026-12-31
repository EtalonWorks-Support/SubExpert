# Satellite trails and differences between frames

## Satellite trails

- **Finding.** Each registered frame is compared with the median of its filter's frames, which largely cancels the stars and the target. Straight lines in the difference are measured.
- **Recording.** The report gives each trail's end points (in the pixels of the master and of the frame), length, width and peak brightness (in units of the frame's noise).
- **Masking.** `--mask-trails` leaves a trail's pixels out of the combine, including around bright stars, and marks them in the mask file (bit 4). Without it, trails are removed only by rejection, and a trail crossing bright signal can survive.
- **Checking.** Along every 256 px of a recorded trail, the master's level and noise are compared with those on either side. The report gives a pass or fail for each trail, masked or not.

A "fail" marks a place to inspect and does not prove that the trail remains. In tests, a third to a half of the trails that were gone still failed, because of stars and sky structure along the trail. With only a few frames, the noise check can also fail because leaving a frame out raises the noise along the trail.

The search finds trails about 200 px or longer that stand clear of the noise. Fainter ones are left to rejection.

## Differences between frames

SubExpert tells satellites from moving objects by the length of the trail. A trail of at least `min_trail_length` (90 arcsec by default; the run prints it in pixels) counts as a satellite's.

Anything else that stands above the other frames by `flag_sigma`, and is not clearly a cosmic ray (too sharp to be starlight) or a hot pixel, is listed in `{object}_outliers.json`, strongest first. SubExpert does not identify the items; that is left to you or your agent. Each item has:

- an `id`, the frame, the time of mid-exposure, its position on the master and on the frame, and its RA and Dec;
- its size, length, elongation, angle, brightness, significance and likeness to a star;
- the distance to the nearest star, and `near_star`, which marks places where changes in seeing appear as differences: within three star widths of a star, or of a place that is saturated or far above the sky in most frames (such as a bright galaxy or nebula), or at a star or knot in most frames that is at least a fifth as high as the item;
- whether it touches the edge of the data, in which case its length covers only the visible part;
- `lineup`: items in other frames of the same filter that fit one object moving at a steady rate, with the rate and direction. This needs at least three frames. Only each filter's 300 strongest items away from stars are tried, and the list says how many were not;
- `removed`: whether it was removed;
- `in_stack`: whether its pixels are in the master (`yes`, `no` or `partly`).

### Removal

**By default, listed items away from stars are removed from the master.** Only the item's pixels in that frame are left out. Items near a star are mostly seeing changes and are left to rejection. Removal never takes a pixel's last frame, and if it leaves two frames or fewer, rejection leaves them in.

| Flag | Effect |
| :-- | :-- |
| `--keep-flagged` | keeps every listed item |
| `--keep-outlier ID` | keeps one item |
| `--remove-outlier ID` | removes one item, even near a star |
| `--no-flag-outliers` | turns off both the list and the removal |

`--keep-outlier` and `--remove-outlier` can be given more than once, or as `keep_outliers` and `remove_outliers` lists in the config file. Write the new run to a new folder.

A streak long enough to be a satellite's, but missed by the trail search, is also removed. It is not a list item, but `long_streaks` gives its id, which `--keep-outlier` accepts.

To measure a moving object, use the single frames. Objects fainter than the noise, or moving less than about a star width between frames, can be missed. SubExpert does not track and stack moving objects.

## Small stacks

Each filter needs at least three frames. If `min_weight` alone would leave fewer, the best of the frames below that weight are kept, with a warning.

[All documentation](README.md)
