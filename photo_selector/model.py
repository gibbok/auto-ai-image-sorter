"""CPU inference with the two encoders of MobileCLIP-S0."""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
import yaml
from tokenizers import Tokenizer

MODELS = Path(__file__).resolve().parent.parent / "models"

DEFAULT_PROMPTS = Path(__file__).with_name("prompts.yaml")


@dataclass(frozen=True)
class Category:
    name: str
    weight: float
    positive: list[str]
    negative: list[str]


def load_prompts(path: Path) -> list[Category]:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(config, dict) or not config:
        raise ValueError(f"{path} must contain at least one category")

    categories = []
    for name, section in config.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{path}: category names must be nonempty strings")
        if not isinstance(section, dict) or section.keys() - {"positive", "negative", "weight"}:
            raise ValueError(f"{path}: {name} expects positive, negative and optional weight")
        weight = section.get("weight", 1)
        if type(weight) not in (int, float) or not 0 <= weight < math.inf:
            raise ValueError(f"{path}: {name}.weight must be a finite nonnegative number")
        groups = {}
        for polarity in ("positive", "negative"):
            texts = section.get(polarity)
            if (
                not isinstance(texts, list)
                or not texts
                or not all(isinstance(t, str) and t.strip() for t in texts)
            ):
                raise ValueError(f"{path}: {name}.{polarity} needs a nonempty list of strings")
            groups[polarity] = [t.strip() for t in texts]
        categories.append(Category(name, weight, **groups))
    return categories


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


@dataclass(frozen=True)
class PromptVectors:
    directions: np.ndarray
    positive: list[np.ndarray]


def scoring_directions(threads: int, categories: list[Category]) -> PromptVectors:
    groups = [group for c in categories for group in (c.positive, c.negative)]
    text = session("text", threads)
    ids = prompt_tokens([prompt for group in groups for prompt in group])
    vectors = normalize(text.run(["text_embeds"], {"input_ids": ids})[0])
    boundaries = np.cumsum([len(group) for group in groups])[:-1]
    parts = np.split(vectors, boundaries)
    means = np.stack([group.mean(axis=0) for group in parts])
    return PromptVectors(means[::2] - means[1::2], parts[::2])


def batch_pixels(previews: tuple[np.ndarray, ...]) -> np.ndarray:
    pixels = np.empty((len(previews), *previews[0].shape), dtype=np.float32)
    np.stack(previews, out=pixels)
    pixels *= 1 / 255
    return pixels
