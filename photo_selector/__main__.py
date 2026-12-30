"""Command line entry point for the local photo selector."""

import argparse
import math
import os
import shlex
import sys
from itertools import batched
from pathlib import Path
from time import perf_counter

import numpy as np

from . import dashboard, model, report
from .photos import check_output, discover, export, previews
from .selection import balanced, distinct, scores


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m photo_selector", description="Local MobileCLIP-S0 photo selector"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    # Read the prompt path first so even --help shows the selected categories.
    argv = sys.argv[1:] if argv is None else argv
    prompt_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    prompt_parser.add_argument(
        "--prompts",
        type=Path,
        default=model.DEFAULT_PROMPTS,
        help="custom YAML prompt file (default: photo_selector/prompts.yaml)",
    )
    select = commands.add_parser(
        "select",
        parents=[prompt_parser],
        allow_abbrev=False,
        help="copy selected photos in chronological order",
    )
    if argv[:1] == ["select"]:
        options, _ = prompt_parser.parse_known_args(argv[1:])
        categories = model.load_prompts(options.prompts.expanduser())
        select.set_defaults(categories=categories)
        weights = [c.weight for c in categories]
        select.add_argument(
            "--weights",
            type=float,
            nargs=len(categories),
            default=weights,
            metavar=tuple(c.name.upper() for c in categories),
            help="relative weights in YAML order (default: " + " ".join(map(str, weights)) + ")",
        )
    benchmark = commands.add_parser(
        "benchmark", help="time up to 100 readable photos without copying"
    )
    for command in (select, benchmark):
        command.add_argument("source", type=Path, help="directory to scan recursively")
        command.add_argument("--batch-size", type=positive, default=2, help="images per batch (2)")
        command.add_argument("--workers", type=positive, default=3, help="parallel loaders (3)")
        command.add_argument(
            "--threads",
            type=positive,
            default=min(6, max(1, (os.cpu_count() or 2) // 2)),
            help="CPU inference threads (half of logical CPUs, up to 6)",
        )
    serve = commands.add_parser("serve", help="open a full dashboard on localhost")
    serve.add_argument("output", type=Path, help="selection output directory")
    serve.add_argument("--port", type=int, default=8080, help="local port (0 chooses a free port)")
    serve.add_argument("--no-open", action="store_true", help="do not launch a browser")
    select.add_argument("--themes", type=Path, help="custom visual theme YAML for --report full")
    mode = select.add_mutually_exclusive_group()
    mode.add_argument(
        "--report",
        choices=("standard", "full"),
        default="standard",
        help="single HTML file (default) or full localhost dashboard",
    )
    mode.add_argument("--no-report", action="store_true", help="copy only the selected photos")
    select.add_argument("-o", "--output", type=Path, required=True, help="new or empty directory")
    select.add_argument(
        "-n", "--count", type=positive, required=True, help="target number of photos"
    )
    select.add_argument(
        "--similarity",
        type=float,
        default=0.92,
        help="cosine cutoff for near duplicates (0.92, lower for more variety)",
    )
    args = parser.parse_args(argv)
    if args.command == "serve" and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    if args.command == "select":
        if args.themes and args.report != "full":
            parser.error("--themes requires --report full")
        if not 0 < args.similarity <= 1:
            parser.error("--similarity must be in (0, 1]")
        if not all(math.isfinite(w) and w >= 0 for w in args.weights) or not any(args.weights):
            parser.error(
                "--weights must be finite and nonnegative with at least one positive value"
            )
        args.weights = [w / max(args.weights) for w in args.weights]
    return args


def run(args: argparse.Namespace) -> None:
    if args.command == "serve":
        dashboard.serve(args.output.expanduser().resolve(), args.port, not args.no_open)
        return
    start = perf_counter()
    selecting = args.command == "select"
    source = args.source.expanduser().resolve()
    if selecting:
        output = args.output.expanduser().resolve()
        check_output(source, output)
    paths = discover(source)
    if not paths:
        raise ValueError(f"No JPEG or PNG photographs found under {source}")
    limit = len(paths) if selecting else min(100, len(paths))
    scanned = perf_counter()
    print(
        f"Found {len(paths)} files in {scanned - start:.2f}s. "
        f"Batch {args.batch_size}, {args.workers} loaders, {args.threads} inference threads.",
        flush=True,
    )

    if selecting:
        themes = None
        if args.report == "full":
            path = args.themes or Path(__file__).with_name("themes.yaml")
            themes = model.load_themes(path.expanduser())
        prompts = model.scoring_directions(args.threads, args.categories, themes)
    vision = model.session("vision", args.threads)
    ready = perf_counter()
    print(f"MobileCLIP-S0 ready in {ready - scanned:.2f}s", flush=True)

    photos, vectors = [], []
    miniatures = [] if selecting and args.report == "full" else None
    inference = 0.0
    last_update = ready
    stream = previews(paths, args.workers, args.batch_size, limit)
    for batch in batched(stream, args.batch_size):
        items, images = zip(*batch)
        photos.extend(items)
        if miniatures is not None:
            miniatures.extend(dashboard.miniature(image) for image in images)
        pixels = model.batch_pixels(images)
        before = perf_counter()
        vectors.append(vision.run(["image_embeds"], {"pixel_values": pixels})[0])
        now = perf_counter()
        inference += now - before
        if now - last_update >= 1:
            print(f"Encoded {len(photos)}/{limit} in {now - ready:.1f}s", file=sys.stderr)
            last_update = now
    if not photos:
        raise ValueError("No readable JPEG or PNG photographs")
    processed = perf_counter()
    n = len(photos)
    print(
        f"Encoded {n} photos in {processed - ready:.2f}s including loading "
        f"({n / (processed - ready):.2f} photos/s)"
    )
    print(
        f"Image inference {inference:.2f}s ({n / inference:.2f} photos/s, "
        f"{1000 * inference / n:.1f} ms/photo)"
    )
    if selecting:
        embeddings = model.normalize(np.concatenate(vectors))
        quality = scores(embeddings, prompts.directions, args.weights)
        ranked = np.argsort(-quality, kind="stable")
        groups = {}
        keep = distinct(embeddings, ranked, args.similarity, None if args.no_report else groups)
        selected = balanced([photos[i] for i in keep], source, args.count)
        chosen = perf_counter()
        print(
            f"Selected {len(selected)}/{args.count} from {len(keep)} distinct photos "
            f"in {chosen - processed:.2f}s",
            flush=True,
        )
        if len(selected) < args.count:
            hint = " Try a higher --similarity." if len(keep) < n and args.similarity < 1 else ""
            print(f"Fewer distinct photos than requested.{hint}", file=sys.stderr)
        copies = export(selected, output)
        print(f"Copied {len(selected)} photos to {output} in {perf_counter() - chosen:.2f}s")
        if not args.no_report:
            path = output / ("report" if miniatures is not None else "report.html")
            print(f"Building {args.report} report…", flush=True)
            report.write(
                path,
                source,
                copies,
                photos,
                embeddings,
                quality,
                prompts,
                args.categories,
                args.weights,
                groups=groups,
                miniatures=miniatures,
                target=args.count,
                skipped=len(paths) - n,
                similar=n - len(keep),
                cutoff=args.similarity,
                seconds=perf_counter() - start,
            )
            print(f"Report: {path}")
            if miniatures is not None:
                print(
                    f"Open with: uv run --offline python -m photo_selector serve {shlex.quote(str(output))}"
                )
    print(f"Total {perf_counter() - start:.2f}s")


def main(argv: list[str] | None = None) -> int:
    try:
        run(arguments(argv))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
