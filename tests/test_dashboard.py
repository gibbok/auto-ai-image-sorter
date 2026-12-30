import json
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from photo_selector import dashboard, model
from photo_selector.__main__ import main
from photo_selector.dashboard.server import make_server


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "output"
        self.report = self.output / "report"

    def generate(self):
        source = self.root / "input"
        source.mkdir()
        for i in range(4):
            Image.new("RGB", (1100, 620), (i * 50, 0, 100)).save(source / f"photo #{i}.jpg")
        prompts = model.PromptVectors(np.eye(3), [np.eye(2, 3)] * 3)
        with (
            patch.object(model, "session") as session,
            patch.object(model, "scoring_directions", return_value=prompts),
            redirect_stdout(StringIO()),
        ):
            session.return_value.run.side_effect = [[np.eye(3)[[0, 0]]], [np.eye(3)[[1, 2]]]]
            status = main(
                [
                    "select",
                    str(source),
                    "-n",
                    "2",
                    "-o",
                    str(self.output),
                    "--report",
                    "full",
                    "--weights",
                    "1",
                    "0",
                    "0",
                ]
            )
            self.assertEqual(status, 0)
            self.assertEqual(session.return_value.run.call_count, 2)

    def test_full_report_preserves_relationships_and_limits_previews(self):
        self.generate()
        self.assertFalse((self.output / "report.html").exists())
        raw = (self.report / "data.json").read_text()
        self.assertNotIn(str(self.root), raw)
        data = json.loads(raw)
        self.assertEqual(len(data["photos"]), 4)
        self.assertEqual(len(data["selected"]), 2)
        self.assertEqual(data["folders"], {".": 4})
        self.assertEqual(sum(data["days"].values()), 4)
        self.assertEqual(data["photos"][1]["similarTo"], [0, 1])
        self.assertEqual(data["photos"][0]["nearest"][0][0], data["selected"][1])
        self.assertTrue(data["palette"])
        for i, row in enumerate(data["photos"]):
            self.assertEqual(len(row["xy"]), 2)
            with Image.open(self.report / f"thumbnails/{i}.webp") as preview:
                self.assertEqual(preview.format, "WEBP")
                if i in data["selected"]:
                    self.assertEqual(preview.width, 960)
                    self.assertTrue((self.output / row["export"]).is_file())
                else:
                    self.assertEqual(preview.size, (160, 160))
                    self.assertNotIn("export", row)

    def test_insights_measure_signed_weighted_changes_and_order_examples(self):
        contrasts = np.array([[1, 0, 1], [1, 0, 1], [0, 1, 0], [0, 1, 0]])
        themes = {"Coast": ("waves", np.array([1, 0])), "City": ("a street", np.array([0, 1]))}
        stats = dashboard.insights(
            contrasts,
            25 + contrasts * 50,
            [0.75, 0.25, 0],
            [1, 0],
            np.array([[0.8, 0.6], [1, 0]]),
            themes,
        )
        self.assertEqual(stats["original"], [50, 50, 50])
        self.assertEqual(stats["selected"], [75, 25, 75])
        self.assertEqual(stats["contribution"], [0.75, -0.25, 0])
        self.assertEqual(stats["themes"], [{"name": "Coast", "prompt": "waves", "ids": [0, 1]}])

    def test_insights_handle_a_single_photo(self):
        stats = dashboard.insights(
            np.ones((1, 1)),
            np.array([[50]]),
            [1],
            [0],
            np.ones((1, 1)),
            {"Food": ("fruit", np.ones(1))},
        )
        self.assertEqual(stats["contribution"], [0])
        self.assertEqual(stats["themes"][0]["ids"], [0])

    def test_theme_yaml_requires_names_and_descriptions(self):
        path = self.root / "themes.yaml"
        for text in ("{}", "[]", "Travel: []", "Travel: '  '", "1: street"):
            path.write_text(text)
            with self.assertRaises(ValueError):
                model.load_themes(path)
        path.write_text("Travel: a busy street")
        self.assertEqual(model.load_themes(path), {"Travel": "a busy street"})

    def test_projection_is_finite_and_repeatable(self):
        for vectors in [np.ones((1, 512)), np.ones((3, 10)), np.eye(5)]:
            xy = dashboard.project(vectors)
            self.assertEqual(xy.shape, (len(vectors), 2))
            self.assertTrue(np.all(np.abs(xy) <= 1))
            np.testing.assert_allclose(xy, dashboard.project(vectors))

    def test_server_only_exposes_report_files_and_selected_images(self):
        self.generate()
        (self.output / "private.txt").write_text("private")
        with make_server(self.output, 0) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:

                def get(path, headers=None):
                    conn = HTTPConnection(*server.server_address, timeout=3)
                    try:
                        conn.request("GET", path, headers=headers or {})
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()

                for path in ("/", "/styles.css", "/app.js", "/data.json", "/thumbnails/1.webp"):
                    self.assertEqual(get(path)[0], 200)
                self.assertEqual(
                    get("/original/0")[1], (self.root / "input/photo #0.jpg").read_bytes()
                )
                for path in ("/original/1", "/private.txt", "/../private.txt", "/thumbnails/"):
                    self.assertEqual(get(path)[0], 404)
                self.assertEqual(get("/", {"Host": "example.org"})[0], 403)
                thumb = self.report / "thumbnails/1.webp"
                thumb.unlink()
                thumb.symlink_to(self.output / "private.txt")
                self.assertEqual(get("/thumbnails/1.webp")[0], 404)
            finally:
                server.shutdown()
                thread.join()

    def test_serve_requires_full_report(self):
        with self.assertRaisesRegex(ValueError, "--report full"):
            make_server(self.output, 0)
