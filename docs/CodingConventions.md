# Quy chuẩn Lập trình & Kiến trúc 4 Tầng (Coding Conventions — BaDu Mall V9.5)

Tài liệu quy chuẩn đồng bộ cho hệ thống **BaDu Mall Management System V9.5** (**Python 3.11+ · OOP 4 tầng chuẩn DIP · FastAPI REST · SQLite 3NF · HTML5/JS**).

---

## 1. Kiến trúc Phân tầng & Quy tắc Tham chiếu 1 chiều (DIP)

```text
  frontend/index.html + api_client.js (HTML5/CSS3/ES6)
           │  HTTP / JSON + X-Auth-Token
           ▼
  src/badu_mall/presentation/   (api_app.py, composition_root.py, state_serializer.py)
           │                          │
           ▼                          ▼
  src/badu_mall/application/    src/badu_mall/infrastructure/
  (Services, AuthGuard, DTO)    (Sqlite*Repository, UnitOfWork, Exporters, Config)
           │                          │
           └──────────▶  src/badu_mall/domain/  ◀──────────┘
                         (Entities, Value Objects, Enums, Exceptions, Interfaces ABC, 5 GoF Patterns / 3 nhóm)
```

### Quy tắc bắt buộc (Kiểm chứng tự động qua AST `tests/test_architecture_audit.py`)
1. **`domain/` (Lõi nghiệp vụ thuần túy):**
   - Tuyệt đối **không import** `sqlite3`, `fastapi`, `openpyxl`, `reportlab`, `application`, hay `infrastructure`.
   - Mọi thực thể (`Space`, `Tenant`, `Lease`, `Invoice`, `Receipt`, `MaintenanceTicket`,...) bảo vệ bất biến qua thuộc tính private `_field`, `@property` read-only, trả về `tuple` thay cho `list` nội bộ (tránh Anemic Domain Model).
2. **`application/` (Tầng Dịch vụ BLL & Bảo mật):**
   - Giao tiếp **100% qua Interfaces (`ABC`)** trong `domain/interfaces.py` (`ISpaceRepository`, `ILeaseRepository`, `IBillingRepository`, `IUserRepository`, `IOperationsRepository`, `IUnitOfWork`, `IClock`, `INotificationSubject`, `IPricingStrategyRegistry`, `IReportExporterFactory`, `IPasswordHasher`), tiêm qua **Constructor Injection** tại `presentation/composition_root.py`.
   - Tuyệt đối **không** khởi tạo cứng `Sqlite*Repository` trong `application/` và **không** gọi `sqlite3`/`fastapi`.
   - Phân quyền RBAC (`AuthGuard`) thực thi trực tiếp đầu mỗi hàm Service.
3. **`infrastructure/` (CSDL SQLite 3NF & Xuất tệp):**
   - **100% Parameterized SQL** (`?`), bật `PRAGMA foreign_keys = ON;`.
   - Mọi giao dịch ghi đa bảng chạy bên trong `with self._uow:` (`SqliteUnitOfWork`: `BEGIN IMMEDIATE` → `COMMIT` / `ROLLBACK`).
   - Toàn bộ cấu hình (đường dẫn DB, host/port, số vòng PBKDF2, ngưỡng duyệt, tiền cọc) đọc từ `config/appsettings.json` (kèm `config/appsettings.sample.json`), không hard-code.
4. **`presentation/` & `frontend/` (Giao diện & REST Adapter mỏng):**
   - Adapter chỉ parse/validate kiểu đầu vào (`_parse_int`, `_parse_float`), chuyển đổi `BaduException` → HTTP status đa hình (`exc.http_status`: `400`, `403`, `404`, `409`, `500`), không chứa logic nghiệp vụ hay SQL.
   - Validation **2 lớp**: Lớp 1 trên trình duyệt (`index.html`/`api_client.js`) báo lỗi cạnh ô nhập liệu (`aria-invalid="true"`) + Lớp 2 tại `domain/` & `application/` ném `CustomException`.

---

## 2. Quy ước Đặt tên & Ánh xạ Chuẩn `HuongdanXDHTTTQL`

| Đối tượng trong Python / Web | Quy tắc đặt tên | Ví dụ thực tế | Ánh xạ chuẩn Form `HuongdanXDHTTTQL` |
| :--- | :--- | :--- | :--- |
| **Module / File `.py`** | `snake_case` | `leasing_service.py`, `entities_billing.py` | Phân tách rõ TV1, TV2, Vận hành |
| **Class / Enum / Interface** | `PascalCase` (`I` cho Interface ABC) | `Lease`, `ILeaseRepository`, `LeaseStatus` | Domain Entities & Contracts |
| **Method / Function** | `snake_case` | `settle_and_close_lease()`, `issue_invoice()` | Hành vi nghiệp vụ thay cho logic trong Form |
| **Private attribute** | `_snake_case` | `_items`, `_deposit_held`, `_uow` | Đóng gói bất biến |
| **Hằng số** | `UPPER_SNAKE_CASE` | `MIN_DEPOSIT_MONTHS`, `APPROVAL_THRESHOLD` | Tham số quy tắc |
| **Màn hình Hệ thống / Shell** | Cổng + điều hướng SPA | `#portalBar`, `renderTenant()`, `switchRole()` | Tương ứng `frm000_dang_nhap`, `frm_main_shell` |
| **Màn hình Danh mục** | Quản lý danh mục | `spaces()`, `tenants()`, `services()`, `methods()` | Tương ứng `frm001_dm_gian_hang`, `frm001_dm_khach_thue` |
| **Màn hình Nghiệp vụ (M–D)** | Master–Detail + Sơ đồ SVG | `leases()`, `invoices()`, `payments()`, `support()` | Tương ứng `frm002_nv_hop_dong`, `frm002_nv_hoa_don` |

---

## 3. Quy chuẩn Kiểm thử Tự động (`tests/`)
- Đặt tên rõ theo nhóm: `test_unit_domain_and_patterns.py`, `test_unit_services_mock.py`, `test_integration_sqlite.py`, `test_architecture_audit.py`, `test_api_routes.py`.
- Unit Test viết theo chuẩn **Arrange – Act – Assert (AAA)**, tiêm `Fake*Repository` / `FakeClock` / `FakeUnitOfWork` (`tests/fakes.py`) chạy độc lập hoàn toàn với SQLite.
- Integration Test chạy trên `:memory:` / file SQLite khởi tạo từ `database/schema.sql`, bắt buộc có ca **tiêm lỗi Rollback xuyên phân hệ**, **đối chứng báo cáo tính tay**, **kiểm tra PBKDF2** và **RBAC Service**.
