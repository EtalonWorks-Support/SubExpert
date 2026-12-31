# How SubExpert aligns frames

Before frames can be combined, each star must fall on the same pixel in all of them. This page explains how SubExpert does that, and the limits of the method.

## Summary

- One frame is chosen as the reference, and **every frame of every filter is matched to it**, so the masters of all filters share one pixel grid.
- Frames are matched **by the stars in them**, not by plate solving each frame.
- Each frame gets its own fit, which is **projective** if at least 20 stars match and affine otherwise.
- Each frame is **resampled once**, straight onto the reference grid.
- A frame whose stars cannot be matched well enough is **left out**, and the report says why.

## 1. Finding the stars

Stars are found on calibrated frames, after bias, dark, flat and hot pixel correction.

- The sky background is measured over a coarse mesh and subtracted.
- A lightly smoothed copy of the frame is searched for connected groups of pixels well above its noise.
- Each star's position is its **weighted centre**: the average position of the light around it, weighted by a soft circular window that is recentred and resized a few times. This places a star to a fraction of a pixel.
- Saturated stars are not used for alignment, because a clipped, flat-topped star has a poorly defined centre.
- Detections much narrower than the frame's stars, such as cosmic rays and remaining hot pixels, are dropped.

Up to 2,000 of the brightest usable stars are kept from each frame.

## 2. Choosing the reference frame

SubExpert samples a few frames of each filter to find the one that shows the most stars. In that filter, it considers the frames that show nearly as many stars as the richest one, and takes the one with the narrowest stars.

`--reference-filter NAME` sets the filter. The frame is still chosen as above. The report names the reference filter and frame.

## 3. Matching a frame to the reference

First, SubExpert finds a rough position:

- The camera angle in the two frames' `ANGLE` headers gives the rotation between them, so frames taken after a meridian flip match like any others. Both directions of rotation are tried. If either frame has no `ANGLE`, the rotation is found instead from the shapes of triangles of the brightest stars.
- The shift is found by voting: every pairing of the brightest stars suggests an offset, and the offset suggested most often wins. This handles large dithers and pointing that drifted between nights.

Then the fit is refined in steps. In each step every reference star is paired with the nearest star in the frame, pairs that are too far apart are dropped, and the fit is calculated again from the rest. The allowed distance tightens from 12 pixels to 2. The first steps use an affine fit, and the later ones a projective fit when at least 20 stars match.

Because the vote compares the brightest unsaturated stars of each frame, a frame can be left out if it saturates about 100 more stars than the reference, or about 100 fewer.

## 4. Affine and projective fits

An **affine** transformation can shift, rotate, scale and shear. Straight lines stay straight and parallel lines stay parallel.

A **projective** transformation does all of that and also allows the slight keystone shape that appears when one image plane is tilted against another, so parallel lines may converge.

Because each frame has its own fit, small differences in scale between filters or frames are also corrected.

## 5. Resampling

The fit says where each pixel of the reference grid falls in the frame. The value there is interpolated from the surrounding frame pixels with a Lanczos-3 kernel.

- Each frame is resampled **once**, directly from its calibrated pixels.
- A sharp kernel like this can leave dark rings around stars. Where its negative lobes would remove a large part of the value, SubExpert uses only the positive ones.
- Where a frame does not cover the reference grid, it contributes nothing.
- Interpolation correlates the noise of neighbouring pixels.

With `--drizzle`, the drizzled master is built with the same fits from the calibrated frames' own pixels, not from the resampled frames.

## 6. Frames that do not fit

A frame is left out if it or the reference has too few stars, if fewer than 10 stars can be matched, or if the matched stars remain more than 1 pixel apart (root mean square). The report lists each such frame under `excluded` with the reason. A filter needs at least three frames that match, or the run stops.

For each frame used, the report records:

- `transform`: the fit, as a 3 by 3 matrix that maps reference pixel positions to frame pixel positions;
- `residual_px`: the root mean square distance, in pixels, between the matched stars after the fit.

The [history](history.md) also keeps each frame's residual, and `subexpert-history` shows the range for each filter, leaving out the reference frame.

Most of the residual usually comes from uncertainty in the measured star centres, not from a poor fit, so frames with faint or bloated stars have higher values. Compare it only between frames of the same filter. It does not affect weights or rejection.

## 7. Plate solving

[Plate solving](plate-solving.md) does **not** align the frames. It is used once, on the reference frame, to give the masters sky coordinates (WCS). If the field is curved, the coordinates include distortion terms (SIP). An error in the plate solution affects only those coordinates, not the pixels.

## Limits

- **Curved distortion is not corrected between frames.** Optical distortion curves straight lines, which a projective fit cannot correct. The distortion largely cancels when two frames point almost the same way, but less so after a large dither, a change of framing between nights or a meridian flip. Stars near the corners may then match less well than those near the centre. On five test targets, this widened stars by less than 0.1% in every part of the frame. The effect can be larger with a wider field or a much larger change of framing.
- **The 1 pixel limit is an average** over the matched stars. Some parts of the frame may fit less well.
- **The masters keep the reference frame's distortion.** The distortion terms in the header describe it, but the pixels are not corrected.
- **All frames in a run must be the same size.**

[All documentation](README.md)
