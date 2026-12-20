"""Opt-in acceptance against a configured real DeepSeek Messages provider."""
import asyncio
from contextlib import contextmanager
import csv
from dataclasses import replace
from io import StringIO
import json
import socket
import subprocess
from tempfile import TemporaryDirectory

import uvicorn

from fdx.adapters.harness.docker_runner import IMAGE, approved
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, now, row, rows, uid
from fdx.application.audit import findings_view
from fdx.application.cases import import_quote, revision_for
from fdx.application.investigate import persist_receipt, skill_content, strict_json
from fdx.application.jobs import Worker, enqueue
from fdx.application.seed import seed
from fdx.bootstrap import compose
from fdx.domain.models import Actor
from fdx.ports.harness import HarnessFailure, HarnessUnavailable
from fdx.routes.internal import internal_app
from fdx.settings import ROOT, Settings
from fixtures.generate import QUOTE_FIELDS, QUOTE_V1

SESSIONS = 7


@contextmanager
def bind_private():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        yield sock


def synthetic_quote(services, actor, *, shuffle=False, challenge=0):
    ids = {}
    data = StringIO()
    csv_writer = csv.DictWriter(data, fieldnames=QUOTE_FIELDS)
    csv_writer.writeheader()
    template = reversed(QUOTE_V1) if shuffle else iter(QUOTE_V1)
    for base in template:
        key = "X" + uid().split("-")[0] if shuffle else base["line_id"]
        ids[base["line_id"]] = key
        price = base["unit_vnd"] + challenge if base["line_id"] == "L1" else base["unit_vnd"]
        csv_writer.writerow(dict(base, line_id=key, unit_vnd=price))
    imported = import_quote(services.store, services.rules, actor, "dsh-challenge.csv", data.getvalue().encode(),
                            trusted_fixture=True)
    return imported, ids


async def smoke(services, buyer, imported, line_id, *, disabled=False):
    store = services.store
    session = uid()
    with store.write() as cx:
        rev = revision_for(cx, buyer.workspace, imported["revision_id"])
        owner = dict(workspace=buyer.workspace, case_id=rev["case_id"], revision_id=rev["id"])
        assigned = row(cx, s.lines, **owner, line_id=line_id)
        expected = assigned["evidence_id"]
        run_id = add(cx, s.runs, **owner, actor_id=buyer.id, session_id=session, mode="dsh_smoke",
                     status="running", data={}, dedupe=session, adapter="DeepSeek Harness + Dat ToolExecutor")
        run = row(cx, s.runs, id=run_id)
    token = services.gateway.issue(run, line_id, ["get_line"])
    harness = approved(services.settings)
    if disabled:
        async def unavailable(*_):
            return None
        harness.lookup = unavailable
    status = "manual_review"
    try:
        receipt = await harness.run(
            session=session, model=services.settings.model,
            system="You may use your assigned evidence tool once. Return only the obtained evidence ID as JSON.",
            task=f"Call get_line for {line_id}. Reply with JSON {{\"line_id\":\"{line_id}\",\"evidence_ids\":[\"ID from the tool\"]}}.",
            tools=["get_line"], line_id=line_id, lookup_token=token,
        )
        if disabled:
            raise AssertionError("A disabled callback passed the live proof check")
        final = strict_json(receipt.final)
        with store.read() as cx:
            gateway_calls = rows(cx, s.tool_calls, workspace=buyer.workspace, run_id=run_id)
        if (receipt.source != "approved_provider" or receipt.session != session
                or not any(c["tool"] == "get_line" and c["evidence_ids"] == [expected] for c in receipt.calls)
                or not any(c["code"] == "ok" and c["evidence_ids"] == [expected] for c in gateway_calls)
                or final != {"line_id": line_id, "evidence_ids": [expected]}):
            raise HarnessFailure("invalid_dynamic_id_challenge")
        status = "completed"
        proof = dict(run_id=run_id, session=receipt.session, requests=receipt.requests, tool_calls=receipt.calls,
                     final_citations=[expected], validation="passed", source=receipt.source, at=now())
        persist_receipt(session, proof)
        print("PASS real get_line challenge")
        return expected
    except HarnessFailure as exc:
        if disabled and str(exc) in {"round_trip_missing", "lookup_budget", "request_budget", "model_timeout"}:
            persist_receipt(session, {"run_id": run_id, "session": session, "validation": "disabled_callback_rejected",
                                      "source": "approved_provider", "code": str(exc), "at": now()})
            print("PASS disabled callback prevented live verification")
            return None
        raise
    finally:
        services.gateway.revoke(run_id)
        with store.write() as cx:
            cx.execute(s.runs.update().where(s.runs.c.id == run_id).values(status=status))


async def full_case(services, buyer, imported, ids):
    worker = Worker(services.store, services.rules, services.investigator)
    with services.store.write() as cx:
        rev = revision_for(cx, buyer.workspace, imported["revision_id"])
        enqueue(cx, rev, buyer, "rules", "live-fixture-rules", {}, "Dat history")
    await worker.step()
    with services.store.read() as cx:
        results = {r["line_id"]: r for r in findings_view(cx, rev)["items"]}
    calls = []
    for key, question, action in (("L1", "explain", "explain_gap"), ("L4", "clarify", "ask_buyer")):
        finding = results[ids[key]]
        with services.store.write() as cx:
            selected, text = skill_content(cx, buyer.workspace)
            run_id = enqueue(cx, rev, buyer, "dsh", uid(), {
                "instructions": text, "question": question, "finding_id": finding["id"],
            }, "DeepSeek Harness + Dat ToolExecutor", selected)
        await worker.step()
        with services.store.read() as cx:
            result = row(cx, s.runs, id=run_id)
            lookups = rows(cx, s.tool_calls, workspace=buyer.workspace, run_id=run_id)
        outcome = result["data"].get("result", {})
        if result["status"] != "completed" or not result["data"].get("verified") or outcome.get("action") != action:
            raise HarnessFailure(result["error"] or "incorrect_investigation")
        calls.append({entry["tool"] for entry in lookups if entry["code"] == "ok"})
        print(f"PASS {question} investigation through {len(calls[-1])} distinct lookups")
    if calls[0] == calls[1]:
        raise HarnessFailure("investigations_did_not_diverge")


async def campaign(settings, directory):
    with bind_private() as sock:
        settings = replace(settings, data=directory, internal_port=sock.getsockname()[1])
        services = compose(settings)
        seed(services.store)
        app = internal_app(services.gateway)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        running = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if running.done():
                        running.result()
                        raise HarnessUnavailable("gateway_not_started")
                    await asyncio.sleep(0.05)
            with services.store.read() as cx:
                buyer = Actor(**{k: v for k, v in row(cx, s.actors, handle="buyer").items() if k != "created_at"})
            original, normal = synthetic_quote(services, buyer)
            alternate, shuffled = synthetic_quote(services, buyer, shuffle=True)
            second, variant = synthetic_quote(services, buyer, challenge=1)
            first_id = await smoke(services, buyer, original, normal["L1"])
            second_id = await smoke(services, buyer, second, variant["L1"])
            if first_id == second_id:
                raise HarnessFailure("evidence_id_reused")
            await smoke(services, buyer, second, variant["L1"], disabled=True)
            await full_case(services, buyer, original, normal)
            await full_case(services, buyer, alternate, shuffled)
        finally:
            server.should_exit = True
            await running
            services.store.engine.dispose()


def main():
    settings = Settings()
    blockers = settings.live_blockers()
    if blockers:
        raise SystemExit("BLOCKED live DSH. Configure: " + ", ".join(blockers))
    if subprocess.run(["docker", "image", "inspect", IMAGE], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=8).returncode:
        raise SystemExit("BLOCKED live DSH. Run make dsh-build on Docker Desktop.")
    print(f"Running up to {SESSIONS} synthetic SDK sessions with cumulative ceiling USD {settings.spend_limit * SESSIONS}.")
    private = ROOT / ".fdx"
    private.mkdir(mode=0o700, exist_ok=True)
    path = ROOT / "artifacts" / "live" / "acceptance.json"
    path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    path.write_text(json.dumps({"status": "RUNNING", "model": settings.model, "at": now()}) + "\n")
    try:
        with TemporaryDirectory(dir=private, prefix="live-") as path_name:
            from pathlib import Path
            asyncio.run(campaign(settings, Path(path_name)))
    except (HarnessFailure, HarnessUnavailable, AssertionError, ValueError, TimeoutError) as exc:
        path.write_text(json.dumps({"status": "FAIL", "model": settings.model, "at": now(),
                                    "code": type(exc).__name__}) + "\n")
        raise SystemExit(f"FAIL live DSH ({type(exc).__name__}). Review sanitized artifacts/live receipts.") from None
    path.write_text(json.dumps({"status": "PASS", "model": settings.model, "at": now(), "sessions": SESSIONS}) + "\n")
    print("PASS approved live SDK, dynamic IDs, disabled-callback negative and original/shuffled investigations.")


if __name__ == "__main__":
    main()
