import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "fdx-dsh:0.3.0rc2-1"


def main():
    context = ROOT / ".cache" / "dsh-context"
    context.mkdir(exist_ok=True, parents=True)
    runtime = ROOT / "runtime" / "dsh"
    for name in ("Dockerfile", "requirements.lock", "reviewed.patch.yml", "runner.py"):
        shutil.copyfile(runtime / name, context / name)
        (context / name).chmod(0o644)
    plugin = ROOT / "plugins" / "fdx-procurement"
    dest = context / "plugin"
    dest.mkdir(exist_ok=True)
    shutil.copytree(plugin / "src", dest / "src", dirs_exist_ok=True)
    for name in ("package.json", "pnpm-lock.yaml", "pnpm-workspace.yaml", "tsconfig.json", "cordis.patch.yml"):
        shutil.copyfile(plugin / name, dest / name)
        (dest / name).chmod(0o644)
    subprocess.run(["docker", "build", "--tag", IMAGE, str(context)], check=True)


if __name__ == "__main__":
    main()
