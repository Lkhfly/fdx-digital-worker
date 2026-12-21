import type { Metadata } from 'next'
import { ArrowLeft, CircleHelp, ExternalLink } from 'lucide-react'
import Link from 'next/link'
import { WORKER_NAME } from '../../components/product-brand'

export const metadata: Metadata = { title: 'Trợ giúp | ' + WORKER_NAME }

const sections = [
  ['du-lieu', 'Dữ liệu và cách đọc đơn mua'],
  ['dinh-danh', 'Định danh sản phẩm'],
  ['gia-noi-bo', 'Giá nội bộ theo quy mô đơn'],
  ['thi-truong', 'Giá thị trường và thương lượng'],
  ['nhap-tep', 'Nhập tệp và chuyển vai trò'],
  ['deepseek', 'Chạy AI với DeepSeek Harness'],
  ['ho-so-mua-sam', 'Hồ sơ mua sắm bổ trợ'],
] as const

export default function HelpPage() {
  return <div className="guide-shell">
    <a className="skip-link" href="#huong-dan">Đến hướng dẫn</a>
    <header className="guide-top"><Link className="button secondary" href="/"><ArrowLeft size={17} />Về bản demo FPT</Link></header>
    <main id="huong-dan" className="guide-main">
      <div className="guide-hero"><span className="guide-mark"><CircleHelp size={25} /></span>
        <h1>Hướng dẫn trình diễn</h1>
        <p>Bắt đầu với Quang Minh, vai trò <strong>Chuyên viên phân tích</strong>. Đi từ một chứng từ mua đến câu hỏi thương lượng mà bạn có thể giải thích bằng số liệu.</p>
      </div>
      <div className="guide-layout">
        <nav className="panel guide-nav" aria-label="Mục lục hướng dẫn">{sections.map(([id, label]) => <a href={'#' + id} key={id}>{label}</a>)}</nav>
        <div className="guide-content">
          <section id="du-lieu" className="panel guide-section">
            <h2>Dữ liệu và cách đọc đơn mua</h2>
            <p>Bộ mẫu có <strong>116 dòng đơn mua nội bộ mô phỏng</strong>, thuộc ba đơn vị giả lập ở Hà Nội, TP. Hồ Chí Minh và Đà Nẵng, trong Quý III và Quý IV/2026. Ba quan sát giá thị trường là các mức giá chuột M185 được ghi nhận từ trang công khai.</p>
            <div className="scroll-table"><table className="data-table guide-table"><thead><tr><th>Nhóm hàng</th><th>Mẫu</th><th>Quy mô có dữ liệu</th></tr></thead><tbody>
              <tr><td>Chuột</td><td>Logitech M185 xám, xanh, đỏ</td><td>Mẫu xám có nhóm 1 và 25–99 chiếc. Màu xanh có một đơn ví dụ. Màu đỏ có trong danh mục.</td></tr>
              <tr><td>Bàn phím</td><td>Logitech K120</td><td>2–24 và 25–99 chiếc/đơn</td></tr>
              <tr><td>Tai nghe</td><td>Logitech H390</td><td>25–99 chiếc/đơn</td></tr>
              <tr><td>Màn hình</td><td>Dell P2422H</td><td>100+ chiếc/đơn, tối đa 245 chiếc trong mẫu</td></tr>
            </tbody></table></div>
            <p>Mỗi dòng trong <strong>fpt_internal.xlsx</strong> là một chứng từ mẫu cho một mặt hàng. Dòng ghi tên trên sổ mua, mã hãng nếu có, cấu hình, ngày, đơn vị, số chiếc, đơn giá, thuế, giao hàng, bảo hành và trạng thái. Các mã bắt đầu bằng <code>DEMO-</code> là mã danh mục mô phỏng.</p>
            <p className="guide-example"><strong>Đọc một dòng đơn mua.</strong> Hà Nội mua 56 bàn phím K120 với giá 188.000 ₫/chiếc trong Quý IV. Dòng đó đóng góp <strong>một</strong> đơn giá vào trung vị, và giá trị hàng là <strong>10.528.000 ₫</strong> đã gồm VAT. Mở chứng từ để thấy cả phép nhân và cột gốc trong Excel.</p>
          </section>

          <section id="dinh-danh" className="panel guide-section">
            <h2>Định danh sản phẩm</h2>
            <p>Trong <strong>Danh mục sản phẩm chuẩn</strong>, chọn một mã để xem tên trên các đơn mua và mã hàng nội bộ đã duyệt. Với vai trò Quang Minh, chọn <strong>Dùng mẫu danh mục</strong>, rà soát mã Hub USB-C rồi duyệt thêm. Nhập <strong>Mẫu đơn mua liên kết</strong> ở màn hình Quan sát đơn mua. Mở <code>PO-MASTER-01</code> để lưu mã <code>USB-HUB-07</code>, sau đó xem <code>PO-MASTER-02</code> dùng lại liên kết của cùng đơn vị.</p>
            <ol>
              <li>Chọn <strong>Định danh sản phẩm</strong>. Tìm <code>I-ALIAS</code> theo mã dòng, hoặc tìm tên <code>M185</code>. Dùng bộ lọc nguồn và trạng thái để thu hẹp danh sách.</li>
              <li>Mở dòng và chọn <strong>Chứng từ gốc</strong>. So sánh tên ghi nhận với các ứng viên. Dòng có mã hãng hoặc cấu hình đầy đủ có thể được xác minh theo quy tắc. Tên tương tự sẽ xuất hiện để chuyên viên rà soát.</li>
              <li>Tìm <code>I-CONFLICT</code> để thấy mã của chuột xám đi cùng thuộc tính màu đỏ. Tìm <code>I-KIT</code> để thấy khác biệt giữa gói hai chiếc và hàng từng chiếc. Hai dòng này được giữ lại để kiểm tra và bị loại khỏi giá so sánh.</li>
              <li>Sau khi đã đối chiếu chứng từ mô phỏng, mở lại <code>I-ALIAS</code>, chọn <strong>M185 xám</strong>, nhập mã <code>910-002255</code> và nơi tìm thấy mã. Đánh dấu đã đối chiếu, rồi chọn <strong>Xác nhận định danh</strong>. Quyết định được lưu trong dữ liệu dùng chung của bản demo.</li>
            </ol>
            <p className="guide-example">Nếu muốn trình bày mức giá gốc 290.000 ₫, hãy xem hai màn hình giá trước. Xác nhận dòng I-ALIAS sẽ thêm một đơn vào nhóm và đổi trung vị Quý IV của dải 1 chiếc thành 287.000 ₫.</p>
          </section>

          <section id="gia-noi-bo" className="panel guide-section">
            <h2>Giá nội bộ theo quy mô đơn</h2>
            <ol>
              <li>Chọn <strong>Giá mua nội bộ → Logitech M185 xám → 1 chiếc/đơn</strong>. Đổi kỳ từ Quý III sang Quý IV để thấy trung vị trước xác nhận là 278.000 ₫ rồi 290.000 ₫/chiếc. Trong Quý IV, Hà Nội là 274.000 ₫ và TP. Hồ Chí Minh là 315.000 ₫, chênh 41.000 ₫/chiếc.</li>
              <li>Chọn <strong>Bàn phím Logitech K120 → Quý IV/2026</strong>. Dải <strong>25–99 chiếc/đơn</strong> có 9 đơn, tổng 537 chiếc, trung vị 198.000 ₫/chiếc. Đổi sang <strong>2–24 chiếc/đơn</strong> để thấy trung vị 233.000 ₫/chiếc. Hỏi xem chiết khấu số lượng, thời điểm và điều kiện giao có giải thích được khác biệt hay không.</li>
              <li>Chọn <strong>Màn hình Dell P2422H → 100+ chiếc/đơn</strong> để thấy 9 đơn đủ căn cứ với tổng 1.647 chiếc trong Quý IV. Mở các nút <strong>Đơn 1</strong>, <strong>Đơn 2</strong> trong bảng để xem dòng và giá trị hàng.</li>
            </ol>
            <p>Giá được quy về VND/chiếc đã gồm VAT. Bộ lọc giữ cùng mã, dải số lượng, tình trạng hàng mới, thời hạn bảo hành và giao tiêu chuẩn. Mỗi nhóm theo đơn vị, vùng và quý cần ít nhất 3 đơn hoàn tất. Trung vị toàn nhóm là số nằm giữa các đơn giá đủ điều kiện sau khi sắp xếp. Nhìn mục <strong>Loại khỏi so sánh</strong> để thấy đơn hủy, khác bảo hành, sai quy cách, khác dải số lượng hoặc thiếu căn cứ VAT.</p>
          </section>

          <section id="thi-truong" className="panel guide-section">
            <h2>Giá thị trường và thương lượng</h2>
            <ol>
              <li>Chọn <strong>Giá thị trường → M185 xám → Quý IV/2026 → 1 chiếc/đơn</strong>. Mức BCA ghi nhận là 255.000 ₫/chiếc. Bấm <strong>Trích dẫn nguồn</strong> để xem ngày, mã và điều kiện. Bấm <strong>Trang công khai</strong> để xem thông tin hiện hành của nhà bán.</li>
              <li>Đọc <strong>Nguồn cần rà soát</strong>. Chính Nhân có giá khuyến mại. Dữ liệu HACOM cần xác minh biến thể. Đổi sang <strong>25–99 chiếc/đơn</strong> để thấy mức niêm yết một chiếc nằm ngoài dải đã chọn.</li>
              <li>Quay lại <strong>1 chiếc/đơn</strong>. Trước khi xác nhận thêm dòng I-ALIAS, chênh lệch là <strong>35.000 ₫/chiếc</strong>, tương đương khoảng <strong>13,73%</strong> so với BCA. Dùng mục <strong>Cơ hội thương lượng cho cùng mã hàng</strong> để đặt câu hỏi về mã, số lượng, VAT, giao nhận, thanh toán và bảo hành trước khi yêu cầu báo giá.</li>
            </ol>
            <p>Ba giá công khai là ảnh chụp dữ liệu theo kỳ của bản demo. Giá và phí giao có thể thay đổi. Dữ liệu cho bàn phím, tai nghe và màn hình hiện chỉ có lịch sử nội bộ mô phỏng. Để đối chiếu các nhóm đó, cần thêm nguồn công khai có giá và điều kiện phù hợp.</p>
          </section>

          <section id="nhap-tep" className="panel guide-section">
            <h2>Nhập tệp và chuyển vai trò</h2>
            <p>Trên <strong>Định danh sản phẩm</strong>, dùng <strong>Mẫu XLSX</strong> hoặc <strong>CSV</strong> để xem cấu trúc đơn mua. Trên <strong>Giá thị trường</strong>, tải mẫu riêng có đường dẫn HTTPS, ngày xem nguồn và loại giá. Quang Minh có quyền nhập mẫu ở cả hai màn hình.</p>
            <ol>
              <li>Tải mẫu, rồi nhập lại nguyên tệp để minh họa kiểm tra trùng. FDX giữ nguyên bản ghi và dẫn chứng hiện có. Chứng từ trùng mã có nội dung đã sửa sẽ báo lỗi.</li>
              <li>Để thêm ví dụ mới, tạo một dòng mô phỏng với mã dòng và số chứng từ mới, cùng mã sản phẩm hoặc cấu hình có thể xác minh. Nhập tệp rồi tìm mã dòng để mở chứng từ. Bảng giá chỉ thay đổi khi dòng đủ điều kiện của nhóm.</li>
              <li>Dùng menu tên ở góc trên để chuyển giữa <strong>Quang Minh</strong> (phân tích nhóm), <strong>Minh Anh</strong> (người mua) và <strong>Lan Phương</strong> (người duyệt). Vai trò quyết định phạm vi chứng từ và thao tác cho phép.</li>
            </ol>
          </section>

          <section id="deepseek" className="panel guide-section">
            <h2>Chạy AI với DeepSeek Harness</h2>
            <p>Các bước xem chứng từ, tìm ứng viên theo quy tắc, xác nhận và so sánh giá dùng dữ liệu cục bộ. Muốn trình diễn một lượt suy luận DeepSeek thật, người tổ chức cần cấu hình nhà cung cấp, khóa truy cập và ngân sách trên máy chạy FDX.</p>
            <ol>
              <li>Mở <strong>Trạng thái hệ thống</strong> để xem kho dữ liệu và trạng thái DeepSeek Harness. Mở <strong>Điều kiện kết nối chưa có</strong> nếu mục này xuất hiện.</li>
              <li>Với vai trò Quang Minh, mở dòng mẫu <code>I-ALIAS</code>. Trong <strong>Mô hình AI</strong>, chọn DeepSeek hoặc Qwen nếu đã cấu hình, rồi chọn <strong>Đề xuất bằng AI</strong>. Mở các sự kiện để xem hai lần đọc bằng chứng từ quan sát và danh mục. Có thể hủy khi lượt vẫn chạy.</li>
              <li>Đọc đề xuất cùng với căn cứ. Chuyên viên đối chiếu chứng từ và xác nhận ở biểu mẫu riêng. Nếu lượt gọi lỗi, tiếp tục với ứng viên theo quy tắc và chứng từ đã có.</li>
            </ol>
          </section>

          <section id="ho-so-mua-sam" className="panel guide-section">
            <h2>Hồ sơ mua sắm bổ trợ</h2>
            <p>Hai trang có thanh điều hướng chung. Chọn <strong>Kiểm tra báo giá</strong> để mở bộ báo giá và hợp đồng mẫu. Chọn <strong>Phân tích mua sắm</strong> để trở về trang FPT. Vai trò mô phỏng được giữ khi chuyển trang. <Link className="guide-inline-link" href="/procurement">Mở hồ sơ mua sắm <ExternalLink size={13} /></Link></p>
            <details className="guide-details"><summary>Nhập và đối chiếu báo giá</summary>
              <p>Đổi sang Minh Anh. Chọn <strong>Công việc → Dùng tệp mẫu</strong>. Xem bản xem trước, số dòng và ánh xạ cột. Chọn <strong>Chạy đối chiếu</strong> và mở kết quả sau khi lượt hoàn tất. Bảng chia dòng theo vượt giá trần, cao hơn lịch sử, cần xác minh hoặc trong tham chiếu. Dùng bộ lọc và tiêu đề cột để sắp xếp.</p>
              <p>Mở một dòng để đọc giá, phép tính, nguồn hợp đồng hoặc lịch sử, và các tham chiếu bị loại. Bấm mã dẫn chứng để xem ô gốc. Dùng <strong>In</strong> hoặc tải Excel trên trang kết quả để chia sẻ báo cáo.</p>
            </details>
            <details className="guide-details"><summary>Mô phỏng số lượng, làm rõ và sửa đổi</summary>
              <p>Mở L1 trong kết quả v1. Tại phần mô phỏng, thử 49 rồi 50 chiếc để thấy điều kiện số lượng ảnh hưởng đến tham chiếu. Chọn <strong>Khôi phục</strong> để trở lại số lượng gốc.</p>
              <p>Mở L4 để xem yêu cầu xác nhận bảo hành. Chỉnh nội dung, đánh dấu đã xem và sao chép câu hỏi. Trong phần sửa đổi, chọn cùng bản gốc và thử mẫu 12 tháng hoặc 36 tháng. So sánh trước/sau rồi chạy đối chiếu bản mới. Dùng <strong>Ghi nhận quyết định</strong> để lưu xử lý có căn cứ. Giải thích và điều tra DSH khả dụng khi dịch vụ trực tiếp đã cấu hình.</p>
            </details>
            <details className="guide-details"><summary>So sánh nhà cung cấp và phân tích tập đoàn</summary>
              <p>Trong hồ sơ mẫu, mở <strong>So sánh nhà cung cấp → Dùng mẫu A, B, C</strong>. Xem thứ hạng, báo giá bị loại và lý do. B dẫn đầu ở ví dụ gốc. Thử <strong>Mẫu B đồng hạng</strong> để xem cách bảng xử lý khi có hai mức tổng bằng nhau và cách xem bản đã thay thế.</p>
              <p>Đổi sang Quang Minh rồi mở <strong>Phân tích tập đoàn → Giá theo vùng</strong>. Chọn Laptop A để xem mẫu 50 chiếc/đơn của hồ sơ mua sắm. Chọn một sản phẩm trong danh mục FPT, như bàn phím K120, để đổi kỳ mua, dải số lượng và mở chứng từ của từng đơn vị. Tab <strong>Đề nghị liên quan</strong> chỉ ra yêu cầu có thể gộp để chuyên viên xem lại thời điểm, nhà cung cấp và địa điểm giao.</p>
            </details>
            <details className="guide-details"><summary>Cải tiến · Rà lại kết quả FDX</summary>
              <p>Chọn <strong>Công việc → Dùng mẫu tìm bằng chứng → Chạy đối chiếu</strong>, rồi mở <strong>Cải tiến → Báo giá → L4</strong>. So sánh dữ liệu đầu vào, kết quả FDX và phụ lục. Đánh giá theo quy tắc đề xuất hiển thị bảo hành 12 tháng đã có trong phụ lục. L5 cần hỏi vì chưa có nguồn, L6 loại đơn trước khác bảo hành, và L1 cho thấy cảnh báo giá trần có căn cứ.</p>
              <p>Dùng <strong>Mở dòng báo giá</strong> để ghi nhận quyết định. Phản hồi đó xuất hiện cùng dòng được đánh giá. Quang Minh có thể mở tab <strong>Định danh sản phẩm</strong> để xem cả trường hợp ghép tên quá rộng hoặc còn thiếu mã hãng.</p>
              <p><strong>Đánh giá bằng AI</strong> gửi dữ kiện được phép, kết quả đã có, nguồn và mã phản hồi cho DeepSeek. Mở <strong>Xem dữ liệu gửi cho AI</strong> để xem đầu vào. AI trả nhận xét, đề xuất và mã dẫn chứng để người dùng đối chiếu.</p>
            </details>
          </section>
        </div>
      </div>
    </main>
  </div>
}
