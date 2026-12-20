from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, now, row, rows
from fdx.application.audit import findings_view
from fdx.application.cases import import_quote, revision_for
from fdx.application.jobs import Worker, claim, enqueue
from fdx.application.seed import seed
from fdx.domain.models import Actor
from tests.unit.test_pricing import FIXTURES, RULES


async def test_expired_worker_lease_recovers_without_double_results(tmp_path):
    store = Store(tmp_path)
    seed(store)
    with store.read() as cx:
        who = row(cx, s.actors, handle="buyer")
    actor = Actor(**{k: v for k, v in who.items() if k != "created_at"})
    file = FIXTURES / "01_quote_v1.xlsx"
    sample = import_quote(store, RULES, actor, file.name, file.read_bytes())
    with store.write() as cx:
        rev = revision_for(cx, actor.workspace, sample["revision_id"])
        run_id = enqueue(cx, rev, actor, "rules", "single", {}, "Dat")
    old, job_id, _ = claim(store)
    assert old["id"] == run_id
    assert claim(store) is None
    with store.write() as cx:
        cx.execute(s.jobs.update().where(s.jobs.c.id == job_id).values(lease=now(-2)))
    store.engine.dispose()
    reopened = Store(tmp_path)
    assert await Worker(reopened, RULES).step()
    with reopened.read() as cx:
        output = findings_view(cx, rev)
        assert len(output["items"]) == 4
        assert row(cx, s.jobs, run_id=run_id)["attempts"] == 2
        assert [e["kind"] for e in rows(cx, s.events, run_id=run_id)] == [
            "queued", "started", "interrupted", "started", "completed",
        ]
