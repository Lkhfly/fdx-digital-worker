from alembic import command
from alembic.config import Config

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, add, row
from fdx.settings import ROOT, Settings
from fdx.application.learning import seed_learning
from fdx.application.fpt import seed_fpt
from fixtures.generate import CATALOGUE, PEER_ORDERS, REFERENCES, REQUESTS


def migrate(store: Store):
    cfg = Config(str(ROOT / "alembic.ini"))
    with store.engine.begin() as cx:
        cfg.attributes["connection"] = cx
        command.upgrade(cfg, "head")


def seed(store: Store):
    migrate(store)
    with store.write() as cx:
        workspaces = {}
        for code in ("W1", "W2"):
            existing = row(cx, s.workspaces, code=code)
            workspaces[code] = existing["id"] if existing else add(cx, s.workspaces, code=code)
        for handle, name, role, code in [
            ("buyer", "Minh Anh", "buyer", "W1"), ("reviewer", "Lan Phương", "reviewer", "W1"),
            ("analyst", "Quang Minh", "analyst", "W1"), ("other-buyer", "Ngọc Hà", "buyer", "W2"),
        ]:
            ws = workspaces[code]
            actor = row(cx, s.actors, handle=handle)
            actor_id = actor["id"] if actor else add(cx, s.actors, workspace=ws, handle=handle, name=name, role=role)
            if role == "analyst":
                for visible in workspaces.values():
                    if not row(cx, s.group_grants, actor_id=actor_id, visible_workspace=visible):
                        add(cx, s.group_grants, workspace=ws, actor_id=actor_id, visible_workspace=visible)
        for ws in workspaces.values():
            for sku, (vi, en, _spec) in CATALOGUE.items():
                for label in (vi, en):
                    if not row(cx, s.aliases, workspace=ws, label=label, sku=sku, version="catalogue-v1"):
                        add(cx, s.aliases, workspace=ws, label=label, sku=sku, version="catalogue-v1")
        for code, refs in [
            ("W1", REFERENCES), ("W2", [dict(REFERENCES[0], ref="C-PRIVATE", net_vnd=1000000)]),
        ]:
            for payload in refs:
                ws = workspaces[code]
                if not row(cx, s.references, workspace=ws, ref=payload["ref"]):
                    add(cx, s.references, workspace=ws, ref=payload["ref"], payload=payload)
        for order in PEER_ORDERS:
            ws = workspaces["W1" if order["buyer_bu"] == "BU-A" else "W2"]
            oid = order["order"]
            if not row(cx, s.group_orders, id=oid, workspace=ws):
                add(cx, s.group_orders, id=oid, workspace=ws, payload=order)
        for request in REQUESTS:
            ws = workspaces["W1"]
            if not row(cx, s.requests, id=request["request_id"], workspace=ws):
                add(cx, s.requests, id=request["request_id"], workspace=ws, payload=request)
        seed_learning(cx, workspaces["W1"])
        seed_fpt(cx, workspaces)


if __name__ == "__main__":
    seed(Store(Settings().data))
    print("Synthetic workspaces and role accounts are ready.")
