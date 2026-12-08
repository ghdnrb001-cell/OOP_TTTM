# Bước II — Phân tích Hệ thống (BFD, ERD, DFD, Use Case & Quy tắc nghiệp vụ)

*(Ánh xạ 2 chiều `A ↔ B` theo Hướng dẫn Thầy Trần Ngọc Thăng & Rubric MI4090 Mục 1.1, 3.1–3.3)*

---

## 1. Sơ đồ Phân cấp Chức năng (BFD — 3 cấp, 6 nhánh cấp 2: 3 chung + 3 nghiệp vụ)

> Quy chuẩn Thầy Thăng: 3 chức năng chung (`Quản trị`, `Danh mục`, `Báo cáo`) + các chức năng riêng theo nghiệp vụ; mỗi chức năng mức dưới đỉnh ánh xạ tới một Form/Module chương trình.

```mermaid
flowchart TD
    F1["F1. Hệ thống Quản lý TTTM BaDu Mall"]
    F1 --> F11["F1.1 Quản trị Hệ thống (Chung)"]
    F1 --> F12["F1.2 Quản lý Danh mục (Chung)"]
    F1 --> F13["F1.3 Khai thác Mặt bằng & Hợp đồng [TV1]"]
    F1 --> F14["F1.4 Quản lý Phí, Hóa đơn & Thu nợ [TV2]"]
    F1 --> F15["F1.5 Vận hành Bảo trì & Truyền thông"]
    F1 --> F16["F1.6 Báo cáo Thống kê (Chung)"]

    F11 --> F111["F1.1.1 Đăng nhập & Phân quyền RBAC (frm000_dang_nhap)"]
    F11 --> F112["F1.1.2 Nhật ký Kiểm toán & Khôi phục Seed"]

    F12 --> F121["F1.2.1 Gian hàng & Sơ đồ 5 tầng (frm001_dm_gian_hang)"]
    F12 --> F122["F1.2.2 Hồ sơ Khách thuê (frm001_dm_khach_thue)"]
    F12 --> F123["F1.2.3 Dịch vụ, Bảng giá & PTTT (frm001_dm_dich_vu)"]

    F13 --> F131["F1.3.1 Tiếp nhận & Duyệt Đăng ký thuê"]
    F13 --> F132["F1.3.2 Lập, Duyệt & Ký Hợp đồng nhiều gian (M-D)"]
    F13 --> F133["F1.3.3 Bàn giao Nhận/Trả & Quyết toán Thanh lý"]
    F13 --> F134["F1.3.4 Yêu cầu Gia hạn / Trả mặt bằng"]

    F14 --> F141["F1.4.1 Ghi & Hiệu chỉnh Chỉ số Điện Nước"]
    F14 --> F142["F1.4.2 Lập & Hủy Hóa đơn Tháng (M-D)"]
    F14 --> F143["F1.4.3 Thu tiền, Phân bổ Đa hóa đơn (M-D) & Hoàn tác"]
    F14 --> F144["F1.4.4 Đối chiếu Thông báo Chuyển khoản"]

    F15 --> F151["F1.5.1 Bảo trì & Hỗ trợ 7 Trạng thái (M-D Lịch sử)"]
    F15 --> F152["F1.5.2 Kiểm duyệt Khuyến mãi & Sự kiện / Thông báo"]
    F15 --> F153["F1.5.3 Tiếp nhận & Xử lý Phản ánh Khách tham quan"]

    F16 --> F161["F1.6.1 BC1 Tỷ lệ lấp đầy & BC2 HĐ đến hạn [TV1]"]
    F16 --> F162["F1.6.2 BC3 Điện nước, BC4 Công nợ & BC5 Phí-Thực thu [TV2]"]
```

---

## 2. Ánh xạ Use Case Cốt lõi (≥ 8 UC, có ≥ 2 luồng liên phân hệ TV1 ↔ TV2)

| Mã UC | Tên Use Case | Tác nhân | Phân hệ | Form / Endpoint / Service đối ứng |
| :--- | :--- | :--- | :--- | :--- |
| **UC01** | Đăng nhập & kiểm soát quyền RBAC | Nhân viên (9 vai trò), Người thuê | Chung | `AuthService.login_staff` / `login_tenant`, `AuthGuard` |
| **UC02** | Quản lý Gian hàng trực tiếp trên Sơ đồ 5 tầng | NV Kinh doanh, Admin | TV1 | `mapView` (`frm001_dm_gian_hang`), `LeasingService.save_map_space` |
| **UC03** | Đăng ký thuê online & Chuyển đổi thành Hợp đồng nháp | Khách tham quan → NV Kinh doanh | TV1 | `applyLease` → `applications` → `LeasingService.convert_application_to_lease` |
| **UC04** | Lập Hợp đồng nhiều gian (M-D), Duyệt vượt ngưỡng & Ký | NV Kinh doanh, Giám đốc BQL | TV1 | `leases` (`frm002_nv_hop_dong`), `LeasingService.save_draft_lease` / `change_lease_status` |
| **UC05** | Thu cọc → Bàn giao Nhận mặt bằng (`OPEN`) | Kế toán [TV2] ↔ Kinh doanh [TV1] | **Liên PH TV1↔TV2** | `collectDeposit` → `handover` (`LeasingService.handover`) |
| **UC06** | Chốt chỉ số Điện Nước & Lập Hóa đơn bậc thang (M-D) | Kỹ thuật viên, Kế toán | TV2 (đọc TV1) | `meters`, `invoices` (`BillingService.record_meter` / `issue_invoice`) |
| **UC07** | Báo chuyển khoản & Lập Phiếu thu phân bổ đa hóa đơn (M-D) | Người thuê ↔ Kế toán | TV2 | `claimPayment`, `payments` (`BillingService.create_receipt`) |
| **UC08** | Trả mặt bằng (`CLOSE`) & Quyết toán Đóng Hợp đồng | Kinh doanh [TV1] ↔ Kế toán [TV2] ↔ Giám đốc | **Liên PH TV1↔TV2** | `LeasingService.settle_and_close_lease` (kiểm tra đủ hóa đơn & hết nợ bên TV2) |
| **UC09** | Quy trình Bảo trì 7 trạng thái (có Nghiệm thu làm lại) | Người thuê, CSKH, Điều phối, KTV, Giám sát | Vận hành | `support` (`OperationsService.process_ticket_staff`) |
| **UC10** | Xem & Xuất Báo cáo Tổng hợp BC1–BC5 (Excel/PDF/CSV) | Quản lý, Kinh doanh, Kế toán | **Liên PH TV1↔TV2** | `reports` (`ReportService.generate` / `export_report`) |

---

## 3. Sơ đồ Thực thể Liên kết (ERD — Thực thể cụ thể, trừu tượng & ≥ 3 liên kết `n–n` có thuộc tính)

```mermaid
erDiagram
    TENANT ||--o{ LEASE : "ky_ket"
    LEASE ||--|{ LEASE_ITEM : "gom_gian"
    SPACE ||--o{ LEASE_ITEM : "duoc_thue_trong"
    MAP_UNIT |o--o| SPACE : "gan_vi_tri"
    SPACE ||--o{ LEASE_REQUEST : "nhan_dang_ky"
    LEASE ||--o{ RENEWAL_REQUEST : "yeu_cau"

    LEASE ||--o{ METER_READING : "chot_chi_so"
    SPACE ||--o{ METER_READING : "cong_to"
    LEASE ||--o{ INVOICE : "phat_hanh"
    INVOICE ||--|{ INVOICE_LINE : "chi_tiet_dong"

    RECEIPT ||--|{ RECEIPT_ALLOCATION : "phan_bo"
    INVOICE ||--o{ RECEIPT_ALLOCATION : "duoc_thanh_toan"
    PAYMENT_METHOD ||--o{ RECEIPT : "hinh_thuc"
    INVOICE ||--o{ PAYMENT_CLAIM : "bao_chuyen_khoan"

    TENANT ||--o{ MAINTENANCE_TICKET : "gui_su_co"
    SPACE ||--o{ MAINTENANCE_TICKET : "tai_gian"
    MAINTENANCE_TICKET ||--o{ TICKET_HISTORY : "lich_su"

    MALL_EVENT ||--o{ EVENT_REGISTRATION : "co_luot_dang_ky"
    TENANT ||--o{ PROMOTION : "dang_uu_dai"
```

### Giải trình thuộc tính lịch sử ở liên kết `n–n` (Câu hỏi B→A trọng tâm)
1. **`Lease ↔ Space` qua `LeaseItem` (`lease_items`)**: Lưu `area_snapshot` và `monthly_rent_snapshot` tại thời điểm ký hợp đồng, vì đơn giá cơ sở `Space.rate` hoặc chính sách ưu đãi (`standard`, `early -10%`, `long -15%`) có thể thay đổi về sau nhưng hợp đồng đã ký phải giữ nguyên giá đã cam kết.
2. **`Invoice ↔ InvoiceLine` (`invoice_lines`)**: Lưu `description`, `quantity`, `unit_price` theo bảng giá hiệu lực tại thời điểm phát hành hóa đơn. Khi Admin chỉnh bảng giá `ServiceRateConfig`, hóa đơn cũ không bị tính lại sai lệch lịch sử.
3. **`Receipt ↔ Invoice` qua `ReceiptAllocation` (`receipt_allocations`)**: Một phiếu thu có thể trả cho nhiều hóa đơn của cùng khách thuê và một hóa đơn có thể thu làm nhiều đợt (`PartialPaid` → `Paid`), với thuộc tính `amount` ghi chính xác số tiền phân bổ cho từng hóa đơn.
4. **`MallEvent ↔ Visitor` qua `EventRegistration` (`event_registrations`)**: Ràng buộc duy nhất `(event_id, email)` để chống đăng ký trùng và đếm sức chứa.

---

## 4. Quy tắc Nghiệp vụ & Ma trận Phân quyền (DFD → Thân hàm Code)

| Mã QT | Quy tắc nghiệp vụ phi tầm thường | Tiền điều kiện / Bất biến | Vị trí cài đặt (Domain / Service) |
| :--- | :--- | :--- | :--- |
| **QT01** | **Chống trùng lịch thuê mặt bằng** | Không gian không `off`; không trùng khoảng `[start, end]` với HĐ `Signed`/`Active`/`Closing`. | `LeasingService._has_lease_overlap()` |
| **QT02** | **Chính sách giá theo thời hạn & Ngưỡng duyệt** | `Early Bird -10%` chỉ cho phép `≤ 12` tháng; `Dài hạn -15%` yêu cầu `> 36` tháng; Tổng giá trị HĐ `> 500.000.000 đ` bắt buộc qua Giám đốc duyệt (`PendingApproval`). | `PricingStrategyRegistry`, `Lease.needs_director_approval()`, `LeaseStateFactory` |
| **QT03** | **Điều kiện nhận mặt bằng (`OPEN`)** | Hợp đồng phải ở trạng thái `Signed` và `deposit >= 3 * monthly_rent`. | `Lease.handover_open()`, `LeasingService.handover()` |
| **QT04** | **Chỉ số đơn điệu & liên tiếp kỳ** | `e1 >= e0`, `w1 >= w0`; kỳ chốt `PERIOD` phải kế tiếp kỳ trước, không nhảy cóc/trùng; chỉ sửa/xóa bản chốt mới nhất chưa có hóa đơn. | `MeterReading`, `BillingService.record_meter()` / `edit_meter()` |
| **QT05** | **Tính hóa đơn theo ngày giao kỳ & Điện bậc thang** | Tiền thuê tính theo `days / days_in_month`; Điện tính 2 bậc (`0..threshold` giá `e1`, vượt giá `e2`); 1 HĐ hiệu lực / gian / kỳ; không giảm giá vượt tổng trước thuế. | `Lease.prorated_rent_for_month()`, `TieredElectricRateStrategy`, `BillingService.preview_invoice()` |
| **QT06** | **Phân bổ phiếu thu & Hoàn tác an toàn** | Số tiền phân bổ nguyên dương `<= debt(inv)`; không vượt nợ; không thu cho HĐ đã hủy/khóa; không xóa cứng phiếu thu mà đánh dấu `voided` và đồng bộ lại trạng thái HĐ + Claim. | `BillingService.create_receipt()` / `reverse_receipt()` |
| **QT07** | **Quyết toán thanh lý hợp đồng (`Closing → Closed`)** | Phải đủ hóa đơn mọi tháng trong `[received, returned]`, đủ chỉ số `CLOSE` đúng ngày trả, công nợ `= 0`, không còn `PaymentClaim` chờ duyệt; hoàn cọc và khóa toàn bộ hóa đơn. | `LeasingService.settle_and_close_lease()` |
| **QT08** | **Bảo trì 7 trạng thái & RBAC đa tầng** | Chuyển đúng tuyến `Mới → Đã tiếp nhận → Đã phân công → Đang xử lý → Chờ nghiệm thu → Chờ bàn giao → Hoàn thành`; Giám sát/Người thuê từ chối trả về `Đang xử lý`; `AuthGuard` chặn mọi vai trò sai ngay tại Service. | `MaintenanceTicket`, `OperationsService`, `AuthGuard` |
