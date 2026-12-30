# Local Photo Selector

Choose the best photos from a folder and its subfolders. Set a target count and the tool copies a varied selection of full-resolution JPEGs and PNGs in chronological order. Your originals stay in place.

MobileCLIP-S0 runs locally on your CPU. It ranks photos by composition, subject clarity and technical quality, filters similar shots and balances the selection across folders. You can [customize the scoring criteria](#customize-the-prompts) in YAML.

## What can I use it for?

| Use case | Example |
|---|---|
| [Travel slideshow](#create-a-travel-slideshow) | Pick 30 photos from a trip while limiting repeated views of the same landmark. |
| [Photography portfolio](#shortlist-portfolio-candidates) | Shortlist 15 shots with strong composition and lighting. |
| [Event highlights](#select-event-highlights) | Choose 40 photos across sessions, including smaller workshops. |
| [Printed family album](#print-a-family-photo-album) | Use an optional preset to favor candid moments and group portraits. |

See the [technical guide](docs/README.md) for the architecture diagram and a walkthrough of how the selector ranks photos, filters similar shots and balances folders.

## Install

From the repository root with [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run the two setup commands while online.

```sh
uv sync --locked
uv run --locked download_model.py
```

The installer verifies SHA-256 checksums for the pinned [MobileCLIP-S0 ONNX export](https://huggingface.co/Xenova/mobileclip_s0) and tokenizer (about 217 MB in `models/`). Review [Apple’s model terms](https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS). For an offline machine, provision the locked environment and copy the verified `models/` directory in advance.

Tested on Intel macOS 15.8.5 with Python 3.12. The lock pins [ONNX Runtime 1.22.1](https://pypi.org/project/onnxruntime/1.22.1/#files) for its macOS 13+ universal2 wheel with x86-64 support.

## Select photos

Select up to 50 photos from your library and copy them in chronological order.

```sh
uv run --offline python -m photo_selector select ~/Pictures -n 50 -o ~/Selected
```

Choose a **new or empty** output directory. Copies preserve the full resolution, modification time and embedded metadata, including GPS coordinates. Numbered filenames sort by capture time when available. The selector skips symlinks, reports unreadable files and leaves originals untouched.

- `--weights` adjusts the importance of **aesthetics, subject clarity and technical quality**, in that order. The default weights are `35 40 25`.
- `--similarity` controls how closely photos can resemble each other. Lower the default of `0.92` for more variety. Raise it to allow more similar shots. If too few distinct photos remain, the selector returns fewer than requested.
- Smaller folders receive a share based on the square root of their photo count. This helps smaller events appear alongside larger ones.

## Review the selection

Choose how much detail to keep with the exported photos.

| Option | Output | How to open |
|---|---|---|
| `--report standard` (default) | One `report.html` contact sheet | Open the file directly |
| `--report full` | Seven interactive views in a `report/` folder | Run `serve` on the output directory |
| `--no-report` | Photos only | Open the output directory |

### Full dashboard

```sh
uv run --offline python -m photo_selector select ~/Pictures/Travel \
  -n 100 -o ~/Selected/Travel --report full
uv run --offline python -m photo_selector serve ~/Selected/Travel
```

The second command opens the report in your browser at `http://127.0.0.1:8080/`. Leave the terminal running while you browse. Press Ctrl+C to stop the server. Run `serve` again to reopen the report without repeating selection. If the port is busy, add `--port 0` to choose a free port. Use `--no-open` to print the address without launching a browser.

| Tab | What to explore |
|---|---|
| Overview | Drag left across the same photos to reveal green checks on selected shots and dim the rest. The sample includes both outcomes when available. See the selection funnel, color palette and top photos. |
| Insights | Compare category averages, see what raised or lowered the overall score and browse visual themes. |
| Gallery | Search by folder or filename, resize tiles, sort by score and play a slideshow. |
| Galaxy | Pan and zoom through all readable photos, inspect a point or replay the filtering stages. Positions approximate visual similarity. |
| Similarity | Compare actual cosine scores and see which shot filtered out a similar one. |
| Quality | Compare category profiles, inspect score distributions and review the prompts and weights used. |
| Coverage | Explore dates, folder shares and the calendar heatmap. |

**The full dashboard includes previews of every readable photo**, including unselected shots, along with filenames, relative folders, dates, scores and prompts. Keep the report folder with the exported photos for full-resolution links. To share only your picks, share the exported image files.

### Customize visual themes

The Insights tab groups each selected photo by its closest description in [themes.yaml](photo_selector/themes.yaml). These labels are estimates. Select a bubble to preview the strongest matches or browse the whole group. Changing themes leaves the selection and its scores unchanged.

To use your own labels, create a file such as `trip-themes.yaml` with a description for each theme.

```yaml
Coast: "a coastal landscape with beaches and the sea"
City: "a city street with buildings and pedestrians"
Trails: "a hiking trail through forests or mountains"
```

```sh
uv run --offline python -m photo_selector select ~/Pictures/Travel \
  -n 100 -o ~/Selected/Trip --report full --themes trip-themes.yaml
```

Use `--prompts` to change the selection criteria. Use `--themes` to change how Insights groups the results. Regenerate older reports in a new output directory to include Insights.

### Standard report

By default, selection creates `report.html` in the output folder. Open it in your browser to see the contact sheet, filter by folder, or sort by date, overall score or any YAML category.

```sh
# Open the report from the example above on macOS
open ~/Selected/report.html
```

The **Similarity explorer** puts a selection at the center of an animated map. Choose a surrounding photo to compare both frames and their scores. Orange outlines mark shots filtered out by the center photo. Other circles show its nearest neighbors among the exports. The numbers show cosine similarity, with 1 indicating the closest possible match. Use the arrows to change the center photo.

Select a thumbnail to see the full frame, compare category scores and read the closest positive prompt for each category. These descriptions come directly from your YAML file. Use the arrow keys to browse and Escape to close. The **Scoring guide** shows both positive and negative prompts and the weights used for this run.

Scores are percentiles across all readable photos, before similarity filtering and folder balancing. A score of 85 means the photo ranked above roughly 85% of the collection. Scores change with the collection.

The report works offline and contains thumbnails, folder names, dates and prompts. **It also embeds previews of up to three filtered shots per exported photo.** Keep this in mind when sharing the report. Keep it alongside the copies for full-resolution links. Add `--no-report` to export only photos.

## Example use cases

### Create a travel slideshow

Start inside a trip folder and include all its subfolders. A lower similarity cutoff helps avoid repeated views of the same landmark.

```sh
uv run --offline python -m photo_selector select "$HOME/Pictures/Travel/Italy" \
  -n 30 -o ~/Selected/Slideshow --similarity 0.88
```

### Shortlist portfolio candidates

Give composition and lighting more weight when choosing 15 photos for review.

```sh
uv run --offline python -m photo_selector select ~/Pictures/Projects \
  -n 15 -o ~/Selected/Portfolio --weights 60 15 25
```

### Select event highlights

Start with a folder that contains a subfolder for each session. The selector shares the available places across sessions so a long keynote has less chance of crowding out a short workshop.

```sh
uv run --offline python -m photo_selector select ~/Pictures/Conference \
  -n 40 -o ~/Selected/Highlights
```

### Print a family photo album

The [family preset](examples/family.yaml) favors candid moments and group portraits. Use it to choose up to 120 photos for printing.

```sh
uv run --offline python -m photo_selector select ~/Pictures/Family \
  -n 120 -o ~/Selected/Prints --prompts examples/family.yaml
```

The model estimates family scenes from visual cues and cannot identify your relatives. Review the full-size copies for sharpness and print resolution before ordering.

## Customize the prompts

Selection uses [photo_selector/prompts.yaml](photo_selector/prompts.yaml) by default. To customize it, copy the file and edit the descriptions in your copy.

```sh
cp photo_selector/prompts.yaml my-prompts.yaml
```

Add, rename, reorder or remove categories in your copy. For example, append this fourth category to favor outdoor scenes.

```yaml
outdoors:
  weight: 20
  positive:
    - "People hiking together in the mountains"
    - "A forest trail through the hills"
  negative:
    - "An indoor scene"
```

Each top-level key names a category. Include at least one category, with at least one positive and one negative description each. Keep each description within 75 CLIP tokens. The model averages the two lists separately and subtracts the negative average from the positive one.

Weights are relative and need not total 100. An omitted `weight` defaults to 1, so older custom files without weights give all categories equal importance. Use nonnegative numbers with at least one positive weight.

```sh
# Show the category order and default weights for your file
uv run --offline python -m photo_selector select --prompts my-prompts.yaml --help

# Use the weights from your file
uv run --offline python -m photo_selector select ~/Pictures/Travel \
  -n 50 -o ~/Selected/Outdoors --prompts my-prompts.yaml

# Override all four weights in file order for this run
uv run --offline python -m photo_selector select ~/Pictures/Travel \
  -n 50 -o ~/Selected/Hiking --prompts my-prompts.yaml --weights 25 30 15 30
```

## Benchmark and test

```sh
uv run --offline python -m photo_selector benchmark ~/Pictures/Travel
uv run --offline python -m photo_selector benchmark ~/Pictures/Travel --batch-size 4 --threads 6 --workers 3
uv run --offline python -m unittest -v
```

The benchmark processes the first 100 readable photos in path order, or all if fewer, without exporting. Compare inference-only throughput and elapsed time including loading. Both commands default to batches of 2, 3 loader threads and half the logical CPUs (up to 6) for inference. JPEG previews use reduced-resolution decoding. PNG requires full decoding before resizing. The real-model test runs when the model is installed.
