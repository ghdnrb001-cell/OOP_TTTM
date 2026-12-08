# Bước I — Khảo sát Hệ thống Thông tin Quản lý BaDu Mall

*(Theo tài liệu Hướng dẫn Xây dựng HTTTQL — GV. Trần Ngọc Thăng, ĐHBK Hà Nội & Phiếu đánh giá MI4090 Mục 3.1)*

---

## 1. Đặt vấn đề & Ý nghĩa hệ thống
Trung tâm thương mại (TTTM) **BaDu Mall** quy mô **5 tầng × 3 phân khu (A, B, C)** với hơn 160 vị trí gian hàng thương mại, kiosk, gian chủ lực và tiện ích công cộng cần quản lý đồng bộ 3 nhóm đối tượng: **Khách tham quan**, **Đối tác thuê gian hàng**, và **Ban quản lý nội bộ (9 vai trò)**.

### Hiện trạng giả định & Nhược điểm quy trình thủ công
- **Hồ sơ rời rạc (Excel / giấy):** Thông tin gian hàng, hợp đồng, biên bản bàn giao và chỉ số điện nước lưu tách rời, khó tra cứu nhanh gian nào còn trống hoặc sắp hết hạn.
- **Sai sót tính phí & công nợ:** Tính tiền thuê theo ngày giao kỳ, tiền điện bậc thang, nước, phí chung và đối chiếu chuyển khoản thủ công dễ lệch số liệu; dễ xảy ra xóa nhầm hóa đơn hoặc thu trùng.
- **Thiếu minh bạch xử lý sự cố & duyệt hồ sơ:** Không rõ phiếu bảo trì đang ở bước nào (CSKH / Điều phối / Kỹ thuật viên / Giám sát), không lưu lịch sử từ chối/làm lại.
- **Thiếu cổng tương tác cho khách & đối tác:** Khách tham quan không tra cứu được vị trí cửa hàng theo tầng/ưu đãi; người thuê không tự xem công nợ hay gửi yêu cầu bảo trì trực tuyến.

### Đề xuất hệ thống mới & Phạm vi (BTL Nhóm 2 người)
Xây dựng hệ thống **BaDu Mall Management System** gồm 3 cổng liên thông trên một CSDL quan hệ 3NF dùng chung, áp dụng kiến trúc OOP 3 tầng và RBAC tại Service Layer.
- **Trong phạm vi:** Khai thác mặt bằng & sơ đồ 5 tầng (`TV1`), Dịch vụ – chỉ số – hóa đơn – công nợ – báo cáo (`TV2`), Bảo trì 7 bước, Marketing/Sự kiện/Phản hồi, xác thực PBKDF2-SHA256.
- **Ngoài phạm vi:** Cổng thanh toán ngân hàng thật, hóa đơn điện tử thuế, IoT công tơ thông minh, bãi xe, PCCC.

---

## 2. Ma trận Nhu cầu Doanh nghiệp → Chức năng Hệ thống → Lý do Bắt buộc (Vì sao lại cần?)

| Nhu cầu thực tế của Doanh nghiệp (BQL & Khách thuê) | Chức năng thiết kế trong BaDu Mall | Tại sao BẮT BUỘC phải có? (Giá trị / Rủi ro nếu thiếu) |
| :--- | :--- | :--- |
| Nắm trạng thái trống/đã thuê của 165 gian & chào thuê không trùng khách | Sơ đồ 5 tầng tương tác (`spaces` + `map_units`), Đăng ký thuê online, kiểm tra trùng lịch `_has_lease_overlap()` | Chấm dứt bán trùng 1 gian cho 2 khách trong cùng khoảng thời gian; giúp Sales phát hiện khu vắng khách theo tầng/khu để điều chỉnh giá hoặc tổ chức sự kiện hút khách. |
| Thuê gộp nhiều gian cho khách lớn & kiểm soát Sales tự ý giảm giá | Hợp đồng nhiều gian Master–Detail, Chiến lược giá (`EarlyBird ≤12t -10%`, `LongTerm >36t -15%`), Duyệt `>500M` | Đáp ứng chuỗi/F&B thuê nhiều ô liền kề; áp đúng điều kiện thời hạn ưu đãi và buộc Giám đốc phê duyệt hợp đồng giá trị lớn chống thất thoát doanh thu. |
| Đảm bảo "cầm đằng chuôi" trước khi giao gian & khi khách thanh lý | Bàn giao `OPEN` (kiểm cọc `≥ 3 × tiền thuê tháng`) & Quyết toán `CLOSE` (đủ hóa đơn + chỉ số cuối + nợ = 0) | Khóa cứng bằng `ILeaseState` State Guard: chưa nộp đủ cọc thì chưa mở cửa nhận gian; còn công nợ hoặc chưa chốt công tơ cuối thì chưa cho hoàn cọc rời mall. |
| Tính đúng tiền thuê lẻ ngày, điện bậc thang, không sai số liệu cũ khi đổi giá | Chốt chỉ số liên tiếp `PERIOD`, Hóa đơn M–D tính `prorated` + 2 bậc điện, Snapshot giá trên `lease_items` & `invoice_lines` | Minh bạch công thức cho khách kiểm chứng; khi BQL tăng đơn giá niêm yết cho năm sau, hợp đồng và hóa đơn cũ giữ nguyên lịch sử tuyệt đối. |
| Kiểm soát dòng tiền sạch, chống xóa lén chứng từ & giảm tải CSKH | Phiếu thu phân bổ nhiều hóa đơn, Hoàn tác `voided` (không xóa cứng), Báo CK `PaymentClaim`, 9 vai trò RBAC tại BLL | Khớp 1 lần chuyển khoản trả nhiều tháng; lưu vết kiểm toán chống thất thoát sổ quỹ; khách thuê tự xem công nợ, báo CK & theo dõi bảo trì trực tuyến. |
| Xử lý sự cố M&E kịp thời & Ban Giám đốc ra quyết định nhanh | Quy trình Bảo trì 7 bước (có nghiệm thu làm lại) & 5 Báo cáo (`BC1–BC5`) xuất Excel/PDF sạch font | Sự cố không bị trôi tin nhắn, có bước khách/giám sát nghiệm thu; Giám đốc xem tức thì tỷ lệ lấp đầy (`BC1`), HĐ sắp đáo hạn 30 ngày (`BC2`) và thực thu (`BC5`). |

---

## 3. Khảo sát 4W + 1H

| Câu hỏi | Nội dung khảo sát tại BaDu Mall | Ánh xạ trong phần mềm |
| :--- | :--- | :--- |
| **WHO** (Ai sử dụng?) | Khách tham quan; Đối tác/Người thuê (`K1..K123`); 9 vai trò BQL (`Admin`, `Giám đốc BQL`, `NV Kinh doanh`, `Kế toán`, `CSKH`, `Điều phối FM`, `Kỹ thuật viên`, `Giám sát`, `Marketing`). | Cổng `public`, `tenant`, `admin`; bảng `users` + `AuthGuard`. |
| **WHAT** (Quản lý cái gì?) | Gian hàng & bản đồ 5 tầng; Hồ sơ khách thuê; Đăng ký thuê & Hợp đồng nhiều gian; Biên bản bàn giao; Chỉ số điện nước; Hóa đơn & Phiếu thu nhiều hóa đơn; Bảo trì 7 trạng thái; Khuyến mãi, Sự kiện, Phản ánh, Thông báo; 5 Báo cáo (`BC1`–`BC5`). | 25 bảng CSDL 3NF (`database/schema.sql`) và 22 lớp Domain Entity. |
| **WHERE** (Ở đâu?) | Tại TTTM BaDu Mall gồm 5 tầng (Tầng 1 Thời trang → Tầng 5 Giải trí) × 3 phân khu (A Cánh Tây, B Trung tâm, C Cánh Đông). | `spaces`, `map_units`, sơ đồ SVG tương tác (`floorPlan`). |
| **WHEN** (Khi nào?) | Khi khách đăng ký thuê; khi lập/duyệt/ký/đóng hợp đồng; đầu/cuối kỳ bàn giao (`OPEN`/`CLOSE`); chốt chỉ số & xuất hóa đơn hàng tháng (`2026-09`..`2026-11`); khi phát sinh sự cố, chuyển khoản, sự kiện. | Bắt buộc mốc ngày hợp lệ, kiểm tra trùng lịch `overlap`, chốt kỳ liên tiếp. |
| **HOW** (Như thế nào?) | Dữ liệu tập trung 3NF; phân quyền RBAC ở cả UI & BLL; các giao dịch đa bảng bọc ACID Transaction (`SqliteUnitOfWork`); lưu lịch sử giá trên `lease_items` & `invoice_lines`; báo cáo trực quan + xuất Excel/PDF. | Kiến trúc 3 tầng + 4 mẫu GoF (`Strategy`, `State`, `Observer`, `Factory Method`). |

---

## 4. Xác định Output của Khảo sát (Input cho bước Phân tích)

### A. Danh mục Biểu mẫu (Forms)
1. **BM01 — Phiếu đăng ký thuê mặt bằng:** Thương hiệu, ngành hàng, người liên hệ, email, SĐT, gian đăng ký, ngày dự kiến (`LeaseRequest`).
2. **BM02 — Hồ sơ hợp đồng thuê nhiều gian:** Khách thuê, chính sách giá, thời hạn, danh sách gian & tiền thuê tháng snapshot, tiền cọc 3 tháng (`Lease` + `LeaseItem`).
3. **BM03 — Biên bản bàn giao nhận/trả mặt bằng (`OPEN`/`CLOSE`):** Ngày bàn giao, xác nhận hiện trạng từng gian, chỉ số điện/nước chốt mở/đóng (`MeterReading`).
4. **BM04 — Phiếu chốt chỉ số điện nước định kỳ (`PERIOD`):** Hợp đồng/gian, kỳ chốt, ngày chốt, điện cũ→mới, nước cũ→mới, lịch sử điều chỉnh.
5. **BM05 — Hóa đơn tiền thuê & dịch vụ hàng tháng:** Dòng tiền thuê theo ngày (`prorated`), điện bậc 1/2, nước, phí chung, giảm giá, VAT 10% (`Invoice` + `InvoiceLine`).
6. **BM06 — Phiếu thu tiền & phân bổ công nợ:** Khách thuê, phương thức thu, ngày thu, mã tham chiếu, phân bổ nhiều hóa đơn (`Receipt` + `ReceiptAllocation`).
7. **BM07 — Phiếu yêu cầu bảo trì 7 bước:** Gian hàng, nhóm sự cố, mức độ ưu tiên, mô tả, lịch sử tiếp nhận/phân công/xử lý/nghiệm thu/bàn giao (`MaintenanceTicket`).

### B. Danh mục Báo cáo thống kê (5 Báo cáo)
- **BC1:** Tỷ lệ lấp đầy mặt bằng theo tầng (diện tích & số gian khả dụng / đã nhận).
- **BC2:** Danh sách hợp đồng đến hạn / quá hạn trong 30 ngày & tiền cọc đang giữ.
- **BC3:** Thống kê tiêu thụ điện (kWh) và nước (m³) theo tháng ghi chỉ số.
- **BC4:** Báo cáo công nợ khách thuê theo hóa đơn (trong hạn / quá hạn / đã thu đủ).
- **BC5:** Tổng hợp phí phát hành (trước VAT, VAT, tổng cộng) và thực thu theo tháng nhận tiền.
