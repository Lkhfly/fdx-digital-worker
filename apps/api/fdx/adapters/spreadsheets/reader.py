import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
from pathlib import PurePosixPath
import re
from zipfile import BadZipFile, ZipFile

from defusedxml import ElementTree as SafeXML
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string, get_column_letter

from fdx.domain.models import DomainError, clean

MAX_BYTES = 5 * 1024 * 1024
MAX_DECODED_BYTES = 24 * 1024 * 1024
MAX_ROWS = 2000
MAX_COLUMNS = 32
MAX_CELLS = 64_032
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
POS = re.compile(r"^([A-Z]{1,3})([1-9][0-9]{0,6})$")


@dataclass(frozen=True)
class CellRow:
    row: int
    values: list[tuple[str, bool]]


@dataclass(frozen=True)
class WorkbookRows:
    sheet: str
    rows: list[CellRow]

    def columns(self, index, csv_file=False):
        return str(index + 1) if csv_file else get_column_letter(index + 1)


def _fail(message):
    return DomainError(message, code="invalid_file")


def _check_xml(path, source, count):
    if not (path.endswith(".rels") or path in ("[Content_Types].xml", "xl/workbook.xml")
            or re.fullmatch(r"xl/worksheets/[^/]+\.xml", path)):
        return count
    root = SafeXML.parse(source).getroot()
    for node in root.iter():
        if node.get("TargetMode", "").casefold() == "external" or "macroenabled" in node.get("ContentType", "").casefold():
            raise _fail("Tệp có macro hoặc liên kết ngoài. Hãy tải lại bảng giá trị.")
        if node.tag == MAIN + "f":
            raise _fail("Tệp có công thức. Hãy dán dưới dạng giá trị rồi tải lại.")
        if node.tag == MAIN + "row":
            number = node.get("r", "")
            if number and (not number.isascii() or not number.isdigit() or len(number) > 5 or int(number) > MAX_ROWS + 1):
                raise _fail("Tệp vượt giới hạn 2.000 dòng dữ liệu.")
        if node.tag == MAIN + "c":
            count += 1
            match = POS.fullmatch(node.get("r", ""))
            if (count > MAX_CELLS or not match or column_index_from_string(match[1]) > MAX_COLUMNS
                    or int(match[2]) > MAX_ROWS + 1):
                raise _fail("Vượt giới hạn dòng, cột hoặc ô của bảng tính.")
    return count


def _xlsx(data: bytes) -> WorkbookRows:
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            count = 0
            if len(entries) > 80 or sum(part.file_size for part in entries) > MAX_DECODED_BYTES:
                raise _fail("Tệp Excel vượt giới hạn giải nén 24 MB.")
            names = {entry.filename for entry in entries}
            if ("xl/workbook.xml" not in names or len(names) != len(entries)
                    or any(".." in PurePosixPath(p).parts or p.startswith("/") or "\\" in p for p in names)):
                raise _fail("Cấu trúc tệp Excel không hợp lệ.")
            sheets = sum(bool(re.fullmatch(r"xl/worksheets/[^/]+\.xml", name)) for name in names)
            if sheets != 1:
                raise _fail("Mỗi tệp chỉ được có một trang dữ liệu.")
            for entry in entries:
                key = entry.filename.casefold()
                if ("vbaproject" in key or "externallinks" in key or "xl/embeddings" in key
                        or "calcchain" in key or entry.flag_bits & 1):
                    raise _fail("Tệp chứa macro, liên kết, đối tượng nhúng hoặc mã hóa.")
                with archive.open(entry) as source:
                    count = _check_xml(entry.filename, source, count)
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            data_rows = []
            for n, cells in enumerate(sheet.iter_rows(), 1):
                if n > MAX_ROWS + 1 or len(cells) > MAX_COLUMNS or any(cell.data_type == "f" for cell in cells):
                    raise _fail("Giới hạn bảng tính hoặc công thức không hợp lệ.")
                values = [(clean(cell.value, 401), cell.data_type == "n" and cell.value is not None) for cell in cells]
                if any(len(value) > 400 for value, _ in values):
                    raise _fail(f"Ô ở dòng {n} vượt 400 ký tự.")
                if any(value for value, _ in values):
                    data_rows.append(CellRow(n, values))
            return WorkbookRows(clean(sheet.title, 31), data_rows)
        finally:
            book.close()
    except (BadZipFile, DefusedXmlException, ValueError, KeyError, SyntaxError, OSError) as exc:
        raise _fail("Không đọc được tệp Excel. Hãy dùng mẫu .xlsx của FDX.") from exc


def _csv(data: bytes) -> WorkbookRows:
    try:
        handle = StringIO(data.decode("utf-8-sig"), newline="")
        reader = csv.reader(handle, strict=True)
        result = []
        end = 0
        for values in reader:
            start = end + 1
            end = reader.line_num
            if len(result) >= MAX_ROWS + 1 or len(values) > MAX_COLUMNS:
                raise _fail("Vượt giới hạn 2.000 dòng dữ liệu hoặc 32 cột.")
            if any(len(v) > 400 for v in values):
                raise _fail(f"Ô ở dòng {start} vượt 400 ký tự.")
            if any(v.lstrip().startswith(("=", "@", "+")) for v in values):
                raise _fail(f"Dòng {start} có nội dung dạng công thức.")
            if any(v.strip() for v in values):
                result.append(CellRow(start, [(clean(v), False) for v in values]))
        return WorkbookRows("CSV", result)
    except (UnicodeError, csv.Error) as exc:
        raise _fail("Không đọc được CSV. Lưu tệp dưới dạng CSV UTF-8, phân tách bằng dấu phẩy.") from exc


def read_rows(filename: str, contents: bytes) -> WorkbookRows:
    if not contents or len(contents) > MAX_BYTES:
        raise _fail("Chọn tệp có dữ liệu và dung lượng tối đa 5 MB.")
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix == ".xlsx":
        return _xlsx(contents)
    if suffix == ".csv":
        return _csv(contents)
    raise _fail("Chỉ hỗ trợ một tệp .xlsx hoặc .csv.")
