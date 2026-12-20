import os
from pathlib import Path

from fdx.adapters.proterial import provenance
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def local_env():
    config = {}
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip().startswith(("FDX_", "DEEPSEEK_", "PROTERIAL_")):
                config[key.strip()] = value.strip().strip("\"'")
    return {**config, **os.environ}


def tool(command):
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=8, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def main():
    config = local_env()
    print("FDX root:", ROOT)
    print("Bundled Proterial root:", provenance.SOURCE_ROOT)
    print("Reviewed Proterial source commit:", provenance.check())
    print("Python:", sys.version.split()[0], "| Node:", tool(["node", "--version"]), "| pnpm:", tool(["pnpm", "--version"]))
    print("Docker daemon:", tool(["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}} {{.Server.Version}}"]))
    print("Selected imports:", "ready" if tool([sys.executable, "-c",
          "from fdx.adapters.proterial import rules, runtime; print('ready')"]) == "ready" else "run make setup")
    for name, default in [("FDX_WEB_PORT", 3210), ("FDX_API_PORT", 8210), ("FDX_INTERNAL_PORT", 8211)]:
        try:
            port = int(config.get(name, str(default)))
            with socket.socket() as sock:
                sock.settimeout(0.2)
                status = "listening" if sock.connect_ex(("127.0.0.1", port)) == 0 else "available"
            print(f"{name}: {port} ({status})")
        except (OSError, ValueError, OverflowError):
            print(f"{name}: invalid or unavailable in this environment")
    for key in ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "FDX_APPROVED_PROVIDER_HOST", "FDX_DSH_LIVE_OPT_IN",
                "FDX_DSH_MAX_SPEND_USD", "FDX_REPLAY_MAX_SPEND_USD"):
        print(f"{key}: {'present' if config.get(key) else 'absent'}")


if __name__ == "__main__":
    main()
