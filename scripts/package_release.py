#!/usr/bin/env python3
"""Stage clean, self-contained upload bundles for Hugging Face Datasets and Kaggle Datasets under build/."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build"
HF_DIR = BUILD_DIR / "huggingface"
KG_DIR = BUILD_DIR / "kaggle"
GITHUB_BLOB_BASE = "https://github.com/86hc-compliance/global-corporate-identifiers/blob/main/"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/86hc-compliance/global-corporate-identifiers/main/"

DIST_FILES = [
    "corporate_identifiers.sqlite",
    "jurisdictions.csv",
    "corporate_identifiers.csv",
    "official_registries.csv",
    "kyb_jurisdiction_profiles.csv",
    "coverage_matrix.json",
    "corporate_identifiers_full.json",
    "SHA256SUMS.txt",
]

DOC_FILES = ["METHODOLOGY.md", "CITATION.cff", "LICENSE", "LICENSE-CODE", "LICENSE-DATA", "CHANGELOG.md"]
ASSET_FILES = ["assets/global-overview.svg"]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_bundle_datapackage(dest: Path) -> int:
    root_dp = json.loads((ROOT / "datapackage.json").read_text(encoding="utf-8"))
    kept: list[dict] = []
    for res in root_dp["resources"]:
        target = dest / res["path"]
        if target.is_file():
            entry = dict(res)
            entry["bytes"] = target.stat().st_size
            entry["hash"] = f"sha256:{_sha256(target)}"
            kept.append(entry)
    bundle_dp = dict(root_dp)
    bundle_dp["resources"] = kept
    (dest / "datapackage.json").write_text(json.dumps(bundle_dp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    missing = [r["path"] for r in kept if not (dest / r["path"]).is_file()]
    if missing:
        raise RuntimeError(f"Bundle {dest} has dangling datapackage paths: {missing}")
    return len(kept)


def _rewrite_kaggle_readme_links(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        prefix, target = match.group(1), match.group(2)
        if target.startswith(("http://", "https://", "#", "mailto:")):
            return match.group(0)
        clean = target.lstrip("./")
        if clean.endswith((".svg", ".png", ".jpg", ".webp")):
            return f"{prefix}{GITHUB_RAW_BASE}{clean})"
        return f"{prefix}{GITHUB_BLOB_BASE}{clean})"
    return re.sub(r"(\]\()([^)\s]+)\)", repl, text)


def _copy_common(dest: Path) -> None:
    (dest / "dist").mkdir(parents=True, exist_ok=True)
    for fname in DIST_FILES:
        shutil.copy2(ROOT / "dist" / fname, dest / "dist" / fname)
    for fname in DOC_FILES:
        shutil.copy2(ROOT / fname, dest / fname)
    for rel in ASSET_FILES:
        src = ROOT / rel
        if src.is_file():
            dst = dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def main() -> int:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    HF_DIR.mkdir(parents=True, exist_ok=True)
    KG_DIR.mkdir(parents=True, exist_ok=True)

    _copy_common(HF_DIR)
    shutil.copy2(ROOT / "platforms" / "huggingface" / "README.md", HF_DIR / "README.md")
    hf_res = _write_bundle_datapackage(HF_DIR)

    _copy_common(KG_DIR)
    kg_readme = _rewrite_kaggle_readme_links((ROOT / "README.md").read_text(encoding="utf-8"))
    (KG_DIR / "README.md").write_text(kg_readme, encoding="utf-8", newline="\n")
    shutil.copy2(ROOT / "platforms" / "kaggle" / "dataset-metadata.json", KG_DIR / "dataset-metadata.json")
    kg_res = _write_bundle_datapackage(KG_DIR)

    meta = json.loads((KG_DIR / "dataset-metadata.json").read_text(encoding="utf-8"))
    if not meta.get("resources"):
        print("WARNING: platforms/kaggle/dataset-metadata.json has no 'resources' entries.", file=sys.stderr)

    print(f"Staged Hugging Face bundle: {HF_DIR} ({sum(1 for p in HF_DIR.rglob('*') if p.is_file())} files, datapackage={hf_res} resources)")
    print(f"Staged Kaggle bundle:       {KG_DIR} ({sum(1 for p in KG_DIR.rglob('*') if p.is_file())} files, datapackage={kg_res} resources)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
