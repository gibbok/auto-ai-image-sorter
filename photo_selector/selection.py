"""Rank, suppress similar shots globally, then share slots down the tree."""

import heapq
import math
from pathlib import Path

import numpy as np

from .photos import Photo


def standardized_scores(contrasts: np.ndarray) -> np.ndarray:
    """Put each category on a common scale relative to this collection."""
    return (contrasts - contrasts.mean(axis=0)) / np.maximum(contrasts.std(axis=0), 1e-6)


def scores(embeddings: np.ndarray, directions: np.ndarray, weights: list[float]) -> np.ndarray:
    return standardized_scores(embeddings @ directions.T) @ weights


def distinct(
    embeddings: np.ndarray,
    ranked: np.ndarray,
    threshold: float,
    groups: dict[int, list[tuple[int, float]]] | None = None,
) -> list[int]:
    """Suppress neighbors of retained images only. Bound the similarity workspace."""
    vectors = embeddings[ranked]
    suppressed = np.zeros(len(ranked), dtype=bool)
    kept = []
    for start in range(0, len(ranked), 128):
        stop = min(start + 128, len(ranked))
        similarities = vectors[start:stop] @ vectors[start:].T
        for offset, row in enumerate(similarities):
            i = start + offset
            if not suppressed[i]:
                kept.append(int(ranked[i]))
                # Assign a rejected photo only to the first keeper that filtered it.
                rejected = row >= threshold
                if groups is not None:
                    new = np.flatnonzero(rejected[offset + 1 :] & ~suppressed[i + 1 :])
                    if len(new):
                        groups[int(ranked[i])] = [
                            (int(ranked[i + 1 + j]), float(row[offset + 1 + j])) for j in new
                        ]
                suppressed[start:] |= rejected
    return kept


def quotas(sizes: list[int], count: int) -> list[int]:
    """Sainte-Laguë apportionment with square-root weights and capacity limits."""
    slots = [0] * len(sizes)
    queue = [(-math.sqrt(n), i) for i, n in enumerate(sizes) if n]
    heapq.heapify(queue)
    for _ in range(min(count, sum(sizes))):
        _, i = heapq.heappop(queue)
        slots[i] += 1
        if slots[i] < sizes[i]:
            priority = math.sqrt(sizes[i]) / (2 * slots[i] + 1)
            heapq.heappush(queue, (-priority, i))
    return slots


def balanced(ranked: list[Photo], root: Path, count: int) -> list[Photo]:
    # Treat a folder's own photos as a peer of its child folders. The input
    # order breaks equal quota priorities in favor of the better top shot.
    if len(ranked) <= count:
        return ranked
    groups: dict[Path, list[Photo]] = {}
    for photo in ranked:
        folder = photo.path.parent
        child = root if folder == root else root / folder.relative_to(root).parts[0]
        groups.setdefault(child, []).append(photo)
    slots = quotas([len(group) for group in groups.values()], count)
    chosen = []
    for (folder, group), n in zip(groups.items(), slots):
        if n:
            chosen.extend(group[:n] if folder == root else balanced(group, folder, n))
    return chosen
