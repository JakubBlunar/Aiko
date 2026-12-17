"""Package only the reviewed runtime JSON, retaining the original artwork and marks."""

import base64
import gzip
import hashlib
import json
from pathlib import Path

from wardrobe import verify_assets

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / "tools/rig-studio/private"
OUTPUT = ROOT / "app/core/persona/models/aiko"
# Protect both visible prints, including both trouser panels. These checks do
# not identify the original creator's watermark or establish distribution rights.
PRINTS = {
    "Tee / print": "4986297220fe5279102b678af6aa054d1df18941a48cea110f928a26c36d9228",
    "Joggers / leg.L": "e558c230e704aa2d215ca7f892515cd25dc214c00868d8041949d8a17421d7f9",
    "Joggers / leg.R": "2209b61414c43bd3e57a26d07eb754823f4b34019ea353da5a706ecb494a7f8c",
}


def main():
    raw = (PRIVATE / "aiko-flow/preview.json").read_bytes()
    model = json.loads(raw)
    verify_assets(json.loads((PRIVATE / "aiko-trim/preview.json").read_bytes()), model)
    if not (OUTPUT / "LICENSE.md").is_file():
        raise ValueError("Missing model license")
    for name, digest in PRINTS.items():
        mesh = next(m for m in model["meshes"] if m["name"] == name)
        if hashlib.sha256(base64.b64decode(mesh["src"], validate=True)).hexdigest() != digest:
            raise ValueError(f"Review changes to the original print on {name}")
    if any(token in raw for token in (b":\\\\", b"file://", b"/Users/", b"/home/", b"https://")):
        raise ValueError("Unexpected local path or external reference in runtime file")
    target = OUTPUT / "aiko.json.gz"
    packed = gzip.compress(raw, compresslevel=9, mtime=0)
    if gzip.decompress(packed) != raw:
        raise ValueError("Packing changed the export")
    temp = target.with_suffix(".pending")
    temp.write_bytes(packed)
    temp.replace(target)
    print("JSON SHA-256", hashlib.sha256(raw).hexdigest())
    print("Package SHA-256", hashlib.sha256(packed).hexdigest(), len(packed), "bytes")


if __name__ == "__main__":
    main()
