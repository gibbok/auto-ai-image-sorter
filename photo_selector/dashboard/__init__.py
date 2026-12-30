"""Static assets and precomputed data for the optional full report."""

import io
import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ..selection import standardized_scores
from .server import serve as serve


def miniature(pixels: np.ndarray) -> bytes:
    """Retain a compact version of the model input until selection is complete."""
    image = Image.fromarray(pixels.transpose(1, 2, 0)).resize((160, 160), Image.Resampling.BILINEAR)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=62, method=0)
    return buffer.getvalue()


def project(vectors: np.ndarray) -> np.ndarray:
    """Approximate the two leading principal components without a photo-by-photo matrix."""
    centered = vectors - vectors.mean(axis=0)
    basis = np.random.default_rng(42).standard_normal((vectors.shape[1], 2), dtype=np.float32)
    for _ in range(8):
        basis, _ = np.linalg.qr(centered.T @ (centered @ basis))
    coords = centered @ basis
    if coords.shape[1] == 1:
        coords = np.pad(coords, ((0, 0), (0, 1)))
    coords -= (coords.min(axis=0) + coords.max(axis=0)) / 2
    return np.round(coords / max(float(abs(coords).max()), 1e-6), 5)


def insights(contrasts, ranks, weights, selected, vectors, themes):
    """Explain score differences without attributing the later folder and similarity decisions."""
    scores = standardized_scores(contrasts).astype(np.float64)
    delta = (scores[selected].mean(axis=0) - scores.mean(axis=0)) * weights
    groups = []
    if themes:
        similarities = vectors @ np.stack([vec for _, vec in themes.values()]).T
        winners = similarities.argmax(axis=1)
        for i, name in enumerate(themes):
            members = np.flatnonzero(winners == i)
            if members.size:
                order = members[np.argsort(-similarities[members, i], kind="stable")]
                groups.append(
                    {"name": name, "prompt": themes[name][0], "ids": [selected[j] for j in order]}
                )
    return {
        "original": ranks.mean(axis=0).round(2).tolist(),
        "selected": ranks[selected].mean(axis=0).round(2).tolist(),
        "contribution": delta.round(8).tolist(),
        "themes": sorted(groups, key=lambda group: -len(group["ids"])),
    }


def build(
    directory,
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
    neighbors,
):
    directory.mkdir()
    thumbs = directory / "thumbnails"
    thumbs.mkdir()
    for name in ("index.html", "styles.css", "app.js"):
        shutil.copyfile(Path(__file__).with_name(name), directory / name)

    coordinates = project(embeddings)
    selected = list(neighbors)
    rejected = {j: (i, similarity) for i, group in groups.items() for j, similarity in group}
    samples = []
    folders, days = Counter(), Counter()
    for i, photo in enumerate(photos):
        copy = copies.get(photo)
        thumb = thumbs / f"{i}.webp"
        taken = datetime.fromtimestamp(photo.taken)
        day = taken.date().isoformat()
        folder = str(photo.path.parent.relative_to(source))
        folders[folder] += 1
        days[day] += 1
        item = {
            "file": photo.path.name,
            "folder": folder,
            "day": day,
            "score": float(overall[i]),
            "ranks": ranks[i].tolist(),
            "matches": matches[i].tolist(),
            "xy": coordinates[i].tolist(),
        }
        if copy:
            with Image.open(copy) as image:
                image.thumbnail((960, 960))
                preview = ImageOps.exif_transpose(image).convert("RGB")
                preview.save(thumb, "WEBP", quality=82, method=2)
                samples.append(np.asarray(preview.resize((12, 12))))
            item.update(
                export=copy.name,
                nearest=[[selected[link["index"]], link["cosine"]] for link in neighbors[i]],
            )
        else:
            thumb.write_bytes(miniatures[i])
        if i in rejected:
            item["similarTo"] = rejected[i]
        data["photos"].append(item)

    # Every selected frame contributes the same number of color samples.
    palette = Image.fromarray(np.vstack(samples)).quantize(colors=8)
    colors = palette.getpalette()
    data["palette"] = [
        ["#" + bytes(colors[3 * k : 3 * k + 3]).hex(), count]
        for count, k in sorted(palette.getcolors(), reverse=True)
    ]
    data.update(selected=selected, folders=folders, days=days)
    with (directory / "data.json").open("x", encoding="utf-8") as out:
        json.dump(data, out, allow_nan=False, separators=(",", ":"))
