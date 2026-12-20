"""Run only the FDX project processes and stop the groups we own."""
import argparse
from contextlib import nullcontext, suppress
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep

ROOT = Path(__file__).resolve().parents[1]
PIDFILE = ROOT / ".fdx" / "dev.pid.json"
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "apps/api")]

def owned_pid():
    if not PIDFILE.is_file():
        return None
    pid = json.loads(PIDFILE.read_text())["pid"]
    try:
        command = subprocess.check_output(["ps", "-p", str(pid), "-o", "command="], text=True).strip()
    except subprocess.CalledProcessError:
        return None
    return pid if str(Path(__file__).resolve()) in command else None


def stop():
    pid = owned_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        print(f"Stopping FDX process supervisor {pid}.")
    else:
        print("No running FDX process supervisor found.")


def supervise(settings, e2e=False, production=False):
    from fdx.adapters.sqlite.store import Store
    from fdx.application.seed import seed

    if not settings.synthetic:
        raise SystemExit("Set FDX_SYNTHETIC=1 for the demo.")
    if min(settings.api_port, settings.internal_port, settings.web_port) < 1:
        raise SystemExit("Check the three loopback port settings.")
    seed(Store(settings.data))
    children = []
    stop_requested = False

    def stopping(*_):
        nonlocal stop_requested
        stop_requested = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stopping)

    def spawn(args, **options):
        children.append(subprocess.Popen(args, start_new_session=True, **options))

    env = {**os.environ, "PYTHONPATH": os.pathsep.join((str(ROOT / "apps/api"), str(ROOT))),
           "PYTHONDONTWRITEBYTECODE": "1", "FDX_DATA_DIR": str(settings.data),
           "FDX_WEB_PORT": str(settings.web_port), "FDX_API_PORT": str(settings.api_port),
           "FDX_INTERNAL_PORT": str(settings.internal_port), "NEXT_TELEMETRY_DISABLED": "1"}
    if e2e:
        env["FDX_DSH_ENABLED"] = "0"
    python = sys.executable
    try:
        for entry, port, extra in [
            ("fdx.main:app", settings.api_port, []),
            ("fdx.main:gateway_app", settings.internal_port, ["--factory"]),
        ]:
            spawn([python, "-m", "uvicorn", entry, "--host", "127.0.0.1", "--port", str(port),
                   "--no-access-log", *extra], env=env)
        spawn([python, "-m", "fdx.worker"], env=env)
        spawn(["pnpm", "exec", "next", "start" if production else "dev",
               "--hostname", "127.0.0.1", "--port", str(settings.web_port)], cwd=ROOT / "apps/web", env=env)
        print(f"FDX web http://127.0.0.1:{settings.web_port} | API http://127.0.0.1:{settings.api_port}/health", flush=True)
        while not stop_requested:
            if any(child.poll() is not None for child in children):
                raise SystemExit("An FDX process exited. Check the startup output above.")
            sleep(0.25)
    finally:
        for child in children:
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)
        for child in children:
            try:
                child.wait(timeout=7)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()


def main():
    from fdx.settings import Settings

    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--e2e", action="store_true")
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    if args.stop:
        stop()
        return
    PIDFILE.parent.mkdir(mode=0o700, exist_ok=True)
    if not args.e2e and owned_pid():
        raise SystemExit("FDX is already running. Use make stop to stop the project processes.")
    scratch = TemporaryDirectory(dir=PIDFILE.parent, prefix="e2e-") if args.e2e else nullcontext(None)
    with scratch as directory:
        if directory:
            settings = Settings(data=Path(directory), dsh_enabled=False, web_port=int(os.getenv("FDX_E2E_WEB", "13210")),
                                api_port=int(os.getenv("FDX_E2E_API", "18210")),
                                internal_port=int(os.getenv("FDX_E2E_INTERNAL", "18211")))
        else:
            settings = Settings()
            PIDFILE.write_text(json.dumps({"pid": os.getpid()}) + "\n")
        try:
            supervise(settings, e2e=args.e2e, production=args.production)
        finally:
            if not args.e2e and owned_pid() == os.getpid():
                PIDFILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
