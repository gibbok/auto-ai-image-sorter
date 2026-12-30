"""Discover and prepare small previews. Only export opens files for writing."""

import os
import shutil
import sys
from collections import deque
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path

import numpy as np
from PIL import ExifTags, Image, ImageOps
from PIL.ExifTags import Base as Tag

SIZE = 256
FORMATS = ("JPEG", "PNG")
EXIF_DATES = (
    (Tag.DateTimeOriginal, Tag.OffsetTimeOriginal, Tag.SubsecTimeOriginal),
    (Tag.DateTimeDigitized, Tag.OffsetTimeDigitized, Tag.SubsecTimeDigitized),
    (Tag.DateTime, Tag.OffsetTime, Tag.SubsecTime),
)


@dataclass(frozen=True)
class Photo:
    path: Path
    taken: float


def discover(source: Path) -> list[Path]:
    if not source.is_dir():
        raise ValueError(f"Source is not a directory: {source}")
    return sorted(
        p
        for p in source.rglob("*")
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and not p.is_symlink() and p.is_file()
    )


def capture_time(image: Image.Image, path: Path) -> float:
    try:
        exif = image.getexif()
        details = exif.get_ifd(ExifTags.IFD.Exif)
        for tag, offset, subsec in EXIF_DATES:
            raw = details.get(tag, exif.get(tag))
            if not isinstance(raw, str):
                continue
            zone = details.get(offset, exif.get(offset, ""))
            fraction = str(details.get(subsec, exif.get(subsec, ""))).strip()[:6]
            micros = int(fraction.ljust(6, "0")) if fraction.isdecimal() else 0
            for suffix in (zone, "") if zone else ("",):
                try:
                    fmt = "%Y:%m:%d %H:%M:%S" + ("%z" if suffix else "")
                    taken = datetime.strptime(raw.strip() + suffix, fmt)
                    return taken.replace(microsecond=micros).timestamp()
                except (ValueError, TypeError, OverflowError, OSError):
                    continue
    except (OSError, ValueError, TypeError, SyntaxError):
        pass
    return path.stat().st_mtime


def load(path: Path) -> tuple[Photo, np.ndarray]:
    with Image.open(path, formats=FORMATS) as image:
        # JPEG uses the decoder's 1/2, 1/4 or 1/8 scale. PNG needs full decoding.
        image.draft("RGB", (SIZE, SIZE))
        photo = Photo(path, capture_time(image, path))
        side = min(image.size)
        x, y = (image.width - side) / 2, (image.height - side) / 2
        preview = image.resize(
            (SIZE, SIZE),
            Image.Resampling.BILINEAR,
            box=(x, y, x + side, y + side),
            reducing_gap=2,
        )
        oriented = ImageOps.exif_transpose(preview).convert("RGB")
        return photo, np.asarray(oriented).transpose(2, 0, 1)


def previews(
    paths: list[Path], workers: int, batch_size: int, limit: int
) -> Iterator[tuple[Photo, np.ndarray]]:
    # Preserve discovery order even if loaders finish out of order.
    remaining = iter(paths)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        window = min(limit, max(2 * batch_size, workers))
        pending = deque((p, pool.submit(load, p)) for p in islice(remaining, window))
        while pending:
            path, job = pending.popleft()
            try:
                result = job.result()
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                print(f"Skipping {path} ({exc})", file=sys.stderr)
            else:
                limit -= 1
                yield result
            if len(pending) < limit and (p := next(remaining, None)) is not None:
                pending.append((p, pool.submit(load, p)))


def check_output(source: Path, output: Path) -> None:
    if output == source or output in source.parents:
        raise ValueError("Output cannot be the source or its parent.")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Choose a new or empty output directory.")


def export(photos: list[Photo], output: Path) -> dict[Photo, Path]:
    copies = {}
    output.mkdir(parents=True, exist_ok=True)
    width = max(4, len(str(len(photos))))
    for i, photo in enumerate(sorted(photos, key=lambda p: (p.taken, p.path)), 1):
        prefix = f"{i:0{width}d}"
        name = f"{prefix}_{photo.path.name}"
        if len(os.fsencode(name)) > 255:
            name = prefix + photo.path.suffix
        # Exclusive creation also protects existing files and symlinks after preflight.
        with photo.path.open("rb") as src, (output / name).open("xb") as dst:
            info = os.fstat(src.fileno())
            shutil.copyfileobj(src, dst, length=1024 * 1024)
            dst.flush()
            os.utime(dst.fileno(), ns=(info.st_atime_ns, info.st_mtime_ns))
        copies[photo] = output / name
    return copies
