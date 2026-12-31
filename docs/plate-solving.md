# Plate solving and its accuracy

The masters get their sky coordinates from a plate solution of the reference frame. Plate solving does not [align the frames](frame-alignment.md), so an error in the solution affects the coordinates in the header and not the pixels.

A solution needs at least 20 matched stars. The approximate pointing and scale come from the headers; there is no blind solving. If the stars do not firmly support a solution, the run stops with exit status 4.

## Accuracy

SubExpert was tested on simulated frames with star position noise like that of real frames (0.4 pixel). Of the frames with 20 or more stars in common with the star table, 93% were solved. In all 1,836 solutions accepted, at least 95% of the paired stars were correct, so no field was placed in the wrong part of the sky.

The table shows how many solutions had a median error above 0.2 pixel, or an error above 1 pixel anywhere in the frame. Most of these had few or badly spread stars.

| Simulated frames | Solutions above those limits | Their median error (px) | Their largest error (px): typical (worst) | Share with a warning |
| :-- | --: | --: | --: | --: |
| ordinary | 49 of 825 (6%) | 0.23 | 0.5 (0.7) | 84% |
| stars only in the middle | 74 of 458 (16%) | 0.24 | 0.5 (0.9) | 50% |
| lens distortion, up to 20 pixels at the corners | 56 of 553 (10%) | 0.26 | 1.1 (4.0) | 41% |

## The warning

If fewer than 35 stars match or the fit is loose, SubExpert prints a warning and records it in the report (`astrometry.warning`). As the table shows, a less accurate solution does not always produce a warning. About 6% of the solutions within the limits also produced one.

[All documentation](README.md)
