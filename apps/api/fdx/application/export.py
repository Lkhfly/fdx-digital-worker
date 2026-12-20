from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import rows, row
from fdx.application.audit import findings_view
from fdx.domain.models import clean


def _sheet(book, title, columns, items):
    sheet = book.create_sheet(title)
    sheet.append(columns)
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="163342")
    for record in items:
        for i, value in enumerate(record, 1):
            cell = sheet.cell(sheet.max_row + 1 if i == 1 else sheet.max_row, i)
            if isinstance(value, str):
                cell.value = clean(value, 2000)
                cell.data_type = "s"
            else:
                cell.value = value
        if not columns:
            break
    sheet.freeze_panes = "B2"
    for i, name in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(i)].width = max(16, min(44, len(name) + 10))
    sheet.auto_filter.ref = sheet.dimensions


def export_xlsx(cx, revision):
    view = findings_view(cx, revision)
    summary = view["summary"]
    book = Workbook()
    book.remove(book.active)
    _sheet(book, "Tổng hợp", ["Chỉ tiêu", "Giá trị"], [
        ("Kịch bản", "Dữ liệu mô phỏng"), ("Ngày đối chiếu", revision["as_of"]),
        ("Chính sách", revision["policy"]["version"]), ("Vượt giá trần (VND)", summary["ceiling_vnd"]),
        ("Cơ hội lịch sử (VND)", summary["history_vnd"]), ("Số dòng chưa rõ", summary["unresolved"]),
        ("Giá trị đã ghi nhận (VND)", view["realized_vnd"]),
    ])
    _sheet(book, "Chi tiết", ["Dòng", "Sản phẩm", "SL", "Giá thuần", "Tham chiếu", "Chênh lệch", "Trạng thái", "Căn cứ"], [
        (r["line_id"], r["name"], r["quantity"], r["net_vnd"], r["ref"], r["gap_vnd"], r["status"], ", ".join(r["evidence_ids"]))
        for r in view["items"]
    ])
    ids = {i for r in view["items"] for i in r["evidence_ids"]}
    sources = [
        r for i in sorted(ids)
        if (r := row(cx, s.evidence, id=i, workspace=revision["workspace"],
                     case_id=revision["case_id"], revision_id=revision["id"]))
    ]
    _sheet(book, "Bằng chứng", ["Mã", "Tệp", "Trang", "Dòng", "Trường", "Nội dung gốc", "Ô", "SHA-256"], [
        (r["id"], r["source"], r["sheet"], r["row_number"], field, str(value),
         r["columns"].get(field, {}).get("column"), r["hash"])
        for r in sources for field, value in r["excerpt"].items()
    ])
    _sheet(book, "Loại trừ", ["Dòng", "Tham chiếu", "Lý do", "Bằng chứng"], [
        (r["line_id"], e["ref"], e["reason"], e["evidence_id"])
        for r in view["items"] for e in r["exclusions"]
    ])
    _sheet(book, "Quyết định", ["Dòng", "Phiên bản", "Hành động", "Lý do", "Kết quả", "Người mua", "Thời điểm"], [
        (r["line_id"], d["version"], d["action"], d["reason"], d["outcome"], d["actor_id"], d["created_at"])
        for r in view["items"] for d in rows(cx, s.decisions, workspace=revision["workspace"],
                                              revision_id=revision["id"], finding_id=r["id"])
    ])
    output = BytesIO()
    book.save(output)
    return output.getvalue()
