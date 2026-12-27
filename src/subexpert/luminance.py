# Copyright 2026 EtalonWorks LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""subexpert-luminance: combine the broadband masters of one run into a synthetic luminance with the best signal to noise.

It writes one extra image beside nothing it replaces. Each filter is weighted by ``s / sigma^2``, where ``s`` is a star's
flux through it over its flux through the reference filter and ``sigma`` the filter's sky noise, both measured on the
masters: no filter curves are needed."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from astropy.io import fits

from . import __version__, history, pipeline, stars, stopping
from .names import COMMAND, LUMINANCE
from .publishing import publish_all

NAME = "SynthLum"       # the FILTER of what it writes, and the ending of its files
_LUMINANCE = ("lum", "l", "luminance")
_BROADBAND = _LUMINANCE + ("clear", "red", "r", "green", "g", "blue", "b", "v", "r'", "g'", "i'")
_PARTLY = 32            # mask bit: not every filter covers the pixel
_NO_DATA = 8            # subexpert's
_MIN_STARS = 5
_STAR_SNR = 20          # in every filter, for a star to measure the flux ratios on
_SAME_STAR_PX = 3.0
_NOISE_LAG = 5          # px between the pixels differenced for the sky noise, past what resampling correlates
_GRID_KEYS = ("NAXIS1", "NAXIS2", "CTYPE1", "CTYPE2", "CRVAL1", "CRVAL2", "CRPIX1", "CRPIX2", "CD1_1", "CD1_2",
              "CD2_1", "CD2_2", "PC1_1", "PC1_2", "PC2_1", "PC2_2", "CDELT1", "CDELT2")
_KINDS = ("", "_variance", "_coverage", "_mask")
_NOTE = ("the weights give the best signal to noise for a star of the field's typical colour; an object of another colour "
         "enters with other proportions, and the star width depends a little on colour")
_EXITS = {"ok": (0, "done"), "internal": (1, "anything unforeseen"), "usage": (2, "the command line cannot be read"),
          "inputs": (3, "a report or master cannot be used, too few stars, or an output exists"),
          "settings": (5, "an option's value or combination cannot be used"), "io": (7, "a file cannot be read or written")}


class LuminanceError(ValueError):
    """The masters cannot be combined; ``code`` names the kind of failure."""

    def __init__(self, message: str, code: str = "inputs"):
        super().__init__(message)
        self.code = code


def _say(message: str) -> None:
    print(f"{LUMINANCE}: {message}", file=sys.stderr, flush=True)


def _read(path: Path) -> np.ndarray:
    data = fits.getdata(path, memmap=False)
    if data is None or data.ndim != 2:
        raise LuminanceError(f"{path} holds no two-dimensional image")
    return data


def _beside(path: Path, kind: str) -> Path:
    other = path.with_name(f"{path.stem}{kind}.fits")
    if not other.is_file():
        raise LuminanceError(f"{other} is missing: a master needs its variance, coverage and mask")
    return other


def _chosen(report: Path, filters) -> tuple[str, dict, list]:
    """The object's name, each chosen filter's master and the filters left out."""
    if filters is not None and (len(filters) < 2 or len(set(filters)) != len(filters)):
        raise LuminanceError("--filters must name at least two different filters", "settings")
    try:
        content = json.loads(report.read_text())
        listed, obj = content["filters"], str(content["object"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LuminanceError(f"{report} is not a {COMMAND} report: {error}") from error
    if filters is None:
        filters = [name for name in listed if name.strip().lower() in _BROADBAND]
        if len(filters) < 2:
            raise LuminanceError(f"fewer than two filters of the report are known to be broadband ({', '.join(listed)}); "
                                 "name the ones to combine with --filters", "settings")
    unknown = [name for name in filters if name not in listed]
    if unknown:
        raise LuminanceError(f"the report has no filter {', '.join(unknown)}; it has {', '.join(listed)}", "settings")
    paths, grid = {}, None
    for name in filters:
        # beside the report first: a listed path can be relative to the folder subexpert ran in
        path = report.parent / Path(listed[name]["master"]).name
        if not path.is_file():
            path = Path(listed[name]["master"])
        if not path.is_file():
            raise LuminanceError(f"no {name} master at {listed[name]['master']} or beside the report")
        header = fits.getheader(path)
        size = (header.get("NAXIS1"), header.get("NAXIS2"))
        for kind in _KINDS[1:]:
            beside = fits.getheader(_beside(path, kind))
            if (beside.get("NAXIS1"), beside.get("NAXIS2")) != size:
                raise LuminanceError(f"{_beside(path, kind)} is not of its master's size")
        if header.get("PSFMATCH"):
            raise LuminanceError(f"{path} is a matched file, whose noise is correlated: combine the original masters")
        if header.get("SYNTHLUM"):
            raise LuminanceError(f"{path} is a synthetic luminance already")
        here = [header.get(key) for key in _GRID_KEYS]
        if grid is not None and here != grid:
            raise LuminanceError(f"{path} is not on the other masters' pixel grid: take the masters of one run")
        grid = here
        paths[name] = path
    return obj, paths, [name for name in listed if name not in paths]


def _nearest(found: stars.Stars, x: float, y: float) -> int | None:
    if not found.x.size:
        return None
    i = int(np.argmin(np.hypot(found.x - x, found.y - y)))
    return i if np.hypot(found.x[i] - x, found.y[i] - y) <= _SAME_STAR_PX else None


def _sky_noise(image: np.ndarray) -> float:
    """The robust standard deviation of the sky from differences of pixels ``_NOISE_LAG`` apart, which stars are too few
    to move and smooth emission (a galaxy, a nebula, a gradient) does not reach."""
    differences = np.concatenate([(image[::2, _NOISE_LAG:] - image[::2, :-_NOISE_LAG]).ravel(),
                                  (image[_NOISE_LAG:, ::2] - image[:-_NOISE_LAG, ::2]).ravel()])
    differences = differences[np.isfinite(differences)]
    if not differences.size:
        return float("nan")
    spread = np.median(np.abs(differences - np.median(differences)))
    return float(1.4826 * spread / np.sqrt(2))


def _fluxes(image: np.ndarray, x: np.ndarray, y: np.ndarray, radius: int, noise: float, saturated: np.ndarray):
    """Each star's flux inside ``radius``, above the median of the ring around it; NaN where the aperture or ring runs off
    the image or holds no data or a saturated pixel."""
    outer = 2 * radius
    yy, xx = np.mgrid[-outer:outer + 1, -outer:outer + 1]
    flux = np.full(len(x), np.nan)
    for i, (cx, cy) in enumerate(zip(x, y)):
        ix, iy = int(round(cx)), int(round(cy))
        if ix < outer or iy < outer or ix + outer >= image.shape[1] or iy + outer >= image.shape[0]:
            continue
        here = (slice(iy - outer, iy + outer + 1), slice(ix - outer, ix + outer + 1))
        cut, r = image[here], np.hypot(xx + ix - cx, yy + iy - cy)
        inside, ring = r <= radius, (r > 1.5 * radius) & (r <= outer)
        if not np.isfinite(cut[inside]).all() or saturated[here][inside].any() or not np.isfinite(cut[ring]).any():
            continue
        total = float(np.sum(cut[inside] - np.nanmedian(cut[ring])))
        if total > _STAR_SNR * noise * np.sqrt(inside.sum()):
            flux[i] = total
    return flux


def _measure(paths: dict) -> tuple[dict, str, int]:
    """Each filter's flux ratio to the reference, sky, sky noise and star width, from the stars the filters share; the
    reference filter; and the number of stars."""
    detected, sky, noise, images, saturated = {}, {}, {}, {}, {}
    for name, path in paths.items():
        image = _read(path).astype(np.float32)
        images[name] = image
        detected[name] = stars.resolved(stars.detect(image))
        sky[name] = detected[name].sky
        noise[name] = _sky_noise(image)
        mask_path = _beside(path, "_mask")
        mask_header = fits.getheader(mask_path)
        saturated[name] = _read(mask_path) & int(mask_header.get("MASKSAT", 1)) > 0
        if not noise[name] > 0:
            raise LuminanceError(f"{name}: the master has no sky noise to weigh it by")
        _say(f"{name}: {len(detected[name].x)} stars, sky noise {noise[name]:.3g}")
    lum = [name for name in paths if name.strip().lower() in _LUMINANCE]
    first = lum[0] if lum else max(paths, key=lambda n: len(detected[n].x))
    found = detected[first]
    if len(found.x) < _MIN_STARS:
        raise LuminanceError(f"{first}: {len(found.x)} stars found, too few to measure the filters against each other")
    # one aperture for every filter, wide enough for the widest stars, so a ratio of fluxes is not a ratio of widths
    widest = max(float(np.median(d.fwhm)) for d in detected.values() if d.fwhm.size)
    radius = max(int(np.ceil(1.5 * widest)), 4)
    # stars with no neighbour inside the ring, and none saturated nearby
    everyone_x = np.concatenate([found.x, found.saturated_x])
    everyone_y = np.concatenate([found.y, found.saturated_y])
    alone = np.array([np.sort(np.hypot(everyone_x - x, everyone_y - y))[1:2].min(initial=np.inf) > 2 * radius
                      for x, y in zip(found.x, found.y)], bool)
    x, y = found.x[alone], found.y[alone]
    flux = {name: _fluxes(images[name], x, y, radius, noise[name], saturated[name]) for name in paths}
    good = np.all([np.isfinite(f) for f in flux.values()], axis=0)
    if good.sum() < _MIN_STARS:
        raise LuminanceError(f"only {int(good.sum())} stars are unsaturated, alone and clear in every filter; "
                             f"{_MIN_STARS} are needed")
    ratios = {name: float(np.median(flux[name][good] / flux[first][good])) for name in paths}
    widths = {}
    for name in paths:
        matched = [i for i in (_nearest(detected[name], a, b) for a, b in zip(x[good], y[good])) if i is not None]
        if not matched:
            raise LuminanceError(f"{name}: none of the shared stars is found in it, so its star width is unknown")
        widths[name] = float(np.median(detected[name].fwhm[matched]))
    # the luminance filter if there is one, else the filter with the most signal to noise
    reference = first if lum else max(paths, key=lambda n: ratios[n] / noise[n])
    return ({name: {"scale": ratios[name] / ratios[reference], "sigma": noise[name], "sky": sky[name],
                    "fwhm_px": widths[name]} for name in paths}, reference, int(good.sum()))


def _combine(paths: dict, measured: dict, reference: str):
    """The weighted mean, its variance, coverage and mask. Each master is brought to the reference's scale and sky, so a
    filter missing from a pixel leaves no step there. A pixel a filter has without a variance (from one frame) is made
    from the other filters; where none has a variance, from those that have the pixel, with no variance."""
    total = weight = spread = coverage = bits = count = bare = bare_weight = None
    for name, path in paths.items():
        m = measured[name]
        image = _read(path).astype(np.float32)
        variance = _read(_beside(path, "_variance")).astype(np.float32)
        finite = np.isfinite(image)
        present = finite & np.isfinite(variance)
        v = np.float32(m["weight"])
        on_scale = np.where(finite, (image - np.float32(m["sky"])) / np.float32(m["scale"])
                            + np.float32(measured[reference]["sky"]), 0)
        squared = np.where(present, v * v * variance / np.float32(m["scale"] ** 2), 0)
        here = _read(_beside(path, "_coverage"))
        mask = _read(_beside(path, "_mask")).astype(np.uint8) & ~np.uint8(_NO_DATA)
        if total is None:
            total, weight, spread = v * on_scale * present, v * present, squared
            bare, bare_weight = v * on_scale, v * finite
            coverage, bits, count = here.astype(np.int32), mask, present.astype(np.int16)
        else:
            total += v * on_scale * present
            weight += v * present
            spread += squared
            bare += v * on_scale
            bare_weight += v * finite
            coverage += here
            bits |= mask
            count += present
    covered = bare_weight > 0
    with np.errstate(invalid="ignore", divide="ignore"):
        image = np.where(count > 0, total / weight, np.where(covered, bare / bare_weight, np.nan)).astype(np.float32)
        variance = np.where(count > 0, spread / weight ** 2, np.nan).astype(np.float32)
    bits |= np.where(covered, 0, _NO_DATA).astype(np.uint8)
    bits |= np.where((count > 0) & (count < len(paths)), _PARTLY, 0).astype(np.uint8)
    return image, variance, coverage.astype(np.int16 if coverage.max() < 2 ** 15 else np.int32), bits


def _header(paths: dict, measured: dict, reference: str, sharpness: float) -> fits.Header:
    header = fits.getheader(paths[reference])
    # what describes the reference's own frames and would be wrong of the sum
    for key in ("DARKSCL", "DARKSRC", "DARKHOW", "LOCNORM", "SHARPWT", "EXPOSURE"):
        header.remove(key, ignore_missing=True)
    header["FILTER"] = NAME
    header["SYNTHLUM"] = (True, "synthetic luminance: see SLFILTn and SLWGTn")
    header["SLREF"] = (reference, "filter whose flux scale and sky this has")
    header["SLSHARP"] = (sharpness, "sharpness factor of the filter weights")
    header["SWCREATE"] = f"{COMMAND} {__version__}"
    headers = [fits.getheader(path) for path in paths.values()]
    if all("TOTALEXP" in h for h in headers):
        header["TOTALEXP"] = (sum(float(h["TOTALEXP"]) for h in headers), "[s] summed exposure of the frames combined")
    if all("EGAIN" in h and "NCOMBINE" in h for h in headers) and "EGAIN" in header:
        # the frames of the reference's gain that would have this sum's ratio of signal to shot noise
        shot = sum((m["weight"] / m["scale"]) ** 2 * m["scale"] / (float(h["EGAIN"]) * 65535 * float(h["NCOMBINE"]))
                   for h, m in zip(headers, measured.values()))
        header["NCOMBINE"] = (max(int(round(1 / (shot * float(header["EGAIN"]) * 65535))), 1),
                              "frames for EGAIN to give the gain")
    for i, (name, m) in enumerate(measured.items(), 1):
        header[f"SLFILT{i}"] = (name, "filter combined")
        header[f"SLWGT{i}"] = (round(m["weight"], 6), "its part of the result, a typical star's")
        header[f"SLSCL{i}"] = (round(m["scale"], 6), "a typical star's flux over the reference's")
        header[f"SLSIG{i}"] = (float(f"{m['sigma']:.6g}"), "[adu/65535] its sky noise")
        header[f"SLFWHM{i}"] = (round(m["fwhm_px"], 3), "[px] its star width")
    return header


def run(*, report, out, filters=None, sharpness: float = 0.0) -> dict:
    """Combine the broadband masters of the subexpert ``report`` (or those named by ``filters``) into ``out``."""
    report, out = Path(report), Path(out)
    if not 0 <= sharpness <= 1:
        raise LuminanceError("--sharpness must be from 0 to 1", "settings")
    obj, paths, left_out = _chosen(report, None if filters is None else list(filters))
    stem = f"{pipeline._safe(obj)}_{NAME}"
    report_file = out / f"{pipeline._safe(obj)}_synthlum_report.json"
    targets = [out / f"{stem}{kind}.fits" for kind in _KINDS] + [report_file]
    existing = [p for p in targets if p.exists()]
    if existing:
        raise LuminanceError(f"{existing[0]} exists; nothing is overwritten")

    measured, reference, n_stars = _measure(paths)
    narrowest = min(m["fwhm_px"] for m in measured.values())
    for m in measured.values():
        m["weight"] = (m["scale"] / m["sigma"]) ** 2 * (narrowest / m["fwhm_px"]) ** (2 * sharpness)
    total = sum(m["weight"] for m in measured.values())
    for m in measured.values():
        m["weight"] /= total
    if left_out:
        _say(f"left out: {', '.join(left_out)}")
    for name, m in measured.items():
        _say(f"{name}: a typical star {m['scale']:.3f} of {reference}'s, stars {m['fwhm_px']:.2f} px wide, "
             f"weight {m['weight']:.3f}")

    image, variance, coverage, mask = _combine(paths, measured, reference)
    header = _header(paths, measured, reference, sharpness)
    mask_header = header.copy()
    mask_header.remove("BUNIT", ignore_missing=True)
    for bit, key, meaning in pipeline.MASK_KEYS:
        mask_header[key] = (bit, meaning)
    mask_header["MASKPART"] = (_PARTLY, "bit: not every filter covers it")
    variance_header = header.copy()
    variance_header["BUNIT"] = "(adu/65535)**2"
    coverage_header = header.copy()
    coverage_header["BUNIT"] = "frames"
    widths = stars.resolved(stars.detect(np.nan_to_num(image, nan=float(np.nanmedian(image))))).fwhm
    result = {"object": obj, "source_report": str(report), "report": str(report_file), "reference": reference,
              "sharpness": sharpness, "stars_used": n_stars, "left_out": left_out,
              "master": str(targets[0]), "variance": str(targets[1]), "coverage": str(targets[2]),
              "mask": str(targets[3]), "median_noise": float(np.sqrt(np.nanmedian(variance))) if np.isfinite(variance).any() else None,
              "fwhm_px": round(float(np.median(widths)), 3) if widths.size else None,
              "note": _NOTE,
              "filters": {name: {"master": str(paths[name]), **{k: m[k] for k in
                                 ("scale", "sigma", "fwhm_px", "weight")}} for name, m in measured.items()}}
    # a typical star in the sky's noise, over the reference alone, the filters' star widths apart
    result["predicted_snr_gain"] = round(float(
        measured[reference]["sigma"] / np.sqrt(sum((m["weight"] * m["sigma"] / m["scale"]) ** 2
                                                   for m in measured.values()))), 3)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out, prefix=".luminance-") as temporary:
        temporary = Path(temporary)
        for target, data, kind_header in zip(targets, (image, variance, coverage, mask),
                                             (header, variance_header, coverage_header, mask_header)):
            fits.writeto(temporary / target.name, data, kind_header)
        (temporary / report_file.name).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        publish_all((temporary / target.name, target) for target in targets)
    return result


def _description() -> dict:
    return {"command": LUMINANCE,
            "purpose": "combine the broadband masters of one run into a synthetic luminance, weighted by each filter's "
                       "measured signal and noise",
            "inputs": {"--report": f"the report of a {COMMAND} run; the masters are taken from it or from beside it",
                       "--out": "folder; nothing is overwritten",
                       "--filters": "the filters to combine, two or more (default: the report's broadband ones; "
                                    "narrowband only when named)",
                       "--sharpness": "0 to 1: how much narrower stars raise a filter's weight (default 0: noise alone)",
                       "--json": "print the report as one JSON object; progress goes to standard error"},
            "outputs": [f"{{object}}_{NAME}.fits", f"{{object}}_{NAME}_variance.fits", f"{{object}}_{NAME}_coverage.fits",
                        f"{{object}}_{NAME}_mask.fits", "{object}_synthlum_report.json"],
            "mask_bits": {"1, 2, 4": "as in the masters, set where any filter has them",
                          "8": "no filter covers the pixel", str(_PARTLY): "not every filter covers it"},
            "note": _NOTE,
            "exit_statuses": {str(status): meaning for status, meaning in _EXITS.values()}}


class _Describe(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        print(json.dumps(_description(), indent=2))
        parser.exit()


def _summary(result: dict) -> str:
    lines = [f"{name}: weight {f['weight']:.3f}, stars {f['fwhm_px']:.2f} px" for name, f in result["filters"].items()]
    if result["left_out"]:
        lines.append(f"left out: {', '.join(result['left_out'])}")
    lines.append(f"signal to noise of a typical star over {result['reference']} alone, predicted from the sky noise: "
                 f"{result['predicted_snr_gain']:.2f} times; stars {result['fwhm_px']} px")
    lines += [f"written: {result['master']}", f"report: {result['report']}", f"note: {result['note']}"]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog=LUMINANCE, description=__doc__.split(": ", 1)[1].split("\n")[0])
    parser.add_argument("--describe", action=_Describe, nargs=0, help="print the interface as JSON and stop")
    parser.add_argument("--report", required=True, help=f"the report of a {COMMAND} run")
    parser.add_argument("--out", required=True, help="folder for the combined files; nothing is overwritten")
    parser.add_argument("--filters", nargs="+", metavar="NAME", help="the filters to combine (default: the broadband ones)")
    parser.add_argument("--sharpness", type=float, default=0.0,
                        help="0 to 1: how much narrower stars raise a filter's weight (default 0)")
    parser.add_argument("--json", action="store_true", help="print the report as one JSON object")
    parser.add_argument("--project", help="the project folder whose history this goes in (default: the nearest "
                                          "history in the output folder or above it, else a new one there)")
    parser.add_argument("--note", action="append", metavar="TEXT", help="why this was done so, kept in the history")
    args = parser.parse_args(argv)
    args.record = {}
    with history.recorded(history.locate(args.out, args.project), LUMINANCE,
                          sys.argv[1:] if argv is None else argv, args.note) as record:
        args.record = record
        record["settings"] = {k: v for k, v in vars(args).items() if k not in ("record", "describe")}
        record["exit"] = _run(args)
    return record["exit"]


def _run(args) -> int:
    try:
        with stopping.tidily():
            result = run(report=args.report, out=args.out, filters=args.filters, sharpness=args.sharpness)
    except LuminanceError as error:
        return _fail(args, error.code, str(error))
    except OSError as error:
        return _fail(args, "io", str(error))
    except Exception as error:  # noqa: BLE001 - --json answers with its one object whatever goes wrong
        return _fail(args, "internal", f"{type(error).__name__}: {error}")
    args.record.update(inputs={"report": args.report, "filters": list(result["filters"])},
                       outputs=[result["master"], result["variance"], result["coverage"], result["mask"],
                                result["report"]])
    print(json.dumps({"status": "ok", **result}) if args.json else _summary(result))
    return 0


def _fail(args, code: str, message: str) -> int:
    args.record["error"] = {"code": code, "message": message}
    _say(message)
    if args.json:
        print(json.dumps({"status": "error", "code": code, "message": message}))
    return _EXITS[code][0]


if __name__ == "__main__":
    sys.exit(main())
