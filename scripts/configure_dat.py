"""Register the bundled Proterial packages in the private FDX environment."""
import argparse
import sys
import sysconfig
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--core-only", action="store_true")
    args = parser.parse_args()
    if not Path(sys.prefix).resolve().is_relative_to(PROJECT / ".venv"):
        raise SystemExit("Run this script with .venv/bin/python")
    sys.path.insert(0, str(PROJECT / "apps" / "api"))
    from fdx.adapters.proterial import provenance

    provenance.check()
    paths = provenance.package_sources()
    if args.core_only:
        paths = paths[:2]
    for path in paths:
        if not path.is_dir() or "\n" in str(path):
            raise SystemExit(f"Missing or invalid Proterial package directory: {path}")
    (Path(sysconfig.get_path("purelib")) / "fdx_proterial.pth").write_text(
        "\n".join(map(str, paths)) + "\n", encoding="utf-8"
    )
    print(f"Configured {len(paths)} bundled Proterial package paths")


if __name__ == "__main__":
    main()
