"""Build an offline contact sheet using the existing image and prompt embeddings."""

import base64
import io
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageOps

from . import dashboard
from .model import Category, PromptVectors
from .photos import Photo


def percentiles(values: np.ndarray) -> np.ndarray:
    """Midrank on a 0–100 scale, including a neutral score for ties."""
    ordered = np.sort(values)
    left = ordered.searchsorted(values)
    right = ordered.searchsorted(values, side="right")
    return np.round((left + right) * 50 / len(values), 1)


def thumbnail(path: Path, size: int = 720) -> str:
    with Image.open(path) as image:
        image.thumbnail((size, size))
        preview = ImageOps.exif_transpose(image).convert("RGB")
        buffer = io.BytesIO()
        preview.save(buffer, "JPEG", quality=82)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def neighbors(vectors: np.ndarray):
    """Return up to six nearest other exports per photo, in bounded blocks."""
    for start in range(0, len(vectors), 128):
        block = vectors[start : start + 128] @ vectors.T
        for i, row in enumerate(block, start):
            row[i] = -np.inf
            nearest = np.argsort(-row, kind="stable")[: min(6, len(row) - 1)]
            yield [{"index": int(j), "cosine": float(row[j])} for j in nearest]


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
    groups: dict[int, list[tuple[int, float]]],
    miniatures: list[bytes] | None = None,
    **stats,
) -> None:
    indices = {photo: i for i, photo in enumerate(photos)}
    selected = [indices[photo] for photo in copies]
    contrasts = embeddings @ prompts.directions.T
    ranks = np.column_stack([percentiles(column) for column in contrasts.T])
    overall = percentiles(quality)
    # Keep one matching phrase per category, using the same normalized vectors as scoring.
    match_vectors = embeddings if miniatures is not None else embeddings[selected]
    matches = np.column_stack(
        [(match_vectors @ positives.T).argmax(axis=1) for positives in prompts.positive]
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
    nearby = neighbors(embeddings[selected])
    if miniatures is not None:
        data["insights"] = dashboard.insights(
            contrasts, ranks, weights, selected, embeddings[selected], prompts.themes
        )
        dashboard.build(
            path,
            source,
            data,
            photos,
            copies,
            miniatures,
            embeddings,
            overall,
            ranks,
            matches,
            groups,
            dict(zip(selected, nearby)),
        )
        return
    for row, (photo, copy) in enumerate(copies.items()):
        i = selected[row]
        rejected = sorted(groups.get(i, []), key=lambda pair: -pair[1])
        alternatives = []
        for j, cosine in rejected[:3]:
            other = photos[j].path
            try:
                thumb = thumbnail(other, 420)
            except OSError:
                # A source may have gone offline since inference.
                continue
            alternatives.append(
                {
                    "file": str(other.relative_to(source)),
                    "score": float(overall[j]),
                    "thumb": thumb,
                    "cosine": cosine,
                }
            )
        data["photos"].append(
            {
                "nearby": next(nearby),
                "filtered": alternatives,
                "filteredCount": len(rejected),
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
