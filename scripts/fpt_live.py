"""Opt-in FPT identity acceptance against the real Messages endpoint."""
import argparse
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import uvicorn

from fdx.adapters.harness.docker_runner import IMAGE
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import now, row
from fdx.application.fpt import get_actor
from fdx.application.fpt_identity import queue_identity
from fdx.application.jobs import Worker
from fdx.application.seed import seed
from fdx.bootstrap import compose
from fdx.ports.harness import HarnessFailure, HarnessUnavailable
from fdx.routes.internal import internal_app
from fdx.settings import IDENTITY_PROVIDER_LABELS, ROOT, Settings
from scripts.dsh_live import bind_private


async def campaign(settings, directory, provider):
    with bind_private() as sock:
        settings = replace(settings, data=directory, internal_port=sock.getsockname()[1])
        services = compose(settings)
        seed(services.store)
        server = uvicorn.Server(uvicorn.Config(internal_app(services.gateway), log_level="warning", access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        task.result()
                        raise HarnessUnavailable("gateway_not_started")
                    await asyncio.sleep(0.05)
            with services.store.read() as cx:
                acct = row(cx, s.actors, handle="analyst")
                analyst = get_actor(cx, acct["id"], acct["workspace"])
            worker = Worker(services.store, services.rules, identity=services.fpt_investigator)
            evidence = set()
            for key, expected in (("I131", "propose"), ("I-CONFLICT", None)):
                print(f"Checking synthetic observation {key}.", flush=True)
                with services.store.read() as cx:
                    observed = row(cx, s.fpt_observations, record_key=key)
                    source_id = observed["source_id"]
                run_id = queue_identity(services.store, analyst, settings, services.rules, observed["id"], provider=provider)
                await worker.step()
                with services.store.read() as cx:
                    outcome = row(cx, s.runs, id=run_id)
                final = outcome["data"].get("result", {})
                if (outcome["status"] != "completed" or not outcome["data"].get("verified")
                        or source_id not in final.get("evidence_ids", [])):
                    raise HarnessFailure(outcome["error"] or "missing_identity_evidence")
                if expected and (final["action"] != expected or final["candidate_id"] != "M185-GREY"):
                    raise HarnessFailure("incorrect_same_product")
                if not expected and final["action"] == "propose":
                    raise HarnessFailure("conflicting_product_accepted")
                evidence.add(source_id)
                print("PASS FPT identity evidence", "same product" if expected else "conflicting variant")
            assert len(evidence) == 2
        finally:
            server.should_exit = True
            await task
            services.store.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=IDENTITY_PROVIDER_LABELS, default="deepseek")
    provider = parser.parse_args().provider
    settings = Settings()
    selected = settings.for_identity(provider)
    if blockers := selected.live_blockers():
        raise SystemExit("BLOCKED FPT live DSH. Configure: " + ", ".join(blockers))
    if subprocess.run(["docker", "image", "inspect", IMAGE], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=8).returncode:
        raise SystemExit("BLOCKED FPT live DSH. Run make dsh-build.")
    print(f"Running two {IDENTITY_PROVIDER_LABELS[provider]} identity sessions on synthetic data, "
          f"with a combined ceiling of USD {selected.spend_limit * 2}.", flush=True)
    artifacts = ROOT / "artifacts" / "live"
    artifacts.mkdir(mode=0o700, parents=True, exist_ok=True)
    database = ROOT / ".fdx"
    database.mkdir(mode=0o700, parents=True, exist_ok=True)
    report = artifacts / ("fpt-acceptance.json" if provider == "deepseek" else "fpt-qwen-acceptance.json")
    status = {"status": "RUNNING", "at": now(), "model": selected.model, "provider": provider}
    report.write_text(json.dumps(status) + "\n", encoding="utf-8")
    try:
        with TemporaryDirectory(dir=database, prefix="fpt-live-") as directory:
            asyncio.run(campaign(settings, Path(directory), provider))
    except (HarnessFailure, HarnessUnavailable, AssertionError, ValueError, TimeoutError) as exc:
        code = type(exc).__name__
        # Harness errors use internal reason codes. Provider bodies, prompts and keys stay out of this report.
        if isinstance(exc, (HarnessFailure, HarnessUnavailable)) and re.fullmatch(r"[a-z][a-zA-Z0-9_]{0,63}", str(exc)):
            code = str(exc)
        report.write_text(json.dumps(dict(status, status="FAIL", code=code)) + "\n", encoding="utf-8")
        detail = " The API account has insufficient balance. Check the provider's billing page." if code == "provider_http_402" else ""
        raise SystemExit(f"FAIL FPT live DSH ({code}).{detail}") from None
    report.write_text(json.dumps(dict(status, status="PASS", sessions=2)) + "\n", encoding="utf-8")
    print("PASS real FPT identity sessions and source receipts.")


if __name__ == "__main__":
    main()
