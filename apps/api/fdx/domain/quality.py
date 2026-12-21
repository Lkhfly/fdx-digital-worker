from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Literal

from fdx.domain.identity import TOKEN, folded, identity_code
from fdx.domain.models import vnd
from fdx.domain.pricing import net_price

Verdict = Literal["improve", "more_evidence", "consistent"]


@dataclass(frozen=True)
class Assessment:
    verdict: Verdict
    title: str
    reason: str
    next_step: str


def review_quote(quote, finding, references, suggestion):
    selected = next((r for r in references if r["evidence_id"] == finding["selected_evidence_id"]), None)
    with localcontext() as calculation:
        calculation.prec = 60
        price = net_price(quote)
        normalized = vnd(price) if price is not None else None
        if normalized != finding["net_vnd"] or (
            finding["ref"] and (selected is None or price is None
                                or vnd((price - Decimal(selected["net_vnd"])) * Decimal(quote["qty"]))
                                != finding["gap_vnd"])
        ):
            return Assessment("improve", "Phép tính cần kiểm tra lại",
                              "Kết quả lưu khác phép tính từ đơn giá, số lượng hoặc tham chiếu nguồn.",
                              "Đối chiếu ô giá và công thức trước khi dựa vào chênh lệch để thương lượng.")
    if "missing_warranty" in finding["reasons"]:
        if finding.get("approved_warranty") and finding.get("supporting_evidence_ids"):
            asked = suggestion and suggestion.get("action") == "ask_buyer"
            return Assessment("improve", "Đưa phụ lục bảo hành lên trước",
                              ("Trợ lý hỏi lại dù có phụ lục đã duyệt." if asked else
                               "Kết quả báo thiếu bảo hành trên báo giá. Hồ sơ đã có phụ lục được duyệt."),
                              "Hiện thời hạn và dẫn nguồn ngay trong đề xuất; người mua xác nhận áp dụng cho báo giá.")
        return Assessment("more_evidence", "Cần xác nhận bảo hành",
                          "Báo giá thiếu thời hạn và chưa có phụ lục được duyệt cho dòng này.",
                          "Hỏi nhà cung cấp và lưu chứng từ xác nhận trước khi so giá.")
    if finding["status"] == "needs_review":
        if any(ref["reason"] == "different_warranty" for ref in finding["exclusions"]):
            return Assessment("consistent", "Đã loại tham chiếu khác bảo hành",
                              "Giá lịch sử có điều kiện bảo hành khác, nên hệ thống chưa ghi nhận chênh lệch.",
                              "Tìm đơn trước có cùng bảo hành hoặc yêu cầu báo giá với điều kiện tương đương.")
        return Assessment("more_evidence", "Chưa đủ điều kiện đối chiếu",
                          "Hệ thống giữ dòng để rà soát vì chưa có tham chiếu đáp ứng điều kiện.",
                          "Bổ sung điều khoản còn thiếu hoặc kiểm tra các tham chiếu bị loại.")
    if finding["status"] == "above_ceiling":
        return Assessment("consistent", "Cảnh báo dựa trên giá trần",
                          "Phép tính khớp giá trần áp dụng. Giá đơn mua trước trả lời một câu hỏi khác.",
                          "Trích điều khoản và số lượng áp dụng khi yêu cầu báo giá lại.")
    return Assessment("consistent", "Chênh lệch khớp chứng từ",
                      "Đơn giá thuần và chênh lệch tính lại khớp kết quả được lưu.",
                      "Dùng giá và điều kiện gốc khi trao đổi với nhà cung cấp.")


def review_identity(rules, record, product_models, suggestion):
    identity, raw = record["identity"], record["payload"]
    candidates = identity["candidates"]
    mapped = identity["product_id"]
    accepted = next((c for c in candidates if c["product_id"] == mapped), None)
    if suggestion and suggestion.get("action") == "propose":
        proposed = next((c for c in candidates if c["product_id"] == suggestion.get("candidate_id")), None)
        if (mapped and suggestion.get("candidate_id") != mapped) or (proposed and proposed["conflicts"]):
            return Assessment("improve", "Đề xuất AI khác căn cứ hiện có",
                              "Mã AI đề xuất khác định danh đã xác nhận hoặc có thông số mâu thuẫn.",
                              "Chuyển sang chuyên viên kiểm tra thông số và hiển thị xung đột ngay cạnh đề xuất.")
    if identity["status"] == "conflict":
        if any("mpn" in c["matching"] and c["conflicts"] for c in candidates):
            return Assessment("consistent", "Đã chặn ghép nhầm biến thể",
                              "Có mã hãng trùng nhưng một thông số trên chứng từ khác với danh mục.",
                              "Mở tem hoặc chứng từ gốc để xác nhận mã và biến thể trước khi dùng giá.")
        return Assessment("more_evidence", "Cần xác minh mã trong danh mục",
                          "Mã ghi trên nguồn chưa đối chiếu được với mã hãng được cấp quyền.",
                          "Kiểm tra mã trên chứng từ hãng và bổ sung mã hoặc ánh xạ đã duyệt.")
    explicit = identity_code(rules, raw.get("model") or "")
    models = {explicit} if explicit else set(TOKEN.findall(folded(rules, raw.get("name", ""))))
    matched = [product_models.get(c["product_id"]) in models for c in candidates]
    if any(matched) and not all(matched):
        return Assessment("improve", "Danh sách ứng viên lẫn mẫu khác",
                          ("Mã đã được xác nhận, nhưng danh sách vẫn gợi ý mẫu khác do trùng từ trong tên." if mapped
                           else "Nguồn có dấu hiệu về mã mẫu nhưng danh sách cũng gợi ý mẫu khác do trùng từ trong tên."),
                          "Ưu tiên mã mẫu khi có căn cứ; giữ các biến thể cùng mẫu để chuyên viên xác minh.")
    if mapped and (accepted is None or not accepted["conflicts"]):
        return Assessment("consistent", "Có căn cứ cho định danh",
                          "Mã được xác minh theo thông số hoặc theo xác nhận của chuyên viên.",
                          "Giữ liên kết nguồn để kiểm tra lại khi thay đổi quy cách hoặc biến thể.")
    return Assessment("more_evidence", "Cần thêm mã hoặc thông số",
                      "Chưa có đủ căn cứ để ghép quan sát này với một mã hàng.",
                      "Tìm mã hãng trên hóa đơn, tem hoặc trang nhà sản xuất rồi xác nhận trước khi so giá.")
