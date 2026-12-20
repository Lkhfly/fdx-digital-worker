"""Restore the approved Proterial files from a read-only source checkout."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from fdx.adapters.proterial import provenance


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Local Proterial Git checkout")
    args = parser.parse_args()
    record = json.loads(provenance.MANIFEST.read_text(encoding="utf-8"))
    source = args.source.resolve(strict=True)
    git = ["git", "-C", str(source), "show"]
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    verified = {}
    for path, digest in record["files"].items():
        data = subprocess.check_output([*git, f"{record['commit']}:{path}"], env=env)
        if sha256(data).hexdigest() != digest:
            raise SystemExit(f"The committed file differs from the reviewed digest: {path}")
        target = provenance.SOURCE_ROOT / path
        if not target.resolve().is_relative_to(provenance.SOURCE_ROOT):
            raise SystemExit(f"Unsafe bundle destination: {path}")
        verified[target] = data

    for target, data in verified.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"Restored {len(verified)} reviewed Proterial files from {record['commit']}")


if __name__ == "__main__":
    main()
