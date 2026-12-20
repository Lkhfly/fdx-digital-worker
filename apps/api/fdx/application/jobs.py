import asyncio
from time import monotonic

from sqlalchemy import and_, or_, select, update

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, emit, now, row, scope, uid
from fdx.domain.models import DomainError, not_found
from fdx.ports.harness import HarnessFailure, HarnessUnavailable

TERMINAL = {"completed", "manual_review", "cancelled", "failed"}


def enqueue(cx, revision, actor, mode, dedupe, data, adapter, skill_hash=None):
    links = dict(workspace=revision["workspace"], case_id=revision["case_id"], revision_id=revision["id"])
    existing = row(cx, s.runs, **links, dedupe=dedupe)
    if existing:
        return existing["id"]
    run_id = add(cx, s.runs, **links, actor_id=actor.id, mode=mode, status="queued",
                 dedupe=dedupe, data=data, adapter=adapter, skill_hash=skill_hash)
    add(cx, s.jobs, **links, run_id=run_id, status="queued", attempts=0)
    emit(cx, row(cx, s.runs, **links, id=run_id), "queued", mode=mode)
    return run_id


def run_for(cx, workspace, run_id):
    run = row(cx, s.runs, workspace=workspace, id=run_id)
    if not run:
        raise not_found()
    return run


def cancel(store, actor, run_id):
    with store.write() as cx:
        run = run_for(cx, actor.workspace, run_id)
        if run["actor_id"] != actor.id:
            raise DomainError("Chỉ người tạo lượt chạy có thể hủy.", 403, code="forbidden")
        if run["status"] not in TERMINAL:
            cx.execute(update(s.runs).where(s.runs.c.id == run_id).values(status="cancelled"))
            cx.execute(update(s.jobs).where(s.jobs.c.run_id == run_id).values(status="cancelled", lease=None, claim=None))
            cx.execute(update(s.capabilities).where(s.capabilities.c.run_id == run_id).values(revoked=True))
            _inconclusive_replay(cx, run)
            emit(cx, run, "cancelled")
    return {"run_id": run_id}


def claim(store):
    with store.write() as cx:
        job = cx.execute(select(s.jobs).where(or_(
            s.jobs.c.status == "queued", and_(s.jobs.c.status == "running", s.jobs.c.lease <= now()),
        )).order_by(s.jobs.c.created_at).limit(1)).mappings().first()
        if not job:
            return None
        run = row(cx, s.runs, id=job["run_id"], **scope(job))
        if job["status"] == "running":
            emit(cx, run, "interrupted", attempt=job["attempts"])
            cx.execute(update(s.capabilities).where(s.capabilities.c.run_id == run["id"]).values(revoked=True))
        if job["attempts"] >= 2 or (run["mode"] != "rules" and job["attempts"]):
            # A paid attempt requires a fresh explicit retry. A rules job can be recovered safely.
            cx.execute(update(s.jobs).where(s.jobs.c.id == job["id"]).values(status="failed", lease=None, claim=None))
            cx.execute(update(s.runs).where(s.runs.c.id == run["id"]).values(status="failed", error="interrupted"))
            _inconclusive_replay(cx, run)
            emit(cx, run, "failed", code="interrupted")
            return None
        token = uid()
        stamp = dict(status="running", session_id=uid() if run["mode"] != "rules" else None)
        cx.execute(update(s.jobs).where(s.jobs.c.id == job["id"]).values(
            status="running", attempts=job["attempts"] + 1, lease=now(75), claim=token))
        cx.execute(update(s.runs).where(s.runs.c.id == run["id"]).values(**stamp))
        emit(cx, run, "started", attempt=job["attempts"] + 1)
        return dict(run, **stamp), job["id"], token


def _inconclusive_replay(cx, run):
    if run["mode"] == "skill_replay" and (identifier := run["data"].get("replay_id")):
        cx.execute(update(s.replay_results).where(
            s.replay_results.c.id == identifier, s.replay_results.c.workspace == run["workspace"]
        ).values(status="inconclusive"))


class Worker:
    def __init__(self, store, rules, investigate=None, replay=None, identity=None):
        self.store, self.rules, self.investigate, self.replay = store, rules, investigate, replay
        self.identity = identity

    async def _work(self, run):
        from fdx.application import audit
        if run["mode"] == "rules":
            output = await asyncio.to_thread(audit.compute, self.store, self.rules, run)
            return lambda cx: audit.persist(cx, run, output), {"rows": len(output)}
        if run["mode"] == "identity_dsh" and self.identity:
            return await self.identity(run)
        if run["mode"] == "dsh" and self.investigate:
            return await self.investigate(run)
        if run["mode"] in {"skill_proposal", "skill_replay"} and self.replay:
            return await self.replay(run)
        raise HarnessUnavailable("runtime_unavailable")

    async def step(self):
        receipt = claim(self.store)
        if not receipt:
            return False
        run, job_id, token = receipt
        start = monotonic()
        renew_at = start + 20
        task = asyncio.create_task(self._work(run))
        try:
            while not task.done():
                await asyncio.wait({task}, timeout=0.2)
                with self.store.read() as cx:
                    current = row(cx, s.jobs, id=job_id)
                if current["claim"] != token:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    return True
                if monotonic() >= renew_at:
                    with self.store.write() as cx:
                        cx.execute(update(s.jobs).where(s.jobs.c.id == job_id, s.jobs.c.claim == token)
                                   .values(lease=now(75)))
                    renew_at = monotonic() + 20
            save, summary = task.result()
            self._finish(run, job_id, token, "completed", None, start, save, summary)
        except (HarnessFailure, HarnessUnavailable) as exc:
            self._finish(run, job_id, token, "manual_review", str(exc), start, None, {})
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise
        except Exception:
            self._finish(run, job_id, token, "failed", "processing_error", start, None, {})
            raise
        return True

    def _finish(self, run, job_id, token, status, error, start, save, summary):
        elapsed = int((monotonic() - start) * 1000)
        with self.store.write() as cx:
            if not row(cx, s.jobs, id=job_id, claim=token, status="running"):
                return
            if save:
                save(cx)
            elif error:
                _inconclusive_replay(cx, run)
            cx.execute(update(s.jobs).where(s.jobs.c.id == job_id).values(status=status, lease=None, claim=None))
            cx.execute(update(s.runs).where(s.runs.c.id == run["id"]).values(
                status=status, error=error, elapsed_ms=elapsed))
            cx.execute(update(s.capabilities).where(s.capabilities.c.run_id == run["id"]).values(revoked=True))
            emit(cx, run, status, duration_ms=elapsed, **({"code": error} if error else summary))
