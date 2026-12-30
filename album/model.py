"""CPU inference with the two encoders of MobileCLIP-S0."""

from pathlib import Path

import numpy as np
import onnxruntime as ort
import yaml
from tokenizers import Tokenizer

MODELS = Path(__file__).resolve().parent.parent / "models"

DEFAULT_PROMPTS = Path(__file__).with_name("prompts.yaml")
CRITERIA = ("aesthetic", "family", "technical")  # CLI weight order


def load_prompts(path: Path) -> list[list[str]]:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(config, dict) or set(config) != set(CRITERIA):
        raise ValueError(f"{path} must contain exactly {', '.join(CRITERIA)}")

    groups = []
    for criterion in CRITERIA:
        section = config[criterion]
        if not isinstance(section, dict) or set(section) != {"positive", "negative"}:
            raise ValueError(f"{path}: {criterion} requires positive and negative lists")
        for polarity in ("positive", "negative"):
            texts = section[polarity]
            if (
                not isinstance(texts, list)
                or not texts
                or not all(isinstance(t, str) and t.strip() for t in texts)
            ):
                raise ValueError(f"{path}: {criterion}.{polarity} needs a nonempty list of strings")
            groups.append([t.strip() for t in texts])
    return groups


def prompt_tokens(prompts: list[str]) -> np.ndarray:
    tokenizer = Tokenizer.from_file(str(MODELS / "tokenizer.json")).compile()
    ids = np.zeros((len(prompts), 77), dtype=np.int64)
    for row, prompt in zip(ids, prompts):
        tokens = tokenizer.encode(prompt).ids
        if len(tokens) > len(row):
            raise ValueError(f"Prompt exceeds 75 content tokens: {prompt[:60]!r}")
        row[: len(tokens)] = tokens
    return ids


def normalize(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)


def session(name: str, threads: int) -> ort.InferenceSession:
    path = MODELS / f"{name}_model.onnx"
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path.name}. Run uv run download_model.py first.")
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def scoring_directions(threads: int, path: Path = DEFAULT_PROMPTS) -> np.ndarray:
    groups = load_prompts(path)
    text = session("text", threads)
    ids = prompt_tokens([prompt for group in groups for prompt in group])
    vectors = normalize(text.run(["text_embeds"], {"input_ids": ids})[0])
    boundaries = np.cumsum([len(group) for group in groups])[:-1]
    means = np.stack([group.mean(axis=0) for group in np.split(vectors, boundaries)])
    return means[::2] - means[1::2]


def batch_pixels(previews: tuple[np.ndarray, ...]) -> np.ndarray:
    pixels = np.empty((len(previews), *previews[0].shape), dtype=np.float32)
    np.stack(previews, out=pixels)
    pixels *= 1 / 255
    return pixels
