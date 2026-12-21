import json
import subprocess

import httpx

from fdx.adapters.harness.docker_runner import IMAGE
from fdx.adapters.proterial import provenance
from fdx.adapters.sqlite.store import Store
from fdx.settings import ROOT, Settings
from fdx.application.fpt import DB_HEAD


def main():
    settings = Settings()
    commit = provenance.check()
    print(f"PASS reviewed Proterial source {commit[:12]}")
    with Store(settings.data).read() as cx:
        try:
            version = cx.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
        except Exception:
            version = None
    print("PASS demo database is migrated" if version == DB_HEAD else "BLOCKED demo database: run make setup and make seed")
    try:
        info = httpx.get(f"http://127.0.0.1:{settings.web_port}/api/capabilities", timeout=4, trust_env=False)
        print("PASS browser proxy and API" if info.is_success else "BLOCKED browser proxy or API unready")
    except httpx.HTTPError:
        print("BLOCKED browser URL: run make dev")
    try:
        docker = subprocess.run(["docker", "image", "inspect", IMAGE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=8).returncode == 0
    except (OSError, subprocess.SubprocessError):
        docker = False
    print("PASS pinned isolated image installed" if docker else "BLOCKED runner image: start Docker Desktop and run make dsh-build")
    receipt = ROOT / "artifacts" / "live" / "fpt-acceptance.json"
    if receipt.is_file() and json.loads(receipt.read_text()).get("status") == "PASS":
        print("PASS correlated live DSH acceptance receipt")
    else:
        print("BLOCKED live provider evidence")
        for blocker in settings.live_blockers():
            print(f"  Configure {blocker}")
        if not settings.live_blockers():
            print("  Run make dsh-live with the approved provider.")
    print("See docs/acceptance.md for output assessments, restart and browser checks.")


if __name__ == "__main__":
    main()
