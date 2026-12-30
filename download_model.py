"""One-time installation. The selection and benchmark commands have no network code."""

import hashlib
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

REVISION = "757d59c9c6870a76a4b0306f05f5061bca15c39f"
BASE = f"https://huggingface.co/Xenova/mobileclip_s0/resolve/{REVISION}"
FILES = {
    "onnx/vision_model.onnx": "17d3c037b1d488c10c50e09f6009ea5a198caef4e0e8f4ea5617b7cb2d067ac0",
    "onnx/text_model.onnx": "f6e9bd5742bfc515889e901634d8a2ff2a57fab8564e4ad3760e800b1a51b77c",
    "tokenizer.json": "72ed5c96db5729294468543e4bc75fce14ca63f58e37300290189ba1c1e52b85",
}


def install(directory: Path) -> None:
    directory.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        target = directory / Path(name).name
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            source = target
            if not target.exists():
                print(f"Downloading {name}", flush=True)
                source = Path(tmp) / target.name
                with urlopen(f"{BASE}/{name}", timeout=90) as response, source.open("xb") as out:
                    shutil.copyfileobj(response, out)
            with source.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise SystemExit(f"Checksum mismatch for {name}. Check {target} and retry.")
            if source != target:
                target.hardlink_to(source)
            print(f"Verified {target.name}")


if __name__ == "__main__":
    install(Path(__file__).resolve().parent / "models")
