# Bảng Đối chiếu 20/20 Tiêu chí Phiếu Đánh giá MI4090 — BaDu Mall V9.5 (Nhóm 02 Người)

> Tài liệu tổng hợp minh chứng 2 chiều (`A ↔ B`) sẵn sàng đối chiếu trực tiếp tại buổi chấm vấn đáp 10–15 phút.

## Tự kê khai Khối lượng
- **BFD cấp 2:** `6` nhánh (`3` chung: `F1.1, F1.2, F1.6` + `3` nghiệp vụ: `F1.3 [TV1], F1.4 [TV2], F1.5 [Vận hành]`)
- **UC cốt lõi:** `10` UC (`3` luồng liên phân hệ `TV1 ↔ TV2`: `UC05, UC08, UC10`)
- **Form nghiệp vụ:** `15+` màn hình chung `1` Shell (`≥4` Master–Detail: Hợp đồng nhiều gian, Hóa đơn tháng, Phiếu thu đa hóa đơn, Bảo trì 7 bước + Sơ đồ 5 tầng SVG)
- **Báo cáo:** `5` báo cáo (`BC1–BC5`) có biểu đồ tương tác + xuất `.xlsx` / `.pdf` (font Unicode) / `.csv`
- **Entity / Lớp thực chất:** `24` Entity/VO có hành vi + `18` lớp GoF/Service/DAL (`>40` lớp thực chất, không đếm file rỗng/DTO/Enum)
- **CSDL 3NF:** `25` bảng (`4` bảng `n–n`/lịch sử; bảng danh mục đơn chỉ `1/25 = 4% ≤ 40%`; nhiều FK nối TV1–TV2)
- **Quy tắc nghiệp vụ:** `8` quy tắc phi tầm thường (`QT01–QT08`) + `9` vai trò RBAC nội bộ + Cổng Người thuê
- **GoF Patterns:** `5` mẫu thuộc **đủ 3 nhóm** (`Factory Method` [Creational], `Decorator` [Structural], `Strategy`, `State`, `Observer` [Behavioral])
- **Seed Data:** `2.346` lệnh `INSERT` phủ đủ **`25/25` bảng (0 bảng rỗng)**, trải `3` kỳ (`09–11/2026`), đủ mọi trạng thái (`Draft..Closed/Cancelled`, `PartialPaid/Paid/Overdue`, `voided`, 8 trạng thái bảo trì)
- **Kiểm thử tự động:** **`47/47 PASS`** (`28` Unit AAA/Mock + `10` SQLite Integration + `4` AST/Clean-Room Audit + `5` API Routes)

---

## Đối chiếu chi tiết 20/20 Tiêu chí

| Mã | Nhóm | Trạng thái | Minh chứng (`Tài liệu | Tệp/Lớp | Chỉ số`) |
| :---: | :--- | :---: | :--- |
| **1.1** | Quy mô & Chức năng liên phân hệ | **ĐẠT (A)** | `docs/02` | `frontend/index.html`, `leasing_service.py`, `billing_service.py`, `operations_service.py`, `security.py` | 6 nhánh BFD, 10 UC (3 liên PH), 15+ màn hình chung 1 Shell, 9 vai trò RBAC + Tenant. |
| **1.2** | Master–Detail, Lọc & Báo cáo | **ĐẠT (A)** | `docs/02`, `docs/04` | `report_service.py`, `exporters.py` | ≥4 M-D thực chất, lọc đa tiêu chí + xóa lọc, BC1–BC5 có biểu đồ, xuất Excel/PDF/CSV có tiêu đề, ngày xuất, Tổng cộng, không vỡ font Việt (`test_07`, `test_all_15_report_exports`). |
| **1.3** | Seed Data liên thông 2 phân hệ | **ĐẠT (A)** | `database/seed.sql` | `seed_loader.py`, `test_integration_sqlite.py` (`test_01`, `test_10`) | 2.346 INSERT phủ đủ 25/25 bảng (0 bảng rỗng), 3 kỳ `09–11/2026`, đủ đơn `Cancelled` (`INVH700`), `Closed` (`HDHIST7`), phiếu thu hoàn tác, nợ quá hạn, nạp trực tiếp qua `PRAGMA foreign_key_check = []`. |
| **1.4** | Clean-Room, Hồ sơ & Đóng gói | **ĐẠT (A)** | `README.md`, `slides/BaDuMall_ThuyetTrinh.pdf`, `docs/BaDuMall_Demo.mp4`, `.gitignore`, `package_release.py` | 0 đường dẫn cứng (`test_zero_hardcoded_local_paths`), 1-click `run_app.bat` / `run_tests.bat`, gói sạch `dist/BaDuMall_V9.5_CleanRoom.zip`. *(Lưu ý: duy trì lịch sử Git nhóm ≥24 commits rải ≥3 tuần & PR/Merge trên repo nộp bài).* |
| **2.1** | UI/UX đồng nhất & Validation 2 lớp | **ĐẠT (A)** | `frontend/index.html`, `frontend/api_client.js`, `domain/date_utils.py`, `domain/entities_*.py` | 1 Main Shell thống nhất, định dạng VND `#,##0` & `dd/MM/yyyy`, Validation Lớp 1 (UI `aria-invalid`) + Lớp 2 (Domain/Service `ValidationException` 400). |
| **2.2** | End-to-End, Ngoại lệ, Bảo mật & ACID | **ĐẠT (A)** | `domain/exceptions.py`, `application/security.py`, `infrastructure/db_connection.py` | Cây `BaduException` đa hình HTTP status, PBKDF2-HMAC-SHA256 + salt (120.000 vòng), 100% Parameterized SQL & 0 empty `except: pass` (kiểm AST), `SqliteUnitOfWork` ACID Rollback. |
| **2.3** | Hiệu năng, Config ngoài & Tái lập | **ĐẠT (A)** | `config/appsettings.json`, `config/appsettings.sample.json`, `infrastructure/config.py`, `reset_db.py` | Batch-load chống N+1 query (`_load_items_map`, `_load_invoice_lines`, `_load_allocations`), chỉ mục SQLite, cấu hình ngoài đầy đủ (DB, Host/Port, PBKDF2, ngưỡng duyệt, số tháng cọc). |
| **2.4** | Clean Code, DRY & Quy ước | **ĐẠT (A)** | `docs/CodingConventions.md`, `domain/date_utils.py` (`next_prefixed_id`) | Cấu trúc 4 tầng nhất quán, DRY (loại bỏ trùng lặp `_next_id`), 0 dead code (Decorator & mọi Pattern chạy thật qua Call Stack). |
| **3.1** | Khảo sát 4W+1H, Biểu mẫu, BFD & UC | **ĐẠT (A)** | `docs/01`, `docs/02`, `docs/05` | Ánh xạ 2 chiều `BM01–BM06 ↔ F1.1–F1.6 ↔ UC01–UC10 ↔ Form/Service`. |
| **3.2** | ERD (≥3 n–n) ↔ ≥13 Entity thực chất | **ĐẠT (A)** | `docs/ERD_Chen_BaDuMall.svg`, `domain/entities_*.py` | 24 Entity có hành vi, 4 quan hệ `n–n`/lịch sử (`LeaseItem`, `InvoiceLine`, `ReceiptAllocation`, `EventRegistration`) bảo toàn snapshot giá. |
| **3.3** | ≥8 Quy tắc nghiệp vụ & RBAC ≥3 vai trò | **ĐẠT (A)** | `docs/02`, `leasing_service.py`, `billing_service.py`, `operations_service.py`, `security.py` | 8 quy tắc `QT01–QT08` đặt đúng Information Expert; `AuthGuard` chặn trực tiếp tại BLL (không chỉ ẩn nút UI). |
| **4.1** | UML Tổng (≥20 lớp), 6 Quan hệ & 3NF | **ĐẠT (A)** | `docs/03`, `database/schema.sql`, `src/badu_mall/` | Khớp 1–1 Code ↔ UML (0 Drift), đủ 6 quan hệ UML, 25 bảng 3NF có PK/FK/CHECK/ON DELETE CASCADE. |
| **4.2** | ≥4 Sơ đồ Hành vi Động ↔ Debugger | **ĐẠT (A)** | `docs/03` (State Machine + 3 Sequence: Thu tiền, Quyết toán TV1↔TV2, Xuất Báo cáo Decorator), `docs/05` | Khớp 100% Call Stack thực khi đặt Breakpoint (`api_app → Service → AuthGuard → UnitOfWork → Repository`). |
| **4.3** | Kiến trúc Phân tầng & AST Import Audit | **ĐẠT (A)** | `docs/03`, `tests/test_architecture_audit.py` | 0 `sqlite3`/`fastapi` trong `domain/` & `application/`, 0 Circular Dependency, chạy Headless Unit Test < 0.1s. |
| **4.4** | Bất biến, Đóng gói & Cross-Module LSP | **ĐẠT (A)** | `entities_leasing.py`, `entities_billing.py`, `test_unit_domain_and_patterns.py` (`test_03`, `test_13`, `test_17`) | Bảo vệ bất biến (`tuple` read-only, `unlink_lease`), **Cross-Module LSP**: `PaymentClaim` (TV2) kế thừa `CommercialSubmission` (TV1) chạy đa hình 0 `isinstance`/cast. |
| **4.5** | SOLID (SRP, ISP, DIP/DI) & Hợp đồng TV1↔TV2 | **ĐẠT (A)** | `domain/interfaces.py`, `presentation/composition_root.py` | 100% Constructor Injection qua Interfaces ABC (`IBillingRepository`, `ILeaseRepository`, `INotificationSubject`,...), 0 `new Sqlite*` trong BLL. |
| **4.6** | ≥3 Mẫu GoF (Đủ 3 Nhóm) & Live OCP | **ĐẠT (A)** | `domain/patterns/*` (5 mẫu: Factory Method, Decorator, Strategy, State, Observer), `docs/05` | Đủ cả 3 nhóm GoF (Creational + Structural + Behavioral), cầu nối TV1↔TV2 qua Observer & Decorator, kịch bản Live OCP chuẩn 100% chạy ngay. |
| **5.1** | Ma trận Truy vết & ≥18 Unit Tests Mock | **ĐẠT (A)** | `docs/04`, `tests/test_unit_domain_and_patterns.py` (17), `tests/test_unit_services_mock.py` (11) | 28 Unit Tests chuẩn AAA (Mock chéo TV1↔TV2), chạy PASS 100% không cần DB. |
| **5.2** | ≥8 Integration Tests (Rollback, BC, RBAC) | **ĐẠT (A)** | `tests/test_integration_sqlite.py` (10 ca) | Đủ 4 nhóm: 2× luồng E2E TV1↔TV2, 2× Rollback tiêm lỗi xuyên PH, 2× Báo cáo khớp tính tay & loại `Cancelled`, 2× RBAC đa vai trò + xác minh Decorator Audit Log. |
| **5.3** | Live Fault-Injection, Debug & Hồi quy | **ĐẠT (A)** | `run_tests.py`, `docs/05` | 47/47 PASS; kịch bản tiêm lỗi `pricing_strategy.py:48` & Rollback `test_03`/`test_09` bắt lỗi FAIL đỏ tức thì. |
