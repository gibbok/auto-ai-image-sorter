import unittest
from pathlib import Path

import numpy as np

from photo_selector.model import normalize
from photo_selector.photos import Photo
from photo_selector.selection import balanced, distinct, quotas, scores


class RankingTests(unittest.TestCase):
    def test_weights_change_winner_and_constant_signals_are_safe(self):
        images = np.eye(3)
        directions = np.diag([100, 1, 0])
        for weights, best in (([1, 0, 0], 0), ([1, 2, 0], 1)):
            values = scores(images, directions, weights)
            self.assertTrue(np.isfinite(values).all())
            self.assertEqual(values.argmax(), best)
        self.assertEqual(scores(images[:1], directions, [1, 1, 1])[0], 0)

    def test_suppressed_neighbor_cannot_eliminate_another_photo(self):
        # A ~ B, B ~ C, but A and C should both survive.
        vectors = normalize(np.array([[1, 1], [1, 0], [0, 1]]))
        self.assertEqual(distinct(vectors, np.array([1, 0, 2]), 0.7), [1, 2])

    def test_similar_shot_is_attributed_only_to_first_keeper(self):
        vectors = normalize(np.array([[1, 1], [1, 0], [0, 1]]))
        groups = {}
        kept = distinct(vectors, np.array([2, 1, 0]), 0.7, groups)
        self.assertEqual(kept, [2, 1])
        self.assertEqual(list(groups), [2])
        self.assertEqual(groups[2][0][0], 0)
        self.assertAlmostEqual(groups[2][0][1], 2**-0.5)

    def test_duplicate_across_block_boundary_keeps_best(self):
        vectors = np.vstack([np.eye(130), np.eye(130)[0]])
        result = distinct(vectors, np.arange(130, -1, -1), 0.9)
        self.assertEqual(result, list(range(130, 0, -1)))

    def test_small_folders_receive_sublinear_share_until_full(self):
        self.assertEqual(quotas([100, 25], 15), [10, 5])
        self.assertEqual(quotas([1, 100], 85), [1, 84])
        self.assertEqual(quotas([0, 2], 3), [0, 2])

    def test_each_level_and_direct_photos_get_a_share(self):
        root = Path("root")
        folders = ["year/trip", "year/home", ".", "other"]
        ranked = [
            Photo(root / folder / f"{i}.jpg", i)
            for folder, size in zip(folders, [8, 8, 16, 16])
            for i in range(size)
        ]
        chosen = balanced(ranked, root, 6)
        self.assertCountEqual(
            [p.path for p in chosen],
            [
                root / name
                for name in (
                    "year/trip/0.jpg",
                    "year/home/0.jpg",
                    "0.jpg",
                    "1.jpg",
                    "other/0.jpg",
                    "other/1.jpg",
                )
            ],
        )
