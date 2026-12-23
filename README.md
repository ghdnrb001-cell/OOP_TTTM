# BaDu Mall Management System (V9.5 — OOP 4 Tầng + SQLite 3NF + Web UI)

> **Bài tập lớn môn Lập trình Hướng đối tượng (MI4090 — ĐHBK Hà Nội)**  
> **Đề tài:** Hệ thống Quản lý Trung tâm Thương mại (TTTM) tích hợp **3 cổng tương tác** (*Khách tham quan – Người thuê – Ban quản lý 9 vai trò*), **Sơ đồ mặt bằng 5 tầng SVG**, **CSDL SQLite 3NF (25 bảng)** và **Backend Python OOP 4 tầng chuẩn DIP/SOLID**.

> 🎬 **Video Demo End-to-End (4 phút 12 giây):** [Xem video demo BaDu Mall](docs/BaDuMall_Demo.mp4)

---

## 1. Điểm nổi bật về Kiến trúc & OOP

- **Kiến trúc 4 tầng chuẩn Dependency Inversion (DIP) & MVC Web:**
  - `src/badu_mall/domain/`: **24 lớp Entity/Value Object có hành vi** (`Space`, `MapUnit`, `Tenant`, `Lease`, `LeaseItem`, `LeaseRequest`, `RenewalRequest`, `Invoice`, `InvoiceLine`, `Receipt`, `ReceiptAllocation`, `PaymentClaim`, `MeterReading`, `MaintenanceTicket`, `Promotion`, `MallEvent`,...) + `11 Enum` + `CustomException` đa hình HTTP status + `Interfaces (ABC)` + **5 mẫu GoF thuộc đủ 3 nhóm** (`Factory Method` [Creational], `Decorator` [Structural], `Strategy`, `State`, `Observer` [Behavioral]). **0 phụ thuộc SQL hay Web Framework.**
  - `src/badu_mall/application/`: Tầng BLL (`AuthService`, `LeasingService`, `BillingService`, `OperationsService`, `ReportService`), `AuthGuard` phân quyền RBAC trực tiếp tại Service, băm mật khẩu **`PBKDF2-HMAC-SHA256 + salt`** (`120.000` vòng).
  - `src/badu_mall/infrastructure/`: CSDL **SQLite 3NF (25 bảng)** với **100% Parameterized SQL**, `SqliteUnitOfWork` bọc giao dịch ACID (`BEGIN IMMEDIATE / COMMIT / ROLLBACK`), bộ xuất báo cáo đa định dạng (`Excel .xlsx`, `PDF .pdf` font Unicode tiếng Việt không vỡ chữ, `CSV`), và cấu hình ngoài tại [config/appsettings.json](config/appsettings.json).
  - `src/badu_mall/presentation/` + `frontend/`: FastAPI Adapter mỏng + Giao diện Web V9.5 (`index.html`, `api_client.js`) giữ trọn trải nghiệm tương tác bản đồ 5 tầng SVG và đồng bộ trực tiếp mọi thao tác xuống SQLite.

---

## 2. Cài đặt & Chạy Clean-Room (≤ 3 phút)

### Yêu cầu môi trường
- **Python 3.11+** (khuyên dùng `3.11`–`3.13`)
- Cài đặt thư viện từ gốc thư mục dự án:
```bash
pip install -r requirements.txt
```

### Khởi chạy ứng dụng (1-click trên Windows hoặc dòng lệnh Clean-Room)
- **Trên Windows (1-click):** nháy đúp [run_app.bat](run_app.bat) (tự kiểm tra/cài thư viện từ `requirements.txt`, khởi chạy backend và mở trình duyệt).
- **Qua dòng lệnh (đa nền tảng):**
```bash
python run.py
```
Truy cập trình duyệt tại: **`http://127.0.0.1:8000`**

### Đóng gói Clean-Room để bàn giao / nộp bài
```bash
python package_release.py
```
Tạo gói `dist/BaDuMall_V9.5_CleanRoom.zip` sạch (tự loại bỏ `.git`, `.vs`, `obj/`, `__pycache__/`, `*.db`).

### Khôi phục CSDL sạch từ `schema.sql` & `seed.sql` (tuỳ chọn)
```bash
python reset_db.py
```

### Chạy toàn bộ bộ kiểm thử tự động (Unit + Integration + Architecture Audit + API)
```bash
python run_tests.py
```
Kết quả hiện tại: **47/47 tests PASS** (`17` Unit Domain/Pattern + `11` Unit Service Mock + `10` SQLite Integration + `4` AST/Clean-Room Audit + `5` API Routes).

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
│   ├── appsettings.json                                # Cấu hình ngoài (DB, Host/Port, PBKDF2)
│   └── appsettings.sample.json                         # Mẫu cấu hình chuẩn
├── database/
│   ├── schema.sql                                      # Lược đồ CSDL 3NF (25 bảng, PK/FK/CHECK/Index)
│   └── seed.sql                                        # Script dữ liệu mẫu (2.346 dòng SQL INSERT phủ đủ 25/25 bảng, 3 kỳ)
├── docs/
│   ├── 01_KhaoSat_4W1H_BieuMau.md                      # Khảo sát 4W+1H, Biểu mẫu & Nhu cầu doanh nghiệp
│   ├── 02_PhanTich_BFD_ERD_DFD_UseCase.md              # BFD 6 nhánh, 10 UC, ERD 3 n–n & Quy tắc
│   ├── 03_ThietKe_CSDL_UML_Sequence_State_Package.md   # Kiến trúc 4 tầng, CSDL 25 bảng, UML, Sequence, GoF
│   ├── 04_KiemThu_MaTranTruyVet_DapAnTinhTay.md        # Ma trận truy vết 43 ca & Đáp án tính tay đối chứng
│   ├── 05_KichBan_VanDap_LiveOCP_Debug.md              # Bộ trả lời B→A, Δ, W, Live OCP & Breakpoint Debug
│   ├── 06_KichBan_QuayVideo_Demo_3_5p.md               # Kịch bản quay Video Demo 3–5 phút chi tiết từng cảnh
│   ├── CodingConventions.md                            # Quy chuẩn OOP 4 tầng & ánh xạ Form HuongdanXDHTTTQL
│   ├── ERD_Chen_BaDuMall.svg / .html                   # Sơ đồ Thực thể – Liên kết chuẩn mô hình Chen
│   └── BaoCao_KhaoSat_PhanTich_ThietKe_BaDuMall_V95.html / .pdf  # Báo cáo tổng hợp chuẩn nộp
├── frontend/
│   ├── index.html                                      # Giao diện BaDu Mall V9.5 (3 cổng + SVG 5 tầng)
│   └── api_client.js                                   # REST API Client kết nối Backend OOP
├── slides/
│   └── BaDuMall_ThuyetTrinh.pdf                        # Slide thuyết trình 16:9
├── src/badu_mall/
│   ├── domain/                                         # Entities, Interfaces (ABC), Enums, CustomException, 4 GoF Patterns
│   ├── application/                                    # BLL Services (TV1, TV2, Ops, Reports), AuthGuard, DTO
│   ├── infrastructure/                                 # SQLite Repositories, UnitOfWork, SeedLoader, Exporters
│   └── presentation/                                   # Composition Root (DI) & FastAPI Adapter
├── tests/                                              # 43 Unit, Integration, API & AST Architecture Audit Tests
├── package_release.py                                  # Đóng gói gói Clean-Room ZIP sạch không rác build
├── requirements.txt
├── reset_db.py                                         # Khởi tạo lại DB sạch từ schema.sql & seed.sql
├── run.py                                              # Khởi chạy server
├── run_app.bat                                         # Khởi chạy 1-click trên Windows + mở trình duyệt
└── run_tests.py                                        # Chạy toàn bộ test 1-click
```

- **Phân hệ TV1 (Khai thác Mặt bằng, Sơ đồ 5 tầng & Hợp đồng):** `Space`, `MapUnit`, `Tenant`, `Lease`, `LeaseItem`, `LeaseRequest`, `RenewalRequest`, `PricingStrategyRegistry`, `LeaseStateFactory`, `LeasingService`, `SqliteSpaceRepository`, `SqliteTenantRepository`, `SqliteLeaseRepository`.
- **Phân hệ TV2 (Dịch vụ, Chỉ số, Hóa đơn, Công nợ & Báo cáo tài chính):** `ServiceRateConfig`, `PaymentMethod`, `MeterReading`, `Invoice`, `InvoiceLine`, `Receipt`, `ReceiptAllocation`, `PaymentClaim`, `TieredElectricRateStrategy`, `BillingService`, `ReportService`, `ReportExporterFactory`, `SqliteMeterRepository`, `SqliteBillingRepository`.
- **Cầu nối liên phân hệ qua Interface & Observer:** `IBillingRepository` ↔ `LeasingService`, `ILeaseRepository` ↔ `BillingService`, `DomainEventBus` + `INotificationObserver`, `ReportService` tổng hợp cả TV1 & TV2.

---

## 5. Tự kê khai Khối lượng & Bảng Minh chứng theo Phiếu đánh giá MI4090

- **BFD cấp 2:** `6` nhánh (`3` chung: `F1.1, F1.2, F1.6` + `3` riêng: `F1.3 [TV1], F1.4 [TV2], F1.5 [Vận hành]`)
- **UC cốt lõi:** `10` UC (`3` luồng liên phân hệ `TV1 ↔ TV2`: `UC05`, `UC08`, `UC10`)
- **Form nghiệp vụ / Màn hình:** `15+` màn hình (gồm `≥4` nghiệp vụ Master–Detail thực chất: Hợp đồng nhiều gian, Hóa đơn tháng, Phiếu thu đa hóa đơn, Bảo trì 7 bước + Sơ đồ 5 tầng SVG)
- **Báo cáo:** `5` báo cáo (`BC1–BC5`) có biểu đồ tương tác + xuất `.xlsx` / `.pdf` (Arial Unicode) / `.csv` đủ tiêu đề, ngày xuất, tổng cộng
- **CSDL 3NF:** `25` bảng (`4` bảng liên kết `n–n` / chi tiết lịch sử; bảng danh mục đơn thuần chỉ chiếm `1/25 = 4%`)
- **Entity / Lớp thực chất (theo Khóa 1):** `24` Entity/VO có hành vi + `17` lớp GoF/Service/DAL (`> 40` lớp thực chất, loại bỏ hoàn toàn file rỗng/DTO/Enum)
- **Quy tắc nghiệp vụ:** `8` quy tắc phi tầm thường (`QT01–QT08`) + `9` vai trò RBAC nội bộ + Cổng Người thuê
- **GoF Patterns:** `5` mẫu thuộc đủ `3` nhóm (`Factory Method` [Creational], `Decorator` [Structural], `Strategy`, `State`, `Observer` [Behavioral])
- **Seed Data:** `2.346` lệnh SQL `INSERT` phủ đủ **`25/25` bảng (0 bảng rỗng)** (`165` gian, `123` khách, `128` hợp đồng đủ 8 trạng thái, `125` hóa đơn, `104` phiếu thu gồm 5 hoàn tác, `18` phiếu bảo trì, `35` đăng ký sự kiện, `20` phản ánh trải `3` kỳ `09–11/2026`)
- **Kiểm thử tự động:** `47/47 PASS` (`28` Unit Mock/Domain gồm Cross-Module LSP TV1↔TV2 & Decorator + `10` SQLite Integration gồm `2` ca Rollback xuyên phân hệ + `4` AST/Clean-Room Audit + `5` API gồm Validation 400 & 15 bản xuất báo cáo)
