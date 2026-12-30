# Family album selector

Pick a chronological print album from a directory of JPEG and PNG photos. Selection and benchmarking run locally on CPU. No accounts, uploads, database or saved photo embeddings.

## Install

From the repository root with [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run the two setup commands while online.

```sh
uv sync --locked
uv run --locked download_model.py
```

The installer verifies SHA-256 checksums for the pinned [MobileCLIP-S0 ONNX export](https://huggingface.co/Xenova/mobileclip_s0) and tokenizer (about 217 MB in `models/`). Review [Apple’s model terms](https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS). For an offline machine, provision the locked environment and copy the verified `models/` directory in advance.

Tested on Intel macOS 15.8.5 with Python 3.12. The lock pins [ONNX Runtime 1.22.1](https://pypi.org/project/onnxruntime/1.22.1/#files) for its macOS 13+ universal2 wheel with x86-64 support.

## Select photos

```sh
uv run --offline python -m album select ~/Pictures/Family -n 120 -o ~/Albums/Family

# Start at any level. Every subfolder below this one is included.
uv run --offline python -m album select "$HOME/Pictures/Family/2025/Summer trip" \
  --count 30 --output ~/Albums/Summer

# Increase the family weight and filter similar shots more aggressively.
uv run --offline python -m album select ~/Pictures/Family \
  -n 80 -o ~/Albums/Portraits --weights 25 55 20 --similarity 0.88
```

Choose a **new or empty** output directory. The CLI copies original files byte for byte with their embedded metadata, including GPS if present, and preserves modification times. Numbered filenames sort by EXIF capture time, then fall back to digitization time, EXIF date and file modification time when needed. Dates without a time zone use local time. Source files are never changed. Symlinks are skipped and unreadable photos produce warnings.

- `--weights` sets relative **aesthetic, family, technical** weights (default `35 40 25`). MobileCLIP-S0 compares one embedding per photo to positive and negative descriptions. Scores are standardized within the collection. Family relevance estimates the scene, without identifying relatives. Technical quality is a visual estimate from a 256 px center crop. Check sharpness and print resolution before ordering.
- `--similarity` sets the cosine cutoff (default `0.92`). Higher-scoring photos win across the entire tree. If too few distinct photos remain, the album is smaller than requested. Raise the cutoff to allow more similar shots.
- Each folder shares its slots among its direct photos and child folders in proportion to the square root of their remaining photo counts. This gives smaller events a larger share than simple proportional allocation.

## Customize the prompts

Selection uses [album/prompts.yaml](album/prompts.yaml) by default. To customize it, copy the file and edit the descriptions in your copy.

```sh
cp album/prompts.yaml my-prompts.yaml
```

For example, replace the `family` section with this one to favor candid moments. Keep the `aesthetic` and `technical` sections in the file.

```yaml
family:
  positive:
    - "Grandparents playing with their grandchildren"
    - "People laughing together at the dinner table"
  negative:
    - "A posed group portrait in a studio"
```

```sh
uv run --offline python -m album select ~/Pictures/Family \
  -n 50 -o ~/Albums/Candid --prompts my-prompts.yaml
```

The custom file replaces all defaults for that run. Each category needs at least one description in each list. Keep each description within 75 CLIP tokens. The model averages the positive and negative lists separately and subtracts the negative average from the positive one. Use `--weights` to adjust the influence of each category.

## Benchmark and test

```sh
uv run --offline python -m album benchmark ~/Pictures/Family
uv run --offline python -m album benchmark ~/Pictures/Family --batch-size 4 --threads 6 --workers 3
uv run --offline python -m unittest -v
```

The benchmark processes the first 100 readable photos in path order, or all if fewer, without exporting. Compare inference-only throughput and elapsed time including loading. Both commands default to batches of 2, 3 loader threads and half the logical CPUs (up to 6) for inference. JPEG previews use reduced-resolution decoding. PNG requires full decoding before resizing. The real-model test runs when the model is installed.
