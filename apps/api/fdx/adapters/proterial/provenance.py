"""Verify the bundled Proterial dependency against the reviewed source manifest."""
import hashlib
import json
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[5]
SOURCE_ROOT = PROJECT / "vendor" / "proterial"
MANIFEST = PROJECT / "docs" / "proterial-source.json"
PACKAGES = ("dw_fso_dw2_ccdc", "dw_platform", "dw_agent_runtime", "dw_kernel", "dw_observability")


def package_sources(root: Path = SOURCE_ROOT) -> list[Path]:
    return [root / "packages" / "python" / package / "src" for package in PACKAGES]


def imported_files(root: Path = SOURCE_ROOT) -> set[str]:
    files = set()
    for name, module in list(sys.modules.items()):
        package = name.split(".")[0]
        if package not in PACKAGES:
            continue
        filename = getattr(module, "__file__", None)
        expected = root / "packages" / "python" / package / "src" / package
        if filename is None or not Path(filename).resolve().is_relative_to(expected):
            raise RuntimeError(f"Unexpected Proterial import origin for {name}")
        files.add(Path(filename).resolve().relative_to(root).as_posix())
    return files


def check() -> str:
    root = SOURCE_ROOT
    record = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for path, digest in record["files"].items():
        full = (root / path).resolve()
        if not full.is_relative_to(root) or not full.is_file() or hashlib.sha256(full.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Bundled Proterial file is missing or changed: {path}. Restore the reviewed copy.")
    missing = imported_files(root) - record["files"].keys()
    if missing:
        raise RuntimeError(f"Proterial imports missing from reviewed manifest: {', '.join(sorted(missing))}")
    return record["commit"]
