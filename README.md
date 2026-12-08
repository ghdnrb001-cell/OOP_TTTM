# BaDu Mall Management System (V9.5 — OOP + SQLite 3NF)

Hệ thống Thông tin Quản lý Trung tâm Thương mại **BaDu Mall** được xây dựng theo quy trình 5 bước (Khảo sát → Phân tích → Thiết kế → Cài đặt → Kiểm thử) của học phần **Lập trình hướng đối tượng (MI4090)**.

---

## 1. Kiến trúc & Điểm nổi bật

- **3 Tầng tách biệt chuẩn OOP + DIP:**
  - `src/badu_mall/domain/`: Lõi miền thuần túy (0 import `sqlite3`, 0 import `fastapi`/`uvicorn`), chứa Entities có bất biến (`private` + read-only `tuple`), Enums, `CustomException` hierarchy, Interfaces (`ABC`), và **4 Design Patterns GoF** (`Strategy`, `State`, `Observer`, `Factory Method`).
  - `src/badu_mall/application/`: Tầng BLL (`AuthService`, `LeasingService` [TV1], `BillingService` [TV2], `OperationsService`, `ReportService`) kiểm tra RBAC tại Service layer và quản lý giao dịch ACID qua `IUnitOfWork`.
  - `src/badu_mall/infrastructure/`: Tầng DAL SQLite 3NF (25 bảng, 100% Parameterized SQL `?`, `BEGIN/COMMIT/ROLLBACK`), bộ đọc cấu hình ngoài `config/appsettings.json`, và 3 bộ xuất báo cáo thực (`ExcelReportExporter`, `PdfReportExporter` có font Unicode tiếng Việt, `CsvReportExporter`).
  - `src/badu_mall/presentation/`: Composition Root (`composition_root.py`) tiêm phụ thuộc qua Constructor Injection + Thin FastAPI adapter (`api_app.py`) phục vụ giao diện web `frontend/index.html`.
- **Giao diện 3 cổng liên thông + Sơ đồ mặt bằng SVG 5 tầng:**
  - **Khách tham quan (`public`)**: Danh bạ cửa hàng, sơ đồ 5 tầng × 3 phân khu, ưu đãi, đăng ký sự kiện, đăng ký thuê & phản ánh.
  - **Người thuê (`tenant`)**: Đăng nhập PBKDF2-HMAC-SHA256, theo dõi gian hàng, hợp đồng, hóa đơn, báo chuyển khoản, bảo trì 7 bước, khuyến mãi, gia hạn/trả mặt bằng.
  - **Ban quản lý (`admin`)**: 9 vai trò nội bộ, quản lý mặt bằng trực tiếp trên sơ đồ, duyệt hợp đồng, bàn giao, ghi chỉ số, lập hóa đơn, đối chiếu công nợ, 5 báo cáo thống kê (`BC1`–`BC5`) kèm biểu đồ và xuất `.xlsx` / `.pdf` / `.csv`.

---

## 2. Yêu cầu môi trường & Khởi chạy Clean-Room (≤ 3 phút)

- **Python:** 3.11+ (cùng các thư viện `fastapi`, `uvicorn`, `openpyxl`, `reportlab`)
- **CSDL:** SQLite 3 (tích hợp sẵn trong Python standard library, tự động khởi tạo từ `database/schema.sql` và seed dữ liệu mẫu nếu chưa có file `.db`).

### Cài đặt & Khởi chạy Clean-Room (≤ 3 phút)
```bash
pip install -r requirements.txt
python reset_db.py        # (Tùy chọn) Tái lập CSDL SQLite sạch từ schema.sql + seed
python run.py
```
Sau khi chạy, mở trình duyệt tại: **http://127.0.0.1:8000**

*(Cấu hình DB, cổng, mật khẩu mẫu nằm hoàn toàn tại `config/appsettings.json`, không hard-code đường dẫn. File `database/seed.sql` cũng đã sắp xếp theo thứ tự cha→con, chạy trực tiếp với `PRAGMA foreign_keys = ON` 0 lỗi).*

### Chạy toàn bộ bộ kiểm thử tự động (Unit + Integration + Architecture Audit)
```bash
python run_tests.py
```
Kết quả hiện tại: **43/43 tests PASS** (`15` Unit Domain/Pattern + `11` Unit Service Mock + `10` SQLite Integration + `2` AST Audit + `5` API Routes).

---

## 3. Tài khoản demo (Mật khẩu băm PBKDF2-SHA256 + salt)

Tất cả tài khoản demo sử dụng mật khẩu: `demo123`

| Cổng | Tài khoản (`username` / `tenantId`) | Vai trò |
| :--- | :--- | :--- |
| Ban quản lý | `admin` | Quản trị hệ thống (Admin) |
| Ban quản lý | `director` | Giám đốc BQL (`manager`) |
| Ban quản lý | `leasing` | NV Kinh doanh / cho thuê (`lease`) |
| Ban quản lý | `accountant` | Kế toán (`bill`) |
| Ban quản lý | `service_desk` | CSKH / tiếp nhận (`cskh`) |
| Ban quản lý | `fm_dispatch` | Điều phối kỹ thuật (`fmcoord`) |
| Ban quản lý | `technician` | Kỹ thuật viên (`tech`) |
| Ban quản lý | `fm_supervisor` | Giám sát vận hành (`supervisor`) |
| Ban quản lý | `marketing` | Marketing & sự kiện (`marketing`) |
| Người thuê | `K1` (Mộc Coffee), `K2` (Lumi Fashion), `K3` (Nắng Studio), `KHIST8` (Hoa Ban) | Đối tác thuê |

---

## 4. Cấu trúc thư mục & Phân công 2 phân hệ (TV1 – TV2)

```text
├── config/
│   ├── appsettings.json              # Cấu hình ngoài (DB, Host/Port, PBKDF2)
│   └── appsettings.sample.json       # Mẫu cấu hình chuẩn
├── database/
│   ├── schema.sql                    # Lược đồ CSDL 3NF (25 bảng, PK/FK/CHECK/Index)
│   └── seed.sql                      # Script dữ liệu mẫu (> 2.000 dòng SQL INSERT, 3 kỳ)
├── docs/
│   ├── 01_KhaoSat_4W1H_BieuMau.md
│   ├── 02_PhanTich_BFD_ERD_DFD_UseCase.md
│   ├── 03_ThietKe_CSDL_UML_Sequence_State_Package.md
│   └── 04_KiemThu_MaTranTruyVet_DapAnTinhTay.md
├── frontend/
│   ├── index.html                    # Giao diện BaDu Mall V9.5 (3 cổng + SVG 5 tầng)
│   └── api_client.js                 # REST API Client kết nối Backend OOP
├── slides/
│   └── BaDuMall_ThuyetTrinh.html     # Slide thuyết trình tương tác 16:9
├── src/badu_mall/
│   ├── domain/                       # Entities, Interfaces (ABC), Enums, CustomException, 4 GoF Patterns
│   ├── application/                  # BLL Services (TV1, TV2, Ops, Reports), AuthGuard, DTO
│   ├── infrastructure/               # SQLite Repositories, UnitOfWork, SeedLoader, Exporters
│   └── presentation/                 # Composition Root (DI) & FastAPI Adapter
├── tests/                            # 35 Unit, Integration & Architecture Audit Tests
├── run.py                            # Khởi chạy 1-click
└── run_tests.py                      # Chạy toàn bộ test 1-click
```

- **Phân hệ TV1 (Khai thác Mặt bằng, Sơ đồ 5 tầng & Hợp đồng):** `Space`, `MapUnit`, `Tenant`, `Lease`, `LeaseItem`, `LeaseRequest`, `RenewalRequest`, `PricingStrategyRegistry`, `LeaseStateFactory`, `LeasingService`, `SqliteSpaceRepository`, `SqliteTenantRepository`, `SqliteLeaseRepository`.
- **Phân hệ TV2 (Dịch vụ, Chỉ số, Hóa đơn, Công nợ & Báo cáo tài chính):** `ServiceRateConfig`, `PaymentMethod`, `MeterReading`, `Invoice`, `InvoiceLine`, `Receipt`, `ReceiptAllocation`, `PaymentClaim`, `TieredElectricRateStrategy`, `BillingService`, `ReportService`, `ReportExporterFactory`, `SqliteMeterRepository`, `SqliteBillingRepository`.
- **Cầu nối liên phân hệ qua Interface & Observer:** `IBillingRepository` ↔ `LeasingService`, `ILeaseRepository` ↔ `BillingService`, `DomainEventBus` + `INotificationObserver`, `ReportService` tổng hợp cả TV1 & TV2.

---

## 5. Tự kê khai Khối lượng theo Phiếu đánh giá MI4090

- **BFD cấp 2:** `6` nhánh (`3` chung: `F1.1, F1.2, F1.6` + `3` riêng: `F1.3 [TV1], F1.4 [TV2], F1.5 [Vận hành]`)
- **UC cốt lõi:** `10` UC (`3` luồng liên phân hệ `TV1 ↔ TV2`: `UC05`, `UC08`, `UC10`)
- **Form nghiệp vụ / Màn hình:** `15+` màn hình (gồm `≥4` nghiệp vụ Master–Detail thực chất: Hợp đồng nhiều gian, Hóa đơn tháng, Phiếu thu đa hóa đơn, Bảo trì 7 bước + Sơ đồ 5 tầng SVG)
- **Báo cáo:** `5` báo cáo (`BC1–BC5`) có biểu đồ tương tác + xuất `.xlsx` / `.pdf` (Arial Unicode) / `.csv` đủ tiêu đề, ngày xuất, tổng cộng
- **CSDL 3NF:** `25` bảng (`4` bảng liên kết `n–n` / chi tiết lịch sử; bảng danh mục đơn thuần chỉ chiếm `1/25 = 4%`)
- **Quy tắc nghiệp vụ:** `8` quy tắc phi tầm thường (`QT01–QT08`) + `9` vai trò RBAC nội bộ + Cổng Người thuê
- **GoF Patterns:** `4` mẫu thuộc `2` nhóm (`Strategy`, `State`, `Observer`, `Factory Method`)
- **Seed Data:** `2.094` lệnh SQL `INSERT` (`165` gian, `123` khách, `122` hợp đồng, `125` hóa đơn, `99` phiếu thu trải `3` kỳ `09–11/2026`)
- **Kiểm thử tự động:** `43/43 PASS` (`26` Unit Mock/Domain + `10` SQLite Integration gồm `2` ca Rollback xuyên phân hệ + `2` AST Audit + `5` API gồm Validation 400 & 15 bản xuất báo cáo)
