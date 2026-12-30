# How the photo selector works

The selector uses small previews to decide which photos to keep. It then copies the selected originals in chronological order. This keeps the original resolution and embedded metadata, including any GPS coordinates.

## Architecture

The command line program runs on your computer. It uses one model, MobileCLIP-S0, to compare photos with written descriptions and with each other. The model turns each image or description into a list of numbers called an **embedding**. Similar images and descriptions tend to have similar embeddings.

```mermaid
flowchart TD
    P[Source folder] --> L[Find photos and prepare previews]
    L --> I[Image encoder]
    Y[YAML categories and prompts] --> T[Text encoder]
    subgraph M[MobileCLIP-S0 on the CPU]
        I
        T
    end
    I --> E[Photo embeddings]
    T --> C[Category comparisons]
    E --> R[Score and rank photos]
    C --> R
    W[Category weights] --> R
    R --> D[Filter similar shots]
    E --> D
    D --> B[Divide the selection across folders]
    B --> X[Sort by date and copy originals]
    P -->|Original files| X
    X --> H[Offline HTML report]
    R --> H
```

The program creates each photo embedding once per run. It reuses that embedding for every category and for similarity checks. Adding a category only adds text processing and score calculations.

## How a selection works

### 1. Find photos and prepare previews

The program searches the source folder and all its subfolders for JPEG and PNG files. It skips symbolic links and reports unreadable photos. Several workers load images in parallel while the CPU processes earlier previews in small batches.

Each preview is a 256 × 256 pixel center crop with the camera orientation applied. The JPEG decoder can read a smaller version directly. PNG files need full decoding first. A limited queue keeps only a few previews ready at a time.

### 2. Rank photos using the prompts

Each category in [prompts.yaml](../photo_selector/prompts.yaml) has positive and negative descriptions. For example, the technical category favors sharp detail and penalizes motion blur.

The program compares each photo with both groups. Its category score is the average match to the positive descriptions minus the average match to the negative ones. It then puts the scores for each category on a common scale across the collection, applies the weights and adds the results. Higher totals rank first.

The YAML file defines the categories and their order. The `--weights` option overrides their weights in that same order. See [Customize the prompts](../README.md#customize-the-prompts) for an example.

### 3. Filter similar shots

Starting with the highest score, the program keeps a photo and skips lower-ranked shots that look too similar to it, even in other folders. It measures the match between embeddings using **cosine similarity**. A value near 1 means a close match. Lowering the default cutoff of `0.92` filters out more shots.

If fewer distinct photos remain than requested, the program exports fewer photos.

### 4. Divide the selection across folders

Each folder gets a share based on the square root of its remaining photo count. This gives smaller events a better chance to appear in the selection.

For example, consider a request for 15 photos and two folders after similarity filtering.

| Folder | Distinct photos | Square root | Photos selected |
|---|---:|---:|---:|
| Summer trip | 100 | 10 | 10 |
| Birthday | 25 | 5 | 5 |

The trip has four times as many photos and receives twice as many slots. The program repeats this calculation inside each folder. Photos stored directly in a folder form their own group alongside its subfolders. Within each group, the highest-ranked shots fill the available slots.

### 5. Copy originals in date order

The program sorts the selected photos by the camera's capture time. If that field is missing or invalid, it tries the digitization time, the general EXIF date and finally the file's modification time. The source path breaks ties.

The output folder must be new or empty. The program copies each original byte for byte and adds a number to the filename, such as `0001_IMG_2048.jpg`. It opens each destination file for exclusive creation, so an existing file cannot be overwritten.

### 6. Build the report

In standard mode, the program reads the exported copies to make small previews for `report.html`. It reuses the image and text embeddings to find each category’s closest positive prompt. The report shows each score as a percentile of all readable photos. Tied photos share the midpoint of their ranks. The previews and results are embedded in the HTML, so the browser needs no server. Use `--no-report` to skip this step.

The similarity explorer records which higher-ranked photo first filtered each similar shot. For each exported photo it embeds small previews of up to three of those shots, starting with the closest match. It fills any remaining positions on the six-photo map with other exports ranked by cosine similarity. The summary counts all filtered shots, including groups whose highest-ranked photo did not receive a folder slot. With only one photo and no matches, the map stays hidden.

### Full dashboard and local server

With `--report full`, the selector builds a `report/` directory. It saves small WebP center crops for unselected shots using the image data already prepared for the model. Selected photos get larger previews of the entire frame. The report stores numeric scores, prompt matches, similarity links, dates, folder counts and two coordinates per photo in `data.json`.

The Galaxy uses an approximate form of principal component analysis (PCA). It projects the image embeddings onto two axes that capture much of the variation in the collection. Some unrelated images may appear close together in two dimensions. The Similarity tab uses the original cosine scores for precise comparisons. The replay illustrates the two filtering stages using the recorded results.

The `serve` command starts a read-only HTTP server bound to `127.0.0.1`. It serves the dashboard assets, previews and selected copies. It does not need the source folder. The browser loads the JSON once. Switching tabs removes the previous view and stops its animations. Canvas draws thousands of points without adding an HTML element per photo. The gallery loads only the visible rows and a small margin around them.

### How Insights explains the selection

**Selection DNA** compares mean percentiles for the selected photos and all readable photos, including the selected ones. The full collection averages about 50 in each category. One or two categories use bars because a radar polygon needs at least three axes.

**Why these photos?** uses the same standardized category scores and weights as the ranking step. For each category, subtract the collection mean from the selected mean and multiply by the active weight. Divide each signed result by the sum of all absolute contributions to get the displayed percentage. For example, contributions of +0.3 and −0.1 appear as +75% and −25%. If every contribution is zero, all bars show zero. These numbers explain changes in average score. Folder quotas and similarity filtering also influence membership.

**Visual themes** uses the same MobileCLIP text encoder for a separate list of descriptions. The selector compares the existing image embeddings with those descriptions and assigns each pick to the nearest one. A weak match still receives a label. Within each theme, previews are ordered by similarity to the theme description. The report stores group membership and descriptions, and renders up to six examples at a time.

## Where to find the code

| File | Responsibility |
|---|---|
| [photo_selector/__main__.py](../photo_selector/__main__.py) | Reads command line options, coordinates the steps and reports timings. |
| [photo_selector/photos.py](../photo_selector/photos.py) | Finds files, reads dates, prepares previews and copies originals. |
| [photo_selector/model.py](../photo_selector/model.py) | Reads the YAML settings and prepares inputs for the model. It also runs the text encoder. |
| [photo_selector/selection.py](../photo_selector/selection.py) | Calculates scores, filters similar shots and divides slots among folders. |
| [report.py](../photo_selector/report.py) and [report.html](../photo_selector/report.html) | Build and display the interactive contact sheet. |
| [dashboard/](../photo_selector/dashboard/) | Build the full report, serve it on localhost and draw the seven views. |
| [download_model.py](../download_model.py) | Downloads and verifies model files during setup. |

## What stays on disk

Setup stores the model files in `models/`. Selection and benchmarking run offline. Photo embeddings stay in memory for the current run, so a later run processes the photos again.

The `benchmark` command uses only the loading and image encoding steps. It processes up to 100 readable photos and reports both model time and time including loading. It does not copy files.
