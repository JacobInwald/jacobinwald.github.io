"""Prepares photos for the web before they are added to an article."""

import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

MAX_SIDE = 2000
QUALITY = 82

register_heif_opener()  # iPhone photos


def add_photo(data: bytes, filename: str, folder: Path) -> Path:
    """Save a photo as WebP: upright, at most MAX_SIDE pixels, and without metadata.

    Metadata is dropped because phones record where a photo was taken.
    Raises ValueError if the data isn't an image.
    """
    try:
        with Image.open(BytesIO(data)) as source:
            animated = getattr(source, "is_animated", False)
            photo = source.copy() if not animated else source
            output = BytesIO()
            if animated:
                photo.save(output, "WEBP", save_all=True, quality=QUALITY, exif=b"", xmp=b"")
            else:
                photo = ImageOps.exif_transpose(photo)
                photo = photo.convert("RGBA" if photo.has_transparency_data else "RGB")
                photo.thumbnail((MAX_SIDE, MAX_SIDE))
                photo.save(output, "WEBP", quality=QUALITY, exif=b"", xmp=b"")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError("That file isn't a photo the editor can read") from error

    folder.mkdir(parents=True, exist_ok=True)
    path = unused_path(folder, Path(filename).stem)
    path.write_bytes(output.getvalue())
    return path


def unused_path(folder: Path, name: str) -> Path:
    stem = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "photo"
    path = folder / f"{stem}.webp"
    number = 2
    while path.exists():
        path = folder / f"{stem}-{number}.webp"
        number += 1
    return path
