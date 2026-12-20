from hashlib import sha256

from openpyxl import load_workbook

from fdx.adapters.sqlite import schema
from fdx.adapters.sqlite.store import Store, rows
from fdx.application.seed import seed
from fixtures import generate


def test_reproducible_workbooks(tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "OUTPUT", tmp_path)
    generate.main()
    path = tmp_path / "01_quote_v1.xlsx"
    first = sha256(path.read_bytes()).hexdigest()
    generate.main()
    assert sha256(path.read_bytes()).hexdigest() == first
    with path.open("rb") as stream:
        book = load_workbook(stream, read_only=True)
        assert book["Quote"].max_row == 5
        assert book["Quote"]["F3"].value == 3300000
        assert book["Quote"]["I5"].value is None
        book.close()


def test_seed_is_idempotent_and_scoped(tmp_path):
    store = Store(tmp_path)
    seed(store)
    seed(store)
    with store.read() as cx:
        assert cx.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert cx.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert cx.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() == "0002"
        w1, w2 = sorted(rows(cx, schema.workspaces), key=lambda r: r["code"])
        assert len(rows(cx, schema.references, workspace=w1["id"])) == 5
        assert [r["ref"] for r in rows(cx, schema.references, workspace=w2["id"])] == ["C-PRIVATE"]
        assert len(rows(cx, schema.group_orders)) == 6
