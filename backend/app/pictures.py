"""One picture per device, such as the car, shown on its page and lit by what the device is doing.

Kept beside the photo library but apart from it: these never join the slideshow, and a cut-out PNG
keeps its transparency. They are the household's own pictures, stored on Home Assistant only.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from . import panel_lock
from .photos import ALLOWED_CONTENT_TYPES, MAX_PHOTO_BYTES, MAX_PHOTO_PIXELS
from .storage import data_file

SLOTS = (
    "car", "house", "climate", "laundry", "vacuum", "fridge", "battery", "purifier",
    "adguard", "meter", "morning",
)
BOX = (1600, 1000)
# Shown until the household adds its own; removing its own brings this back.
DEFAULTS = Path(__file__).parent / "default_pictures"

router = APIRouter(prefix="/api/pictures")


def _path(slot: str) -> Path:
    if slot not in SLOTS:
        raise HTTPException(404, "There is no picture with that name")
    return Path(data_file("pictures")) / f"{slot}.webp"


def _shown(slot: str) -> Path:
    """The household's own picture, else the one the panel comes with, if any."""
    own = _path(slot)
    return own if own.is_file() else DEFAULTS / f"{slot}.webp"


def process(data: bytes) -> bytes:
    """Upright, trimmed to the subject when cut out, no larger than the panel needs, no metadata."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            if opened.width * opened.height > MAX_PHOTO_PIXELS:
                raise ValueError("That image is too large")
            image = ImageOps.exif_transpose(opened).convert("RGBA")
    except Image.DecompressionBombError as error:
        raise ValueError("That image is too large") from error
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("That file could not be read as an image") from error
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] == 255:
        image = image.convert("RGB")
    elif box := alpha.point(lambda value: 255 if value > 8 else 0).getbbox():
        image = image.crop(box)
    else:
        raise ValueError("That picture is empty")
    if image.width > BOX[0] or image.height > BOX[1]:
        image = ImageOps.contain(image, BOX, Image.Resampling.LANCZOS)
    clean = Image.new(image.mode, image.size)
    clean.paste(image)
    out = io.BytesIO()
    clean.save(out, "WEBP", quality=88, method=6)
    return out.getvalue()


def _describe(path: Path) -> dict[str, Any] | None:
    try:
        version = path.stat().st_mtime_ns // 1_000_000
        with Image.open(path) as image:
            return {"version": version, "cutout": image.mode == "RGBA", "width": image.width, "height": image.height}
    except (OSError, UnidentifiedImageError):
        return None


def _store(path: Path, data: bytes) -> dict[str, Any] | None:
    ready = process(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(ready)
    part.replace(path)
    return _describe(path)


@router.get("")
def listing() -> dict[str, Any]:
    return {slot: _describe(_shown(slot)) for slot in SLOTS}


@router.get("/{slot}")
def picture(slot: str) -> FileResponse:
    path = _shown(slot)
    if not path.is_file():
        raise HTTPException(404, "No picture yet")
    # The address carries the version, so a stored copy is never out of date.
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.post("/{slot}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
async def upload(slot: str, file: UploadFile = File(...)) -> dict[str, Any]:
    path = _path(slot)
    if (file.content_type or "").lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(400, "Choose a photo: JPEG, PNG or WebP")
    data = await file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(400, f"Image is larger than the {MAX_PHOTO_BYTES // (1024 * 1024)} MB limit")
    try:
        await run_in_threadpool(_store, path, data)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return listing()


@router.delete("/{slot}", dependencies=[Depends(panel_lock.require_unlock("settings"))])
def remove(slot: str) -> dict[str, Any]:
    _path(slot).unlink(missing_ok=True)
    return listing()
