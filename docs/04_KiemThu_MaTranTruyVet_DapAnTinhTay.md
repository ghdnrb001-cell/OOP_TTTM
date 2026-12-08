# Bước V — Kiểm thử, Ma trận Truy vết & Đáp án Tính tay

*(Theo Rubric MI4090 Mục 5.1–5.3 & Kịch bản kiểm định sống)*

---

## 1. Kết quả Chạy Kiểm thử Tự động
- **Lệnh chạy:** `python run_tests.py`
- **Tổng số test:** **43 tests** (`PASS 43/43`):
  - **26 Unit Tests** (0 DB — `15` Domain/Pattern + `11` Service Mock qua `Fake*Repository`, `FakeClock`, `FakeUnitOfWork`, `SpyNotificationObserver`).
  - **10 Integration Tests** trên SQLite 3NF thật (`:memory:` khởi tạo từ `database/schema.sql`, gồm `2` ca Fault-Injection Rollback xuyên phân hệ, `2` ca RBAC 3+ vai trò, đối chứng tính tay `BC1..BC5`, xuất Excel/PDF có `Ngày xuất` & `Tổng cộng`, và kiểm tra nạp trực tiếp `seed.sql`).
  - **2 Architecture Audit Tests** (phân tích AST `domain/` và `application/` chứng minh 0 `sqlite3`/`fastapi`).
  - **5 Presentation API & Serializer Tests** (`test_api_routes.py`, gồm kiểm tra lưu bền vững xuống file SQLite sau khi khởi tạo lại container, đánh dấu đã đọc thông báo, bắt lỗi `400 ValidationException` trên payload số không hợp lệ tại 10 API, và xuất đủ 15 tổ hợp `BC1..BC5 × xlsx/pdf/csv`).

---

## 2. Ma trận Truy vết (`Rule ↔ TC-ID ↔ Mã nguồn`)

| TC-ID | Loại Test | Quy tắc / Kỹ thuật | Tệp & Phương thức kiểm thử | Đối tượng được kiểm chứng |
| :--- | :--- | :--- | :--- | :--- |
| **UT-01..03** | Unit (EP/BVA/Inv) | Diện tích > 0, MST 10–13 số, `Lease.items` bất biến `tuple` | `test_unit_domain_and_patterns.py` (`test_01..03`) | `Space`, `Tenant`, `Lease` |
| **UT-04..06** | Unit (Strategy/OCP) | Biên 12 tháng (`EarlyBird -10%`), >36 tháng (`LongTerm -15%`), mở rộng OCP | `test_unit_domain_and_patterns.py` (`test_04..06`) | `PricingStrategyRegistry` |
| **UT-07** | Unit (Strategy) | Điện bậc thang (`150 kWh` = `100*2000 + 50*2500`) + Nước + Phí chung | `test_unit_domain_and_patterns.py` (`test_07`) | `TieredElectricRateStrategy` |
| **UT-08..10** | Unit (State/Inv) | State Guard duyệt >500M, cấm hủy HĐ đã thu tiền, cấm phân bổ trùng | `test_unit_domain_and_patterns.py` (`test_08..10`) | `LeaseStateFactory`, `Invoice`, `Receipt` |
| **UT-11..14** | Unit (Observer/Factory/LSP) | `DomainEventBus`, `ReportExporterFactory`, đa hình `CommercialSubmission`, sync `PartialPaid/Paid` | `test_unit_domain_and_patterns.py` (`test_11..14`) | `DomainEventBus`, `ReportExporterFactory`, `LeaseRequest`, `RenewalRequest` |
| **SM-01..03** | Unit Mock (TV1) | Chống trùng lịch, chặn bàn giao thiếu cọc, chặn quyết toán khi Mock TV2 còn nợ | `test_unit_services_mock.py` (`test_01..03`) | `LeasingService` |
| **SM-04..06** | Unit Mock (TV2) | Hóa đơn `12.567.500 đ` khớp tính tay, cấm trùng hóa đơn kỳ, cấm thu vượt nợ | `test_unit_services_mock.py` (`test_04..06`) | `BillingService` |
| **SM-07..09** | Unit Mock (RBAC/Ops) | Chặn `bill` duyệt HĐ, bảo trì 7 bước + làm lại, PBKDF2-SHA256 hash | `test_unit_services_mock.py` (`test_07..09`) | `AuthGuard`, `OperationsService`, `PasswordHasher` |
| **IT-01..02** | Integration (SQLite) | Seed > 120 dòng đủ 3 kỳ; luồng E2E từ Draft → Closed hoàn cọc `16.500.000 đ` | `test_integration_sqlite.py` (`test_01..02`) | `LeasingService` ↔ `BillingService` ↔ SQLite |
| **IT-03** | Integration (**Rollback**) | Tiêm lỗi `RuntimeError` vào `save_invoice` giữa giao dịch thu tiền → `ROLLBACK` sạch | `test_integration_sqlite.py` (`test_03`) | `SqliteUnitOfWork` |
| **IT-04..05** | Integration (Báo cáo) | `BC1..BC5` khớp đáp án tính tay và **loại bỏ hóa đơn `Cancelled`** (`INVH700`) | `test_integration_sqlite.py` (`test_04..05`) | `ReportService` |
| **IT-06..08** | Integration (RBAC/Export/Auth) | Chặn sai quyền tại BLL, xuất `.xlsx` + `.pdf` tiếng Việt chuẩn, kiểm PBKDF2 login | `test_integration_sqlite.py` (`test_06..08`) | `ReportService`, `Excel/PdfExporter`, `AuthService` |
| **ARCH-01..02** | AST Audit | Quét `import` chứng minh 0 `sqlite3`/`fastapi` trong `domain/` & `application/` | `test_architecture_audit.py` | Clean 3-Layer + DIP |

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
