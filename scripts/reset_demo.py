"""Explicitly reset only the project-owned synthetic SQLite files."""
import sys

from fdx.application.seed import seed
from fdx.adapters.sqlite.store import Store
from fdx.settings import ROOT, Settings


def main():
    target = ROOT / ".fdx"
    if len(sys.argv) != 2 or sys.argv[1] != "RESET_SYNTHETIC":
        raise SystemExit("Confirmation required. Use make reset CONFIRM=RESET_SYNTHETIC.")
    if (not Settings().synthetic or Settings().data != target or target.is_symlink()
            or not target.resolve().is_relative_to(ROOT.resolve())):
        raise SystemExit("Reset only supports the project’s default .fdx synthetic database.")
    if (target / "dev.pid.json").is_file():
        raise SystemExit("Stop the FDX application with make stop before resetting its database.")
    from pathlib import Path
    paths = [target / name for name in ("fdx.sqlite3", "fdx.sqlite3-wal", "fdx.sqlite3-shm")]
    if any(path.is_symlink() for path in paths):
        raise SystemExit("Reset refused a linked database file.")
    for file in paths:
        file.unlink(missing_ok=True)
    seed(Store(Path(target)))
    print("Synthetic database recreated.")


if __name__ == "__main__":
    main()
