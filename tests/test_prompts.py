import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from photo_selector import model


class PromptTests(unittest.TestCase):
    def test_omitted_weight_and_whitespace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "custom.yaml"
            path.write_text('travel: {positive: ["  open sky "], negative: [fog]}')
            self.assertEqual(
                model.load_prompts(path), [model.Category("travel", 1, ["open sky"], ["fog"])]
            )

    def test_invalid_category_fields_raise_clear_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "custom.yaml"
            for field, value in (
                ("weight", "-1"),
                ("weight", ".nan"),
                ("weight", ".inf"),
                ("weight", "true"),
                ("weight", '"5"'),
                ("positive", "[]"),
                ("positive", "sun"),
                ("negative", '[" "]'),
                ("negative", "[1]"),
            ):
                with self.subTest(field=field, value=value):
                    fields = {"positive": "[sun]", "negative": "[rain]", field: value}
                    path.write_text(
                        "travel:\n" + "".join(f"  {k}: {v}\n" for k, v in fields.items())
                    )
                    with self.assertRaisesRegex(ValueError, rf"travel\.{field}"):
                        model.load_prompts(path)

    def test_prompt_groups_are_averaged_separately_in_file_order(self):
        categories = [
            model.Category("travel", 1, ["sky", "lake"], ["fog"]),
            model.Category("animals", 1, ["cat"], ["car", "bus"]),
        ]
        with (
            patch.object(model, "prompt_tokens") as tokens,
            patch.object(model, "session") as session,
        ):
            session.return_value.run.return_value = [np.diag([2, 1, 3, 5, 1, 4])]
            directions = model.scoring_directions(1, categories)
        tokens.assert_called_once_with(["sky", "lake", "fog", "cat", "car", "bus"])
        np.testing.assert_allclose(
            directions.directions,
            [
                [0.5, 0.5, -1, 0, 0, 0],
                [0, 0, 0, 1, -0.5, -0.5],
            ],
        )

    @unittest.skipUnless((model.MODELS / "tokenizer.json").is_file(), "install tokenizer first")
    def test_prompt_length_reserves_space_for_start_and_end_tokens(self):
        tokens = model.prompt_tokens(["sun " * 75, "lake"])
        self.assertEqual(tokens.shape, (2, 77))
        self.assertEqual(tokens[0, -1], 49407)
        self.assertTrue((tokens[1, 3:] == 0).all())
        with self.assertRaisesRegex(ValueError, "75 content tokens"):
            model.prompt_tokens(["sun " * 76])
