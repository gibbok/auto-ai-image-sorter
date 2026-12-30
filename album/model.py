"""CPU inference with the two encoders of MobileCLIP-S0."""

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort

MODELS = Path(__file__).resolve().parent.parent / "models"

# Each row has two positive and two negative descriptions, in weight order.
PROMPTS = (
    (
        "a beautiful photograph with excellent composition and lighting",
        "an artistic photo with rich colors and a striking subject",
        "a boring photo with poor composition and messy clutter",
        "an ugly badly framed snapshot",
    ),
    (
        "a candid family photo of people sharing a special moment",
        "a family portrait of smiling children parents and grandparents",
        "a photo of an empty place without people",
        "a screenshot of text or a document",
    ),
    (
        "a sharp detailed photograph in clear focus",
        "a well exposed photo with crisp details",
        "a blurry photo out of focus with motion blur",
        "a dark noisy or badly lit photo with washed out details",
    ),
)


def prompt_tokens() -> np.ndarray:
    # The fixed lowercase prompts use only whole-word CLIP tokens. Zero is padding.
    vocab = json.loads((MODELS / "tokenizer.json").read_bytes())["model"]["vocab"]
    prompts = [text for row in PROMPTS for text in row]
    ids = np.zeros((len(prompts), 77), dtype=np.int64)
    for row, text in zip(ids, prompts):
        words = [vocab[word + "</w>"] for word in text.split()]
        row[: len(words) + 2] = [49406, *words, 49407]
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


def scoring_directions(threads: int) -> np.ndarray:
    text = session("text", threads)
    vectors = text.run(["text_embeds"], {"input_ids": prompt_tokens()})[0]
    groups = normalize(vectors).reshape(len(PROMPTS), 4, -1)
    return groups[:, :2].mean(axis=1) - groups[:, 2:].mean(axis=1)


def batch_pixels(previews: tuple[np.ndarray, ...]) -> np.ndarray:
    pixels = np.empty((len(previews), *previews[0].shape), dtype=np.float32)
    np.stack(previews, out=pixels)
    pixels *= 1 / 255
    return pixels
