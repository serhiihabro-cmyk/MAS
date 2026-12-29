#!/usr/bin/env python3
"""Verify and reconstruct the original ZIP archives; optionally unpack EXP-02."""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path, PurePosixPath

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_name(name):
    if PurePosixPath(name).name != name or name in ("", ".", ".."):
        raise ValueError(f"Invalid archive/part name: {name}")
    return name

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("restored"))
    parser.add_argument("--extract-main", action="store_true")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    base = repo / "archives"
    index = json.loads((base / "manifest.json").read_text())
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for item in index:
        target = out / safe_name(item["archive"])
        temp = target.with_name(target.name + ".tmp")
        with temp.open("wb") as dst:
            for part in item["parts"]:
                source = base / safe_name(part["file"])
                if source.stat().st_size != part["bytes"] or digest(source) != part["sha256"]:
                    raise ValueError(f"Corrupt part: {source.name}")
                with source.open("rb") as src:
                    shutil.copyfileobj(src, dst)
        if temp.stat().st_size != item["bytes"] or digest(temp) != item["sha256"]:
            raise ValueError(f"Corrupt reconstructed archive: {target.name}")
        with zipfile.ZipFile(temp) as z:
            if z.testzip() is not None:
                raise ValueError(f"CRC failure: {target.name}")
        temp.replace(target)
        print("OK", target.name)
    if args.extract_main:
        dest = out / "exp02-main"
        if dest.exists():
            raise FileExistsError(f"Choose a fresh output directory: {dest}")
        dest.mkdir()
        names = ["evolutionary-mas-exp02-main.zip"] + [
            f"evolutionary-mas-exp02-main-raw-{i}.zip" for i in range(1, 6)]
        seen = set()
        for name in names:
            with zipfile.ZipFile(out / name) as z:
                for entry in z.infolist():
                    path = PurePosixPath(entry.filename)
                    if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                        raise ValueError(f"Unsafe member: {entry.filename}")
                    if entry.is_dir():
                        continue
                    if entry.filename in seen or entry.external_attr >> 16 & 0o170000 == 0o120000:
                        raise ValueError(f"Duplicate or symlink: {entry.filename}")
                    seen.add(entry.filename)
                    z.extract(entry, dest)
        manifest = json.loads((dest / "results/manifest.json").read_text())
        for name, expected in manifest.items():
            p = dest / "results" / name
            if digest(p) != expected:
                raise ValueError(f"EXP-02 manifest mismatch: {name}")
        print(f"EXP-02: verified {len(manifest)} result files in {dest}")

if __name__ == "__main__":
    main()
