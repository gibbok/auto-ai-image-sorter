"""Build an offline contact sheet using the existing image and prompt embeddings."""

import base64
import io
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageOps

from .model import Category, PromptVectors
from .photos import Photo


def percentiles(values: np.ndarray) -> np.ndarray:
    """Midrank on a 0–100 scale, including a neutral score for ties."""
    ordered = np.sort(values)
    left = ordered.searchsorted(values)
    right = ordered.searchsorted(values, side="right")
    return np.round((left + right) * 50 / len(values), 1)


def thumbnail(path: Path) -> str:
    with Image.open(path) as image:
        image.thumbnail((720, 720))
        preview = ImageOps.exif_transpose(image).convert("RGB")
        buffer = io.BytesIO()
        preview.save(buffer, "JPEG", quality=82)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def write(
    path: Path,
    source: Path,
    copies: dict[Photo, Path],
    photos: list[Photo],
    embeddings: np.ndarray,
    quality: np.ndarray,
    prompts: PromptVectors,
    categories: list[Category],
    weights: list[float],
    **stats,
) -> None:
    indices = {photo: i for i, photo in enumerate(photos)}
    selected = [indices[photo] for photo in copies]
    contrasts = embeddings @ prompts.directions.T
    ranks = np.column_stack([percentiles(column) for column in contrasts.T])
    overall = percentiles(quality)
    # Keep one matching phrase per category, using the same normalized vectors as scoring.
    matches = np.column_stack(
        [(embeddings[selected] @ positives.T).argmax(axis=1) for positives in prompts.positive]
    )
    data = dict(
        stats,
        title=source.name or "Photos",
        analyzed=len(photos),
        created=datetime.now().strftime("%d %b %Y"),
        categories=[
            {
                "name": c.name,
                "weight": w / sum(weights),
                "positive": c.positive,
                "negative": c.negative,
            }
            for c, w in zip(categories, weights)
        ],
        photos=[],
    )
    for row, (photo, copy) in enumerate(copies.items()):
        i = selected[row]
        data["photos"].append(
            {
                "file": copy.name,
                "url": quote(copy.name),
                "folder": str(photo.path.parent.relative_to(source)),
                "date": datetime.fromtimestamp(photo.taken).strftime("%d %b %Y"),
                "score": float(overall[i]),
                "ranks": ranks[i].tolist(),
                "matches": matches[row].tolist(),
                "thumb": thumbnail(copy),
            }
        )
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    # Filenames and user prompts must never close the embedded JSON script element.
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    with path.open("x", encoding="utf-8") as out:
        out.write(template.replace("__REPORT_DATA__", payload))
