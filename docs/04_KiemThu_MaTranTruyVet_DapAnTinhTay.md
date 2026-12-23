# Bước V — Kiểm thử, Ma trận Truy vết & Đáp án Tính tay

*(Theo Rubric MI4090 Mục 5.1–5.3 & Kịch bản kiểm định sống)*

---

## 1. Kết quả Chạy Kiểm thử Tự động
- **Lệnh chạy:** `python run_tests.py`
- **Tổng số test:** **47 tests** (`PASS 47/47`):
  - **28 Unit Tests** (0 DB — `17` Domain/Pattern gồm Cross-Module LSP TV1↔TV2 & Structural Decorator + `11` Service Mock qua `Fake*Repository`, `FakeClock`, `FakeUnitOfWork`, `SpyNotificationObserver`).
  - **10 Integration Tests** trên SQLite 3NF thật (`:memory:` khởi tạo từ `database/schema.sql`, gồm `2` ca Fault-Injection Rollback xuyên phân hệ, `2` ca RBAC 3+ vai trò, đối chứng tính tay `BC1..BC5`, xuất Excel/PDF có `Ngày xuất` & `Tổng cộng` + xác minh `AuditedReportExporterDecorator` ghi Audit Log thật, và kiểm tra nạp trực tiếp `seed.sql`).
  - **4 Architecture & Clean-Room Audit Tests** (phân tích AST `domain/` và `application/` chứng minh 0 `sqlite3`/`fastapi`, 0 nối chuỗi SQL, 0 `except: pass` rỗng và 0 đường dẫn cứng ổ đĩa).
  - **5 Presentation API & Serializer Tests** (`test_api_routes.py`, gồm kiểm tra lưu bền vững xuống file SQLite sau khi khởi tạo lại container, đánh dấu đã đọc thông báo, bắt lỗi `400 ValidationException` trên payload số không hợp lệ tại 10 API, và xuất đủ 15 tổ hợp `BC1..BC5 × xlsx/pdf/csv`).

---

## 2. Ma trận Truy vết (`Rule ↔ TC-ID ↔ Mã nguồn`)

| TC-ID | Loại Test | Quy tắc / Kỹ thuật | Tệp & Phương thức kiểm thử | Đối tượng được kiểm chứng |
| :--- | :--- | :--- | :--- | :--- |
| **UT-01..03** | Unit (EP/BVA/Inv) | Diện tích > 0, MST 10–13 số, `Lease.items` bất biến `tuple` | `test_unit_domain_and_patterns.py` (`test_01..03`) | `Space`, `Tenant`, `Lease` |
| **UT-04..06** | Unit (Strategy/OCP) | Biên 12 tháng (`EarlyBird -10%`), >36 tháng (`LongTerm -15%`), mở rộng OCP | `test_unit_domain_and_patterns.py` (`test_04..06`) | `PricingStrategyRegistry` |
| **UT-07** | Unit (Strategy) | Điện bậc thang (`150 kWh` = `100*2000 + 50*2500`) + Nước + Phí chung | `test_unit_domain_and_patterns.py` (`test_07`) | `TieredElectricRateStrategy` |
| **UT-08..10** | Unit (State/Inv) | State Guard duyệt >500M, cấm hủy HĐ đã thu tiền, cấm phân bổ trùng | `test_unit_domain_and_patterns.py` (`test_08..10`) | `LeaseStateFactory`, `Invoice`, `Receipt` |
| **UT-11..15** | Unit (Observer/Factory/Cross-LSP) | `DomainEventBus`, `ReportExporterFactory`, **Cross-Module LSP** (`LeaseRequest`/`RenewalRequest` [TV1] + `PaymentClaim` [TV2] qua `CommercialSubmission`), sync `PartialPaid/Paid`, đa hình `BaduException.http_status` | `test_unit_domain_and_patterns.py` (`test_11..15`) | `DomainEventBus`, `ReportExporterFactory`, `CommercialSubmission`, `BaduException` |
| **UT-16..17** | Unit (Decorator/Encap) | Structural `AuditedReportExporterDecorator` phát sự kiện `REPORT_EXPORTED`; `LeaseRequest.unlink_lease()` bảo toàn đóng gói | `test_unit_domain_and_patterns.py` (`test_16..17`) | `AuditedReportExporterDecorator`, `LeaseRequest` |
| **SM-01..03** | Unit Mock (TV1) | Chống trùng lịch, chặn bàn giao thiếu cọc, chặn quyết toán khi Mock TV2 còn nợ | `test_unit_services_mock.py` (`test_01..03`) | `LeasingService` |
| **SM-04..06** | Unit Mock (TV2) | Hóa đơn `12.567.500 đ` khớp tính tay, cấm trùng hóa đơn kỳ, cấm thu vượt nợ | `test_unit_services_mock.py` (`test_04..06`) | `BillingService` |
| **SM-07..11** | Unit Mock (RBAC/Ops/Cross-DIP) | Chặn `bill` duyệt HĐ, bảo trì 7 bước + làm lại, PBKDF2-SHA256 hash, hoàn tác phiếu thu đồng bộ hóa đơn qua Mock, tiêm Mock `IReportExporterFactory` | `test_unit_services_mock.py` (`test_07..11`) | `AuthGuard`, `OperationsService`, `PasswordHasher`, `BillingService`, `ReportService` |
| **IT-01..02** | Integration (SQLite) | Seed > 120 dòng đủ 3 kỳ; luồng E2E từ Draft → Closed hoàn cọc `16.500.000 đ` | `test_integration_sqlite.py` (`test_01..02`) | `LeasingService` ↔ `BillingService` ↔ SQLite |
| **IT-03, IT-09** | Integration (**2× Rollback**) | Tiêm lỗi `RuntimeError` giữa giao dịch thu tiền (`IT-03`) và giữa quyết toán liên phân hệ TV1↔TV2 (`IT-09`) → `ROLLBACK` sạch cả 2 phân hệ | `test_integration_sqlite.py` (`test_03`, `test_09`) | `SqliteUnitOfWork` |
| **IT-04..05** | Integration (Báo cáo) | `BC1..BC5` khớp đáp án tính tay và **loại bỏ hóa đơn `Cancelled`** (`INVH700`) | `test_integration_sqlite.py` (`test_04..05`) | `ReportService` |
| **IT-06..08, IT-10** | Integration (2× RBAC/Export/Auth/Seed) | Chặn sai quyền đa vai trò tại BLL (`IT-06`, `IT-10`), xuất `.xlsx` + `.pdf` tiếng Việt chuẩn & xác minh Decorator ghi Audit Log (`IT-07`), kiểm PBKDF2 login (`IT-08`), nạp trực tiếp `seed.sql` đạt `PRAGMA foreign_key_check` (`IT-10`) | `test_integration_sqlite.py` (`test_06..08`, `test_10`) | `ReportService`, `Excel/PdfExporter`, `AuditedReportExporterDecorator`, `AuthService` |
| **ARCH-01..04** | AST & Clean-Room Audit | Quét AST chứng minh 0 `sqlite3`/`fastapi` trong `domain/` & `application/`, 0 nối chuỗi SQL, 0 `except: pass` rỗng, 0 đường dẫn cứng `C:\Users\` | `test_architecture_audit.py` (`test_01..04`) | Clean 4-Layer + DIP + Clean-Room |
| **API-01..05** | Presentation API | Bootstrap serializer, staff login & export binary, 15 tổ hợp xuất báo cáo (full & empty), Validation `400` trên payload số sai biên, bền vững SQLite sau reload | `test_api_routes.py` (`test_01..05`) | `api_app.py`, `state_serializer.py` |

---

## 3. Bảng Đáp án Tính tay Đối chứng (Phục vụ Vấn đáp Báo cáo)

### A. Đáp án tính tay Hóa đơn `HD001` (100 m², thuê `10.000.000 đ/tháng`, 150 kWh, 5 m³ nước)
- Tiền thuê (30/30 ngày): `10.000.000 đ`
- Điện bậc 1 (`0–100 kWh`): `100 × 2.000 = 200.000 đ`
- Điện bậc 2 (`50 kWh` vượt ngưỡng): `50 × 2.500 = 125.000 đ`
- Nước: `5 × 20.000 = 100.000 đ`
- Phí chung: `100 m² × 10.000 = 1.000.000 đ`
- **Trước VAT:** `11.425.000 đ` → **VAT 10%:** `1.142.500 đ` → **Tổng thanh toán:** **`12.567.500 đ`** *(Khớp `SM-04`!)*.

### B. Đáp án tính tay Khách thuê lịch sử `KHIST7` trên `BC4` & `BC5` (Gian `A105`, 45 m², thuê `4.950.000 đ/tháng`)
- `INVH701` (phát hành `2026-09-30`, 50 kWh, 2 m³, thu ngày `2026-10-05`):
  - Trước VAT: `4.950.000 + 100.000 + 40.000 + 450.000 = 5.540.000 đ`
  - VAT 10%: `554.000 đ` → Tổng: **`6.094.000 đ`**
- `INVH702` (phát hành `2026-10-31`, 50 kWh, 4 m³, thu ngày `2026-11-05`):
  - Trước VAT: `4.950.000 + 100.000 + 80.000 + 450.000 = 5.580.000 đ`
  - VAT 10%: `558.000 đ` → Tổng: **`6.138.000 đ`**
- `INVH700` (`Cancelled`): **BỊ LOẠI** khỏi `BC4` và `BC5`.
- Kết quả `BC5` lọc `2026-09-01` → `2026-10-31` cho `KHIST7`:
  - Tháng `2026-09`: `[5.540.000, 554.000, 6.094.000, 0]` (vì thu tiền ngày `05/10`!)
  - Tháng `2026-10`: `[5.580.000, 558.000, 6.138.000, 6.094.000]` *(Khớp `IT-04`!)*.

---

## 4. Hướng dẫn Thử nghiệm Sống tại Buổi Vấn đáp (Live Probes)

1. **Live OCP (2–3 phút, tắt AI, 0 sửa lớp cũ):**
   - *Kịch bản A (Strategy):* Tạo lớp `Vip25PricingStrategy(IPricingStrategy)` giảm 25% và đăng ký `registry.register("vip25", ...)` trong `composition_root.py` — không sửa dòng nào trong `Lease` hay `LeasingService`.
   - *Kịch bản B (Factory Method):* Tạo lớp `HtmlReportExporter(IReportExporter)` và đăng ký `exporter_factory.register("html", ...)` — không sửa `ReportService`.
2. **Live Fault-Injection & Debug Call Stack:**
   - Thử sửa `>=` thành `>` tại `EarlyBirdPricingStrategy` (`pricing_strategy.py`), chạy `python run_tests.py` → `test_04_early_bird_strategy...` chuyển **FAIL đỏ** ngay lập tức; đặt Breakpoint tại `BillingService.create_receipt` để đối chiếu Call Stack: `api_app → BillingService → AuthGuard → SqliteUnitOfWork → SqliteBillingRepository`.
