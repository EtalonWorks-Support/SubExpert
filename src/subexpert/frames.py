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

"""Raw frames as capture software writes them: 16-bit FITS or XISF, selected by the ``IMAGETYP``, ``OBJECT`` and ``FILTER`` headers."""

import contextlib
import re
import warnings
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from astropy.io import fits

from . import xisf

FULL_SCALE = 65535.0
_FITS = (".fit", ".fits", ".fts")
_SUFFIXES = (*_FITS, ".xisf")
_PACKED = (".gz", ".fz")   # what may follow a FITS file's suffix: gzip, and fpack's tile compression
# cards of an empty primary header that describe it, not the image in the extension
_OF_THE_FILE = re.compile(r"SIMPLE|BITPIX|NAXIS\d*|EXTEND|BZERO|BSCALE|BLANK|PCOUNT|GCOUNT|CHECKSUM|DATASUM|COMMENT|HISTORY|")
_UNIT = re.compile(r"[\[(]\s*(h|hr|hrs|hour|hours|deg|degs|degree|degrees)\s*[\])]", re.IGNORECASE)
_MOST_SHOWN = 8   # kinds of frame a "no lights" message names
_PASSED_ON = set()   # warnings of file reading already passed on, so that a set of frames says each once


class PixelError(ValueError):
    """A frame whose pixels are not the camera's own unsigned 16-bit counts."""


class FrameError(OSError):
    """A file that cannot be read as a frame; the message names it."""


@dataclass(frozen=True)
class RawFrame:
    path: Path
    header: fits.Header
    filled: dict = field(default_factory=dict)   # header -> where its value came from, where the file has none

    @property
    def filter_name(self) -> str:
        return str(self.header.get("FILTER", "")).strip()


def is_xisf(path) -> bool:
    return Path(path).suffix.lower() == ".xisf"


def _unpacked(path) -> Path:
    """``path`` without the suffix of its compression."""
    path = Path(path)
    return path.with_suffix("") if path.suffix.lower() in _PACKED else path


def stem(path) -> str:
    """A frame file's name without its suffixes: ``a`` for ``a.fits`` and for ``a.fits.gz``."""
    return _unpacked(path).stem


def _is_frame_file(path: Path) -> bool:
    suffix = _unpacked(path).suffix.lower()
    return suffix in _SUFFIXES if path.suffix.lower() not in _PACKED else suffix in _FITS


@contextlib.contextmanager
def _named(path):
    """Raise whatever goes wrong in reading ``path`` as one line that names it. Warnings said on the way are passed on
    when the file is read, and dropped when it is not."""
    with warnings.catch_warnings(record=True) as said:
        try:
            yield
        except (FrameError, xisf.XisfError):   # they name the file themselves
            raise
        except KeyError as error:
            raise FrameError(f"{path}: cannot be read: the header has no {error.args[0]}") from error
        except (OSError, EOFError, ValueError, TypeError, IndexError, zlib.error, fits.VerifyError) as error:
            raise FrameError(f"{path}: cannot be read: {' '.join(str(error).split())[:200]}") from error
    for w in said:
        if (key := (w.category, str(w.message))) not in _PASSED_ON:
            _PASSED_ON.add(key)
            warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)


def _image_hdu(hdus):
    """The HDU that holds the image: the primary one, or where that is empty, as in a tile-compressed file, the first
    image extension that holds data."""
    if hdus[0].header.get("NAXIS"):
        return hdus[0]
    return next((h for h in hdus[1:] if h.is_image and h.header.get("NAXIS")), hdus[0])


def read_header(path) -> fits.Header:
    """The header of the image in a FITS or XISF file. For an image in an extension, the cards an empty primary header
    holds beside it are kept."""
    if is_xisf(path):
        return xisf.read_header(path)
    with _named(path):
        return _fits_header(path)


def _fits_header(path) -> fits.Header:
    with fits.open(path) as hdus:
        hdu = _image_hdu(hdus)
        header = hdu.header.copy()
        if hdu is not hdus[0]:
            for key in ("XTENSION", "PCOUNT", "GCOUNT"):
                header.remove(key, ignore_missing=True)
            for card in hdus[0].header.cards:
                if card.keyword not in header and not _OF_THE_FILE.fullmatch(card.keyword):
                    header.append(card)
    return header


def _sexagesimal(text) -> float | None:
    """``"d:m:s"`` or ``"d m s"`` (the seconds may be left out) as a number; None where ``text`` is not one."""
    text = str(text).strip()
    parts = [p for p in re.split(r"[: ]+", text.lstrip("+-")) if p]
    if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts[:-1]) or not re.fullmatch(r"\d+(\.\d*)?", parts[-1]):
        return None
    first, *rest = (float(p) for p in parts)
    if any(part >= 60 for part in rest):
        return None
    value = first + sum(part / 60 ** i for i, part in enumerate(rest, 1))
    return -value if text.startswith("-") else value


def _coordinates(header) -> dict:
    """Put ``RA`` and ``DEC`` into degrees where they are written as sexagesimal (RA in hours), or where the card states
    that RA is in hours. A plain number without a stated unit is taken as degrees."""
    filled = {}
    for key in ("RA", "DEC"):
        if key not in header:
            continue
        unit = _UNIT.search(header.comments[key])
        hours = key == "RA" and unit is not None and unit[1].lower().startswith("h")
        in_degrees = unit is not None and unit[1].lower().startswith("d")
        value = header[key]
        split = _sexagesimal(value) if isinstance(value, str) else None
        if split is not None:
            as_hours = key == "RA" and not in_degrees
            if (as_hours and not 0 <= split < 24) or abs(split) > (90 if key == "DEC" else 360):
                continue
            header[key] = (split * 15 if as_hours else split, "[deg]")
            filled[key] = f"{'hours' if as_hours else 'degrees'}:minutes:seconds"
        elif hours:
            try:
                number = float(value)
            except (ValueError, TypeError):
                continue
            if not 0 <= number < 24:
                continue
            header[key] = (number * 15, "[deg]")
            filled[key] = "a value in hours"
    return filled


def _positive(header, key) -> float | None:
    try:
        value = float(header[key])
    except (KeyError, ValueError, TypeError):
        return None
    return value if np.isfinite(value) and value > 0 else None


def _fill(header) -> dict:
    """Put into ``header`` what it lacks and another of its cards states, as some capture programs write it, and its
    coordinates in degrees; returns where each value came from. A card that is there is replaced only by the same
    coordinate in degrees. The file is not touched."""
    filled = _coordinates(header)
    if "EXPOSURE" not in header and "EXPTIME" in header:
        header["EXPOSURE"] = header["EXPTIME"]
        filled["EXPOSURE"] = "EXPTIME"
    elif "EXPOSURE" in header and header.comments["EXPOSURE"] == xisf.FROM_EXPTIME:  # the XISF reader did it
        filled["EXPOSURE"] = "EXPTIME"
    focal, pixel = _positive(header, "FOCALLEN"), _positive(header, "XPIXSZ")
    if "SCALE" not in header and focal and pixel:  # XPIXSZ (um) is of the binned pixel; FOCALLEN is in mm
        header["SCALE"] = 206.265 * pixel / focal
        filled["SCALE"] = "FOCALLEN and XPIXSZ"
    return filled


def read_pixels(path) -> np.ndarray:
    """The pixels of a FITS or XISF file as it states them."""
    if is_xisf(path):
        return xisf.read(path)[0]
    with _named(path), fits.open(path) as hdus:
        data = _image_hdu(hdus).data
        if data is None:
            raise FrameError(f"{path}: cannot be read: there is no image in this file")
    return data


def _listed(folder: Path) -> list[Path]:
    """The frames of a folder. A compressed file beside the same file uncompressed, and an XISF file beside a FITS file
    of its name, are that file's copies, not second frames."""
    return _without_copies([p for p in folder.iterdir()
                            if _is_frame_file(p) and not p.name.startswith(".")])  # a Mac's "._" companions


def _without_copies(paths: list[Path]) -> list[Path]:
    """``paths`` without those that are another's copy in the same folder."""
    packed = lambda p: p.suffix.lower() in _PACKED
    taken = {p.resolve() for p in paths if not packed(p)}
    kept = []
    for p in sorted(paths, key=lambda p: (packed(p), str(p))):  # the uncompressed file first, then .fz before .gz
        if packed(p):
            if (name := p.resolve().with_suffix("")) in taken:
                continue
            taken.add(name)
        kept.append(p)
    paths = sorted(kept)
    fits_named = {(p.resolve().parent, stem(p)) for p in paths if not is_xisf(p)}
    return [p for p in paths if not (is_xisf(p) and (p.resolve().parent, p.stem) in fits_named)]


def _paths(sources) -> list[Path]:
    """The frame files of ``sources`` (files, or folders searched one level deep), sorted, each once."""
    paths = []
    for source in map(Path, sources):
        paths += _listed(source) if source.is_dir() else [source]
    # named one by one, as a shell's pattern does, a file and its copy are still one frame
    found, seen = [], set()
    for path in sorted(set(_without_copies(paths))):
        if (resolved := path.resolve()) not in seen:  # one file given twice, spelled two ways
            seen.add(resolved)
            found.append(path)
    return found


def scan(sources, *, imagetyp: str, obj: str | None = None) -> list[RawFrame]:
    """The frames of one type among ``sources`` (files, or folders searched one level deep), sorted by path."""
    found = []
    _PASSED_ON.clear()   # once for this set of frames, not once for the life of the process
    for path in _paths(sources):
        with _named(path):
            header = xisf.read_header(path) if is_xisf(path) else _fits_header(path)
            if _type(header) != imagetyp:
                continue
            if obj is not None and str(header.get("OBJECT", "")).strip() != obj:
                continue
            found.append(RawFrame(path, header, _fill(header)))
    return found


def what_is_there(sources) -> str:
    """For a message about frames that were not found: how many files of each ``IMAGETYP`` ``sources`` hold, and of
    which ``OBJECT`` for those called lights, and what files were not read for their suffix."""
    kinds = Counter()
    for path in _paths(sources):
        header = read_header(path)
        kind = str(header.get("IMAGETYP", "")).strip()
        obj = str(header.get("OBJECT", "")).strip()
        if not kind:
            kinds["without IMAGETYP"] += 1
        else:
            kinds[f"{kind!r} of {obj!r}" if "LIGHT" in kind.upper() and obj else repr(kind)] += 1
    said = [f"{n} {kind}" for kind, n in kinds.most_common(_MOST_SHOWN)]
    if len(kinds) > _MOST_SHOWN:
        said.append("...")
    others = Counter(p.suffix.lower() or "without a suffix" for source in map(Path, sources) if source.is_dir()
                     for p in source.iterdir() if p.is_file() and not p.name.startswith(".") and not _is_frame_file(p))
    said += [f"{n} {suffix} file{'s' if n > 1 else ''} not read" for suffix, n in others.most_common(3)]
    return f"; found {', '.join(said)}" if said else ""


def folders_only(sources) -> str:
    """For a message about frames that were not found: each of ``sources`` that holds folders and no frame, since only
    the files directly in a folder are read. Empty where there is none."""
    said = []
    for source in map(Path, sources):
        if source.is_dir() and not _listed(source):
            inside = sorted(p.name for p in source.iterdir() if p.is_dir() and not p.name.startswith("."))
            if inside:
                shown = ", ".join(inside[:3]) + (", ..." if len(inside) > 3 else "")
                said.append(f"{source} holds no frames, only folders ({shown}): give the folders that hold them")
    return "".join(f"; {s}" for s in said)


def _type(header) -> str:
    """``IMAGETYP`` in one word: capture programs also write "Light Frame", "Flat Field" and the like."""
    return str(header.get("IMAGETYP", "")).strip().upper().removesuffix(" FRAME").removesuffix(" FIELD")


def is_master(header) -> bool:
    """Whether a frame is a calibration master built by ``subexpert-masters``."""
    return _type(header).startswith("MASTER ")


def read_raw(path) -> np.ndarray:
    """The frame's pixels as stored ADU (``uint16``)."""
    data = read_pixels(path)
    if data.ndim != 2:
        raise PixelError(f"{path} is not a monochrome frame of two dimensions")
    if data.dtype != np.uint16:  # anything else is converted only when no value changes
        if data.dtype.kind == "f":
            raise PixelError(f"{path} has floating point pixels, not a camera's raw counts")
        if data.size and (data.min() < 0 or data.max() > FULL_SCALE):
            raise PixelError(f"{path} has pixel values that do not fit in 16 bits")
    return data.astype(np.uint16)


def to_unit(adu: np.ndarray) -> np.ndarray:
    return adu.astype(np.float32) / np.float32(FULL_SCALE)


def read_data(path) -> np.ndarray:
    """The frame's pixels as ``float32`` in the 0 to 1 scale (ADU / 65535)."""
    return to_unit(read_raw(path))
