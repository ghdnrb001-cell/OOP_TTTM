# Hướng dẫn Vấn đáp Sống — Đối chiếu A ↔ B, Nhiễu loạn (Δ), Đánh đổi (W), Live OCP & Debug (MI4090)

Tài liệu ôn tập nhanh phục vụ **Trục II (6.00 điểm / 60%)** theo đúng Ngân hàng phép thử Phần V của Phiếu đánh giá `MI4090`.

---

## 1. Đối chiếu Ngược `B → A` (Đọc từ Giao diện/Code về Nghiệp vụ, không nhìn comment)

| Điểm chạm trên Web UI (`frontend/index.html`) | Biểu mẫu khảo sát (`docs/01`) | Nút BFD | Bảng 3NF & Lớp Entity/Service | Giải trình nghiệp vụ cốt lõi |
| :--- | :--- | :--- | :--- | :--- |
| Cột `Tiền thuê/tháng` trong Hợp đồng (`leases`) | `BM02` | `F1.3.2` | `lease_items.monthly_rent_snapshot` (`LeaseItem`) | Lưu **snapshot giá thỏa thuận lúc ký**; khi BQL sửa `spaces.rate` ở năm sau, hợp đồng cũ vẫn giữ đúng tiền thuê & tiền cọc đã cam kết. |
| Chi tiết dòng tiền trên Hóa đơn (`invoices`) | `BM05` | `F1.4.2` | `invoice_lines(description, quantity, unit_price)` (`InvoiceLine`) | Lưu **đơn giá điện/nước/phí chung lúc phát hành**; chỉnh `service_rates` không làm sai số hóa đơn kỳ trước. |
| Phân bổ 1 Phiếu thu cho nhiều Hóa đơn (`payments`) | `BM06` | `F1.4.3` | `receipt_allocations(receipt_id, invoice_id, amount)` (`ReceiptAllocation`) | Quan hệ `n–n` có thuộc tính `amount`: 1 phiếu thu trả góp nhiều hóa đơn cùng khách; 1 hóa đơn có thể thu làm nhiều lần (`PartialPaid` → `Paid`). |
| Nút `Quyết toán & đóng` ở `handover` | `BM03` | `F1.3.3` | `LeasingService.settle_and_close_lease()` | Luồng **liên phân hệ TV1 ↔ TV2**: kiểm tra qua `IBillingRepository` & `IMeterRepository` bảo đảm đủ chỉ số `CLOSE`, đủ hóa đơn mọi tháng, `debt == 0` mới hoàn cọc và khóa hóa đơn. |

---

## 2. Câu hỏi Nhiễu loạn (`Δ`) — Thay đổi Yêu cầu tại Chỗ

1. **`Δ1`: Bỏ kiểm tra trên Giao diện, gọi thẳng `LeasingService.change_lease_status(actor, "HD1", "Approved")` với tài khoản Kế toán (`bill`) có qua không?**
   - **Trả lời:** **Bị chặn 100%**. Đầu `change_lease_status` gọi `AuthGuard.require_staff_module(actor, "leases")` (và `LeaseStateFactory` ở `PendingApprovalState.approve()` chặn chỉ `admin`/`manager`), ném `UnauthorizedRoleException` (`HTTP 403`). *Minh chứng:* `test_07_rbac_blocks_billing_role_from_approving_lease_directly`.
2. **`Δ2`: Nếu chuyển `tenants → leases` hoặc `leases → spaces` từ `n–n` về `1–n`, hay mở public `Lease._items` thành `list` công khai sẽ hỏng gì?**
   - Mở `Lease._items` (hiện đang trả về `tuple(self._items)` ở `entities_leasing.py`) cho phép code ngoài `.append()` trực tiếp làm lệch `monthly_rent()`, `deposit >= 3*rent` và bỏ qua kiểm tra trùng lịch `_has_lease_overlap()`.
   - Bỏ bảng nối `lease_items` (`n–n`) về `1–n` làm 1 hợp đồng chỉ thuê được tối đa 1 gian, không thuê gộp nhiều ô F&B/chủ lực được và mất nơi lưu `area_snapshot`, `monthly_rent_snapshot`.
3. **`Δ3`: Đổi CSDL từ SQLite sang PostgreSQL hoặc In-Memory Test thì sửa những tệp nào?**
   - **0 dòng sửa** trong `domain/` và `application/`. Chỉ viết `Postgres*Repository` triển khai các Interface trong `domain/interfaces.py` và đổi đăng ký trong **`src/badu_mall/presentation/composition_root.py`**.

---

## 3. Phản biện Đánh đổi (`W — Why not Y?`)

1. **Vì sao tách 4 tầng + Interface thay vì viết SQL thẳng trong FastAPI / HTML?**
   - Nếu viết SQL trong endpoint/form: không thể chạy `26 Unit Tests` độc lập trong `< 0.1s` khi tắt DB; nhân bản công thức tính điện bậc thang / tiền thuê lẻ ngày ở nhiều nơi; thay đổi schema hay chuyển báo cáo sang CSV/PDF làm vỡ giao diện.
2. **Nêu ≥ 2 nhược điểm thực tế của 5 mẫu GoF (3 nhóm) đang dùng:**
   - **Strategy & Factory (`PricingStrategyRegistry`, `ReportExporterFactory`):** tăng số lượng file/lớp cho các biến thể nhỏ; với bài toán chỉ có 1–2 nhánh cố định hiếm thay đổi thì gây Over-engineering.
   - **Decorator (`AuditedReportExporterDecorator`):** nếu lồng nhiều lớp Decorator liên tiếp sẽ làm tăng độ sâu Call Stack, khó gỡ lỗi thứ tự bọc nếu thiếu quy ước rõ tại `composition_root.py`.
   - **State (`ILeaseState`):** mỗi trạng thái cần 1 class (`DraftState..CancelledState`), khi cần thêm luật chuyển trạng thái cắt ngang nhiều trạng thái phải chỉnh nhiều state class hoặc thêm base method chung.
   - **Observer (`DomainEventBus`):** khó theo dõi tuần tự thực thi trực tiếp trên Stack Trace khi có nhiều Observer; dễ rò rỉ bộ nhớ nếu gắn listener vòng đời ngắn mà quên `detach()`.

---

## 4. Kịch bản Thực hành Sống Tắt AI (Live OCP 2–5 phút & Fault-Injection)

### Kịch bản Live OCP 1 (TV1) — Thêm chiến lược giá mới (0 sửa code cũ)
1. Mở `src/badu_mall/domain/patterns/pricing_strategy.py`, thêm class:
   ```python
   class Holiday20PricingStrategy(IPricingStrategy):
       @property
       def code(self) -> str:
           return "holiday20"

       @property
       def label(self) -> str:
           return "Ưu đãi Lễ -20%"

       def validate_term(self, start_date: str, end_date: str) -> None:
           return None

       def compute_monthly_rent(self, space: Space) -> int:
           return round(space.rate * space.area * 0.80)
   ```
2. Mở `src/badu_mall/presentation/composition_root.py`, đăng ký `pricing_registry.register("holiday20", lambda _=None: Holiday20PricingStrategy())` (đã được kiểm chứng bằng `test_06_pricing_registry_ocp_extension_without_modifying_existing_code`).

### Kịch bản Live OCP 2 (TV2) — Thêm định dạng xuất báo cáo mới (0 sửa `ReportService`)
1. Thêm `MarkdownReportExporter(IReportExporter)` vào `src/badu_mall/infrastructure/exporters.py`.
2. Đăng ký `exporter_factory.register("md", lambda: AuditedReportExporterDecorator(MarkdownReportExporter(), event_bus, actor="report_export"))` tại `composition_root.py`. `ReportService.export_report()` tự động hỗ trợ `"md"` và tự ghi Audit Log qua Decorator mà không sửa 1 dòng nào!

### Kịch bản Live Cross-Module LSP (TV1 ↔ TV2)
- Mở `tests/test_unit_domain_and_patterns.py` (`test_13_lsp_polymorphic_commercial_submissions_withdraw`): danh sách kiểu cha `CommercialSubmission` (TV1) chứa cả `LeaseRequest`, `RenewalRequest` (TV1) lẫn `PaymentClaim` (TV2) và gọi đa hình `sub.can_withdraw()` / `sub.withdraw(...)` hoàn toàn không cần `isinstance` hay ép kiểu.

### Kịch bản Live Fault-Injection & Debug Call Stack (VS Code Breakpoint)
1. **Tiêm lỗi Logic:** Mở `src/badu_mall/domain/patterns/pricing_strategy.py` dòng 48, đổi `if end_date > term_end(start_date, 12):` thành `if end_date >= term_end(start_date, 12):` trong `EarlyBirdPricingStrategy.validate_term()`. Chạy `python run_tests.py` → `test_04_early_bird_strategy_boundary_12_months_valid_vs_13_months_rejected` **FAIL ngay lập tức**.
2. **Tiêm lỗi Rollback:** Đặt Breakpoint tại `src/badu_mall/application/billing_service.py` trong `create_receipt()` hoặc `tests/test_integration_sqlite.py` (`test_03_fault_injection_acid_rollback_leaves_sqlite_clean`) để xem Call Stack đi qua đúng thứ tự:
   `api_app.create_receipt()` → `BillingService.create_receipt()` → `AuthGuard.require_staff_module()` → `SqliteUnitOfWork.__enter__()` (`BEGIN IMMEDIATE`) → `SqliteBillingRepository.save_receipt()` → `SqliteUnitOfWork.__exit__()` (`ROLLBACK` khi ném lỗi).
