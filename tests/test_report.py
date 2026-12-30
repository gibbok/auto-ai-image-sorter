import base64
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from photo_selector.model import Category, PromptVectors
from photo_selector.photos import Photo, export
from photo_selector.report import neighbors, percentiles, write


class ReportTests(unittest.TestCase):
    def test_percentiles_use_midrank_for_ties(self):
        np.testing.assert_allclose(percentiles(np.array([2, 1, 2, 3])), [50, 12.5, 50, 87.5])
        self.assertEqual(percentiles(np.array([7]))[0], 50)

    def test_nearest_exports_exclude_self_even_across_blocks(self):
        vectors = np.vstack([np.eye(130), np.eye(130)[0]])
        result = list(neighbors(vectors))
        self.assertEqual(result[0][0], {"index": 130, "cosine": 1})
        self.assertEqual(result[130][0]["index"], 0)
        self.assertEqual(len(result[0]), 6)
        self.assertEqual(list(neighbors(vectors[:1])), [[]])

    def test_report_matches_export_order_and_compares_against_full_collection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            photos = [
                Photo(root / name, i) for i, name in enumerate(["x #1.jpg", "y.jpg", "z.jpg"])
            ]
            for p in photos:
                Image.new("RGB", (850, 500), "red").save(p.path)
            copies = export([photos[2], photos[0]], root / "export")
            path = root / "export/report.html"
            prompt = "</script><script>alert(1)</script>"
            categories = [Category("color", 1, [prompt, "blue"], ["gray"])]
            vectors = PromptVectors(np.array([[1, 0, -1]]), [np.eye(3)[[0, 2]]])
            write(
                path,
                root,
                copies,
                photos,
                np.eye(3),
                np.array([3, 2, 1]),
                vectors,
                categories,
                [1],
                groups={0: [(1, 0.95)]},
                target=2,
                skipped=0,
                similar=1,
                cutoff=0.92,
                seconds=1,
            )
            html = path.read_text()
            self.assertNotIn(prompt, html)
            self.assertNotIn(str(root), html)
            data = json.loads(html.split('id="data">')[1].split("</script>")[0])
            self.assertEqual(data["categories"][0]["positive"][0], prompt)
            first, last = data["photos"]
            self.assertEqual(first["url"], "0001_x%20%231.jpg")
            self.assertEqual(last["file"], "0002_z.jpg")
            self.assertEqual(first["filtered"][0]["file"], "y.jpg")
            self.assertEqual(first["filtered"][0]["cosine"], 0.95)
            self.assertEqual(last["filtered"], [])
            self.assertEqual(first["nearby"][0]["index"], 1)
            self.assertEqual(first["score"], 83.3)
            self.assertEqual(last["ranks"], [16.7])
            self.assertEqual(first["matches"], [0])
            self.assertEqual(last["matches"], [1])
            with Image.open(io.BytesIO(base64.b64decode(first["thumb"]))) as image:
                self.assertEqual(image.width, 720)
