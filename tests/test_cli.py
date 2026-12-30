import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from photo_selector import model
from photo_selector.__main__ import arguments, main

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.out = self.root / "out"
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.enterContext(redirect_stdout(self.stdout))
        self.enterContext(redirect_stderr(self.stderr))

    def test_both_entry_points_accept_default_and_family_presets(self):
        for module in ("photo_selector", "album"):
            for options, category in (
                ([], "SUBJECT"),
                (["--prompts", "examples/family.yaml"], "FAMILY"),
            ):
                with self.subTest(module=module, category=category):
                    result = subprocess.run(
                        [sys.executable, "-m", module, "select", *options, "--help"],
                        cwd=ROOT,
                        check=False,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(f"--weights AESTHETIC {category} TECHNICAL", result.stdout)

    def test_family_preset_is_opt_in_and_does_not_change_defaults(self):
        command = ["select", str(self.source), "-o", str(self.out), "-n", "1"]
        family = arguments(command + ["--prompts", str(ROOT / "examples/family.yaml")])
        default = arguments(command)
        self.assertEqual(
            [c.name for c in default.categories], ["aesthetic", "subject", "technical"]
        )
        self.assertEqual([c.name for c in family.categories], ["aesthetic", "family", "technical"])
        self.assertEqual([c.weight for c in default.categories], [35, 40, 25])
        self.assertEqual(default.weights, family.weights)
        self.assertNotEqual(default.categories[1].positive, family.categories[1].positive)
        self.assertNotEqual(default.categories[1].negative, family.categories[1].negative)

    def test_batching_one_pass_corrupt_files_and_global_duplicates(self):
        (self.source / "broken.jpg").write_bytes(b"corrupt")
        Image.new("RGB", (4, 4)).save(self.source / "wrong.png", format="GIF")
        nested = self.source / "nested"
        nested.mkdir()
        for i, pixel in enumerate((100, 200, 80, 100, 150)):
            folder = self.source if i < 3 else nested
            Image.new("RGB", (16, 16), (pixel, 0, 0)).save(folder / f"{i}.png")
        with (
            patch.object(model, "session") as session,
            patch.object(
                model,
                "scoring_directions",
                return_value=model.PromptVectors(np.eye(3, 4), [np.eye(2, 4)] * 3),
            ),
        ):
            session.return_value.run.side_effect = [
                [np.eye(4)[[0, 1]]],
                [np.eye(4)[[2, 0]]],
                [np.eye(4)[[3]]],
            ]
            status = main(
                ["select", str(self.source), "-o", str(self.out), "-n", "5", "--batch-size", "2"]
            )
        self.assertEqual(status, 0)
        batches = [call.args[1]["pixel_values"] for call in session.return_value.run.call_args_list]
        self.assertEqual([len(x) for x in batches], [2, 2, 1])
        np.testing.assert_allclose(
            np.concatenate(batches)[:, 0, 0, 0] * 255, [100, 200, 80, 100, 150]
        )
        self.assertEqual(len(list(self.out.glob("*.png"))), 4)
        self.assertTrue((self.out / "report.html").is_file())
        self.assertIn("broken.jpg", self.stderr.getvalue())
        self.assertIn("wrong.png", self.stderr.getvalue())
        self.assertIn("Fewer distinct", self.stderr.getvalue())

    def test_yaml_categories_define_weight_order_defaults_and_help(self):
        path = self.root / "custom.yaml"
        command = ["select", "--prompts", str(path)]
        base = command + [str(self.source), "-o", str(self.out), "-n", "2"]
        for names in (["travel"], ["travel", "pets", "food", "night"]):
            path.write_text(
                "".join(
                    f"{name}:\n  weight: {i}\n  positive: [sun]\n  negative: [rain]\n"
                    for i, name in enumerate(names, 1)
                )
            )
            args = arguments(base)
            self.assertEqual([c.name for c in args.categories], names)
            self.assertEqual(args.weights, [i / len(names) for i in range(1, len(names) + 1)])
            with self.assertRaises(SystemExit) as result:
                arguments(command + ["--help"])
            self.assertEqual(result.exception.code, 0)
            self.assertIn("--weights " + " ".join(names).upper(), self.stdout.getvalue())
            with self.assertRaises(SystemExit):
                arguments(base + ["--weights", "1", "2"])
            override = arguments(base + ["--weights"] + ["1"] * len(names))
            self.assertEqual(override.weights, [1] * len(names))

    def test_invalid_prompts_fail_before_inference(self):
        Image.new("RGB", (8, 8)).save(self.source / "photo.jpg")
        path = self.root / "custom.yaml"
        command = [
            "select",
            str(self.source),
            "-o",
            str(self.out),
            "-n",
            "1",
            "--prompts",
            str(path),
        ]
        with patch.object(model, "session") as session:
            for content in ("subject: [", "{}", "subject: null\naesthetic: {}\ntechnical: {}"):
                path.write_text(content)
                self.assertEqual(main(command), 1)
            session.assert_not_called()
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(
        (model.MODELS / "text_model.onnx").is_file(), "install MobileCLIP-S0 first"
    )
    def test_custom_prompts_control_ranking_with_unequal_lists(self):
        for color in ("red", "blue"):
            Image.new("RGB", (256, 256), color).save(self.source / f"{color}.png")
        path = self.root / "custom.yaml"
        path.write_text("""
weather:
  weight: 0
  negative: ["A blurry image"]
  positive: ["Sharp details"]
colors:
  weight: 1
  negative: ["A photo of the color red"]
  positive: ["A photo of the color blue", "Blue!"]
contrast:
  weight: 0
  positive: ["A photo of the color red"]
  negative: ["A photo of the color blue"]
""")
        status = main(
            [
                "select",
                str(self.source),
                "-o",
                str(self.out),
                "-n",
                "1",
                "--prompts",
                str(path),
            ]
        )
        self.assertEqual(status, 0, self.stderr.getvalue())
        self.assertTrue((self.out / "0001_blue.png").exists())

    def test_benchmark_uses_100_readable_images_and_writes_nothing(self):
        (self.source / "0.jpg").touch()
        for i in range(101):
            Image.new("L", (1, 1), i).save(self.source / f"photo{i}.png")
        with patch.object(model, "session") as session:
            status = main(["benchmark", str(self.source), "--batch-size", "16"])
        self.assertEqual(status, 0)
        session.assert_called_once()
        calls = session.return_value.run.call_args_list
        self.assertEqual([len(c.args[1]["pixel_values"]) for c in calls], [16] * 6 + [4])
        self.assertEqual(len(list(self.source.iterdir())), 102)
        self.assertIn("ms/photo", self.stdout.getvalue())

    def test_invalid_options_and_empty_input_fail_before_loading_model(self):
        command = ["select", str(self.source), "-o", str(self.out), "-n", "4"]
        with patch.object(model, "session") as session:
            for options in (
                ["--weights", "nan", "1", "2"],
                ["--weights", "0", "0", "0"],
                ["--similarity", "1.1"],
                ["--threads", "0"],
                ["-n", "-1"],
            ):
                with self.assertRaises(SystemExit):
                    main(command + options)
            self.assertEqual(main(command), 1)
            session.assert_not_called()
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(
        (model.MODELS / "text_model.onnx").is_file(), "install MobileCLIP-S0 first"
    )
    def test_real_model_with_duplicates_and_partial_batch(self):
        for i, color in enumerate(("red", "red", "blue")):
            Image.new("RGB", (512, 512), color).save(self.source / f"{i}.png")
        status = main(
            [
                "select",
                str(self.source),
                "-o",
                str(self.out),
                "-n",
                "3",
                "--batch-size",
                "2",
                "--similarity",
                "0.999",
                "--no-report",
            ]
        )
        self.assertEqual(status, 0, self.stderr.getvalue())
        self.assertEqual(len(list(self.out.glob("*.png"))), 2)
        self.assertFalse((self.out / "report.html").exists())
