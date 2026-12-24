# Bước III — Thiết kế Chi tiết (CSDL 3NF, UML, Package 3-Layer, Sequence/State & GoF Patterns)

*(Đối chiếu 1–1 không lệch Code ↔ Diagram theo Rubric MI4090 Mục 4.1–4.6)*

---

## 1. Kiến trúc Phân tầng (Package Diagram 4 tầng chuẩn DIP)

```mermaid
flowchart LR
    UI["frontend/index.html + api_client.js"] --> PRES["presentation (FastAPI + Composition Root)"]
    PRES --> APP["application (BLL Services + AuthGuard + DTO)"]
    PRES --> INFRA["infrastructure (SQLite DAL + UnitOfWork + Exporters + Config)"]
    APP --> DOM["domain (Entities + Enums + Exceptions + Interfaces + GoF Patterns)"]
    INFRA --> DOM
```

- **Chiều phụ thuộc (DIP):** `Domain` nằm ở trung tâm, **không import** `sqlite3`, `fastapi`, `openpyxl`, `reportlab`, `application`, hay `infrastructure`. `Application` chỉ phụ thuộc `Domain` (thông qua `ISpaceRepository`, `ILeaseRepository`, `IBillingRepository`, `IUnitOfWork`, `IClock`, `INotificationSubject`).
- **Kiểm chứng tự động:** `tests/test_architecture_audit.py` phân tích AST toàn bộ file `.py` trong `domain/` và `application/` để đảm bảo **0 vi phạm import** và **0 phụ thuộc vòng**.

---

## 2. Thiết kế Cơ sở dữ liệu 3NF (25 bảng — `database/schema.sql`)

| Nhóm | Bảng | Khóa chính (PK) | Khóa ngoại (FK) & Ràng buộc chính |
| :--- | :--- | :--- | :--- |
| **Hệ thống** | `users` | `id` | `UNIQUE(username)`, `FK(tenant_id) → tenants`, `password_hash`, `salt` (PBKDF2), `CHECK(role IN ...)` |
| **Hệ thống** | `audit_logs` | `id` (AI) | `created_at`, `role_name`, `message` |
| **TV1** | `tenants` | `id` | `UNIQUE(tax_code)`, `inactive IN (0,1)` |
| **TV1** | `spaces` | `id` | `CHECK(floor BETWEEN 1 AND 5)`, `CHECK(zone IN ('A','B','C'))`, `CHECK(area > 0)`, `UNIQUE(map_key)` |
| **TV1** | `map_units` | `unit_key` | `FK(space_id) → spaces`, `UNIQUE(space_id)` |
| **TV1** | `leases` | `id` | `FK(tenant_id) → tenants`, `CHECK(start_date <= end_date)`, `CHECK(status IN ...)` |
| **TV1 (n–n)** | `lease_items` | `(lease_id, space_id)` | `FK(lease_id) → leases ON DELETE CASCADE`, `FK(space_id) → spaces` |
| **TV1** | `lease_requests` | `id` | `FK(space_id) → spaces`, `FK(lease_id) → leases` |
| **TV1** | `renewal_requests` | `id` | `FK(lease_id) → leases`, `FK(tenant_id) → tenants` |
| **TV2** | `service_rates` | `id` (`=1`) | `CHECK(tax_rate BETWEEN 0 AND 1)` |
| **TV2 (Lookup)** | `payment_methods` | `name` | `active IN (0,1)` *(Bảng danh mục duy nhất: 1/25 = 4% << 40%)* |
| **TV2 (Nối TV1)** | `meter_readings` | `id` | `FK(lease_id) → leases`, `FK(space_id) → spaces`, `CHECK(e1 >= e0 AND w1 >= w0)` |
| **TV2 (Nối TV1)** | `invoices` | `id` | `FK(lease_id) → leases`, `FK(space_id) → spaces`, `FK(tenant_id) → tenants`, `CHECK(due_date >= issued_date)` |
| **TV2 (M-D)** | `invoice_lines` | `(invoice_id, line_no)` | `FK(invoice_id) → invoices ON DELETE CASCADE` |
| **TV2** | `receipts` | `id` | `FK(tenant_id) → tenants`, `FK(method_name) → payment_methods` |
| **TV2 (n–n)** | `receipt_allocations` | `(receipt_id, invoice_id)` | `FK(receipt_id) → receipts ON DELETE CASCADE`, `FK(invoice_id) → invoices`, `CHECK(amount > 0)` |
| **TV2 (Nối TV1)** | `payment_claims` | `id` | `FK(tenant_id) → tenants`, `FK(invoice_id) → invoices`, `FK(receipt_id) → receipts` |
| **Vận hành** | `maintenance_tickets`, `ticket_history`, `promotions`, `mall_events`, `event_registrations`, `visitor_feedback`, `mall_notices`, `inbox_notifications` | Tương ứng | Đủ PK/FK/CHECK và `UNIQUE(event_id, email)` |

---

## 3. Sơ đồ Lớp UML (≥ 20 lớp thực chất & Đủ 6 quan hệ UML)

```mermaid
classDiagram
    class IPricingStrategy {
        <<interface>>
        +code() str
        +validate_term(start, end)
        +compute_monthly_rent(space) int
    }
    class StandardPricingStrategy
    class EarlyBirdPricingStrategy
    class LongTermPricingStrategy
    IPricingStrategy <|.. StandardPricingStrategy : Realization
    IPricingStrategy <|.. EarlyBirdPricingStrategy : Realization
    IPricingStrategy <|.. LongTermPricingStrategy : Realization

    class CommercialSubmission {
        <<abstract>>
        #_id: str
        #_status: str
        +can_withdraw()* bool
        +withdraw(reason)*
    }
    class LeaseRequest {
        -_space: str
        +can_withdraw() bool
        +decide(decision, reply)
    }
    class RenewalRequest {
        -_lease: str
        +can_withdraw() bool
        +process(status, reply)
    }
    class PaymentClaim {
        -_invoice: str
        -_amount: int
        +can_withdraw() bool
        +withdraw(reason)
    }
    CommercialSubmission <|-- LeaseRequest : Generalization
    CommercialSubmission <|-- RenewalRequest : Generalization
    CommercialSubmission <|-- PaymentClaim : Generalization (Cross-Module LSP TV2->TV1)

    class Lease {
        -_id: str
        -_tenant: str
        -_items: list~LeaseItem~
        +items() tuple~LeaseItem~
        +monthly_rent() int
        +handover_open(date)
        +settle_and_close(date) int
    }
    class LeaseItem {
        -_space: str
        -_area: float
        -_rent: int
    }
    class Tenant {
        -_id: str
        -_tax: str
    }
    class Space {
        -_id: str
        -_floor: int
        -_rate: int
    }
    Lease *-- LeaseItem : Composition
    Tenant "1" o-- "0..*" Lease : Aggregation
    LeaseItem --> Space : Association

    class Invoice {
        -_id: str
        -_lines: list~InvoiceLine~
        +subtotal() int
        +total_amount() int
        +cancel(paid, reason)
    }
    class InvoiceLine
    class Receipt {
        -_allocations: list~ReceiptAllocation~
        +reverse(reason, at)
    }
    class ReceiptAllocation
    Invoice *-- InvoiceLine : Composition
    Receipt *-- ReceiptAllocation : Composition
    ReceiptAllocation --> Invoice : Association

    class LeasingService {
        -_lease_repo: ILeaseRepository
        -_billing_repo: ISettlementRepository
        -_pricing: IPricingStrategyRegistry
        +save_draft_lease(...)
        +settle_and_close_lease(...)
    }
    class BillingService {
        +issue_invoice(...)
        +create_receipt(...)
    }
    class DebtCalculator
    class ServiceRateService
    class MeterService
    class InvoiceService
    class ReceiptService
    class PaymentClaimService
    class ReportService
    class IServiceRateRepository {
        <<interface>>
    }
    class IPaymentMethodRepository {
        <<interface>>
    }
    class IInvoiceRepository {
        <<interface>>
    }
    class IReceiptRepository {
        <<interface>>
    }
    class IPaymentClaimRepository {
        <<interface>>
    }
    class IInvoiceReceiptRepository {
        <<interface>>
    }
    class ISettlementRepository {
        <<interface>>
    }
    class IBillingRepository {
        <<interface>>
    }
    class SqliteBillingRepository
    class TieredElectricRateStrategy
    class FlatElectricRateStrategy
    BillingService *-- DebtCalculator
    BillingService *-- ServiceRateService
    BillingService *-- MeterService
    BillingService *-- InvoiceService
    BillingService *-- ReceiptService
    BillingService *-- PaymentClaimService
    ServiceRateService ..> IServiceRateRepository
    ServiceRateService ..> IPaymentMethodRepository
    InvoiceService ..> IInvoiceRepository
    ReceiptService ..> IReceiptRepository
    PaymentClaimService ..> IPaymentClaimRepository
    DebtCalculator ..> IReceiptRepository
    ReportService ..> IInvoiceReceiptRepository
    IInvoiceRepository <|-- IInvoiceReceiptRepository
    IReceiptRepository <|-- IInvoiceReceiptRepository
    IInvoiceReceiptRepository <|-- ISettlementRepository
    IPaymentClaimRepository <|-- ISettlementRepository
    IServiceRateRepository <|-- IBillingRepository
    IPaymentMethodRepository <|-- IBillingRepository
    ISettlementRepository <|-- IBillingRepository
    IBillingRepository <|.. SqliteBillingRepository
    IUtilityRateStrategy <|.. TieredElectricRateStrategy
    IUtilityRateStrategy <|.. FlatElectricRateStrategy
    InvoiceService ..> IUtilityRateStrategy
    class IReportExporter {
        <<interface>>
        +content_type() str
        +file_extension() str
        +export(title, headers, rows, metadata) bytes
    }
    class AuditedReportExporterDecorator {
        -_wrapped: IReportExporter
        -_event_bus: INotificationSubject
        +export(...) bytes
    }
    IReportExporter <|.. AuditedReportExporterDecorator : Realization
    AuditedReportExporterDecorator o-- IReportExporter : Decorator wraps Component
    LeasingService ..> IPricingStrategy : Dependency
    LeasingService ..> ILeaseState : Dependency
```

Sơ đồ lớp tổng quan gồm **40 kiểu lớp/interface**, kể cả 2 interface được biểu diễn bằng quan hệ. Đối chiếu AST Python cho thấy 40/40 tên đều có đúng một khai báo lớp trong mã nguồn. Đây là sơ đồ lớp nghiệp vụ trọng tâm, không phải toàn bộ 125 khai báo lớp Python.

| File trong `src/badu_mall/` | Lớp/interface trong UML |
|---|---|
| `application/billing_components.py` | `DebtCalculator`, `ServiceRateService`, `MeterService`, `InvoiceService`, `ReceiptService`, `PaymentClaimService` |
| `application/billing_service.py` | `BillingService` |
| `application/leasing_service.py` | `LeasingService` |
| `application/report_service.py` | `ReportService` |
| `domain/entities_billing.py` | `PaymentClaim`, `Invoice`, `InvoiceLine`, `Receipt`, `ReceiptAllocation` |
| `domain/entities_leasing.py` | `CommercialSubmission`, `LeaseRequest`, `RenewalRequest`, `Lease`, `LeaseItem`, `Tenant`, `Space` |
| `domain/interfaces.py` | `IPricingStrategy`, `IServiceRateRepository`, `IPaymentMethodRepository`, `IInvoiceRepository`, `IReceiptRepository`, `IPaymentClaimRepository`, `IInvoiceReceiptRepository`, `ISettlementRepository`, `IBillingRepository`, `IReportExporter`, `IUtilityRateStrategy` |
| `domain/patterns/lease_state.py` | `ILeaseState` |
| `domain/patterns/pricing_strategy.py` | `StandardPricingStrategy`, `EarlyBirdPricingStrategy`, `LongTermPricingStrategy`, `TieredElectricRateStrategy`, `FlatElectricRateStrategy` |
| `domain/patterns/report_exporter_decorator.py` | `AuditedReportExporterDecorator` |
| `infrastructure/repositories_billing.py` | `SqliteBillingRepository` |

### Kiểm toán 6 quan hệ UML ↔ Code
1. **Generalization (Kế thừa — gồm Cross-Module LSP):** `CommercialSubmission <|-- LeaseRequest / RenewalRequest` (`entities_leasing.py` — TV1) và `CommercialSubmission <|-- PaymentClaim` (`entities_billing.py` — TV2); `BaduException <|-- DomainException <|-- ValidationException / StateTransitionException / ConflictException` (`exceptions.py`).
2. **Realization (Hiện thực Interface):** `StandardPricingStrategy`, `EarlyBirdPricingStrategy` thực thi `IPricingStrategy`; `SqliteLeaseRepository` thực thi `ILeaseRepository`; `ExcelReportExporter` và `AuditedReportExporterDecorator` thực thi `IReportExporter`.
3. **Composition (Hợp thành — xóa cha xóa con):** `Lease *-- LeaseItem` (`ON DELETE CASCADE` ở `lease_items`), `Invoice *-- InvoiceLine` (`ON DELETE CASCADE`), `Receipt *-- ReceiptAllocation` (`ON DELETE CASCADE`), `MaintenanceTicket *-- TicketHistoryEntry`.
4. **Aggregation (Tập hợp):** `Tenant o-- Lease`, `DomainEventBus o-- INotificationObserver`, `AuditedReportExporterDecorator o-- IReportExporter` (Component được bọc tồn tại độc lập với Decorator).
5. **Association (Liên kết):** `LeaseItem -> Space`, `ReceiptAllocation -> Invoice`, `MapUnit -> Space`.
6. **Dependency (Phụ thuộc):** `LeasingService ..> IPricingStrategy / ILeaseState`, `ReportService ..> IReportExporterFactory`.

---

## 4. Sơ đồ Hành vi Động (Sequence & State Machine có Guard)

### A. State Machine — Vòng đời Hợp đồng (`LeaseStateFactory`)
```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> PendingApproval : submit [value > 500M & role in admin,lease]
    Draft --> Signed : sign [value <= 500M & !overlap]
    PendingApproval --> Approved : approve [role in admin,manager]
    PendingApproval --> Draft : return_to_draft [role in admin,manager]
    Approved --> Signed : sign [role in admin,lease & !overlap]
    Signed --> Active : handover_open [deposit >= 3*rent]
    Active --> Closing : handover_close [readings ok]
    Closing --> Closed : settle [debt == 0 & all_months_billed & role in admin,manager]
    Draft --> Cancelled : cancel [deposit == 0]
    Signed --> Cancelled : cancel [deposit == 0]
```

### B. Sequence Diagram — Thu tiền đa hóa đơn & ACID Rollback (`BillingService.create_receipt`)
```mermaid
sequenceDiagram
    actor KếToán
    participant API as api_app.create_receipt
    participant BLL as BillingService
    participant Guard as AuthGuard
    participant UoW as SqliteUnitOfWork
    participant Repo as SqliteBillingRepository

    KếToán->>API: POST /api/receipts (token, alloc[])
    API->>BLL: create_receipt(actor, tenant, method, allocs)
    BLL->>Guard: require_staff_module(actor, "payments")
    BLL->>UoW: __enter__() [BEGIN IMMEDIATE]
    loop Từng hóa đơn phân bổ
        BLL->>Repo: get_invoice(inv_id)
        alt amt <= 0 hoặc amt > debt hoặc locked
            BLL-->>API: raise ValidationException -> UoW.rollback()
        end
    end
    BLL->>Repo: save_receipt(receipt)
    loop Cập nhật trạng thái từng hóa đơn
        BLL->>Repo: save_invoice(inv)
    end
    alt Lỗi giữa chừng (Fault Injection)
        UoW->>UoW: __exit__() -> ROLLBACK
    else Thành công
        BLL->>UoW: commit() -> COMMIT
    end
```

### C. Sequence Diagram — Quyết toán Liên phân hệ TV1 ↔ TV2 (`LeasingService.settle_and_close_lease`)
```mermaid
sequenceDiagram
    actor GiámĐốc
    participant BLL1 as LeasingService [TV1]
    participant Repo2 as IBillingRepository [TV2]
    participant RepoM as IMeterRepository [TV2]
    participant UoW as SqliteUnitOfWork

    GiámĐốc->>BLL1: settle_and_close_lease(actor, lease_id)
    BLL1->>UoW: BEGIN IMMEDIATE
    BLL1->>Repo2: list_invoices() + list_receipts() + list_claims()
    BLL1->>RepoM: list_readings()
    alt Thiếu hóa đơn tháng OR còn công nợ > 0 OR thiếu chỉ số CLOSE
        BLL1-->>GiámĐốc: raise ConflictException -> ROLLBACK
    else Đủ điều kiện
        BLL1->>BLL1: lease.settle_and_close() [refund = deposit, deposit = 0]
        loop Khóa hóa đơn kỳ thuê
            BLL1->>Repo2: save_invoice(inv.lock())
        end
        BLL1->>UoW: COMMIT
    end
```

### D. Sequence Diagram — Xuất Báo cáo Liên phân hệ qua Factory Method + Decorator + Observer (`ReportService.export_report`)
```mermaid
sequenceDiagram
    actor QuảnLý
    participant BLL as ReportService
    participant Guard as AuthGuard
    participant Fac as ReportExporterFactory
    participant Dec as AuditedReportExporterDecorator
    participant Exp as Excel/Pdf/CsvExporter
    participant Bus as DomainEventBus

    QuảnLý->>BLL: export_report(actor, "BC5", "xlsx", ...)
    BLL->>Guard: require_staff_module(actor, "reports")
    BLL->>BLL: generate() [Tổng hợp TV1 Spaces/Leases + TV2 Invoices/Receipts]
    BLL->>Fac: create("xlsx")
    Fac-->>BLL: AuditedReportExporterDecorator(ExcelReportExporter)
    BLL->>Dec: export(title, headers, rows, metadata)
    Dec->>Exp: export(title, headers, rows, metadata)
    Exp-->>Dec: bytes (.xlsx có Tiêu đề, Ngày xuất, Tổng cộng)
    Dec->>Bus: notify(DomainEvent("REPORT_EXPORTED", ...))
    Dec-->>BLL: bytes
```

---

## 5. Tổng hợp 5 Mẫu Design Pattern GoF (Đủ 3 Nhóm) & Điểm mở rộng Live OCP

| Nhóm GoF | Mẫu Pattern | Các Role trong Code | Code Smell giải quyết | Điểm mở rộng Live OCP (0 sửa lớp cũ) |
| :--- | :--- | :--- | :--- | :--- |
| **Creational** | **Factory Method** | `ReportExporterFactory` (`report_exporter_factory.py`), Product: `IReportExporter` (`Excel`, `Pdf`, `Csv`) | Tránh phụ thuộc trực tiếp `openpyxl`/`reportlab` trong `ReportService`. | Tạo `HtmlReportExporter(IReportExporter)` + `exporter_factory.register("html", ...)` trong `composition_root.py`. |
| **Structural** | **Decorator** | `AuditedReportExporterDecorator` (`report_exporter_decorator.py`) bọc `IReportExporter` và phát sự kiện tới `INotificationSubject` | Tránh nhét logic ghi nhật ký kiểm toán lặp lại vào từng lớp `Excel`/`Pdf`/`CsvReportExporter` (giữ SRP & OCP). | Bọc thêm `WatermarkPdfDecorator(IReportExporter)` hoặc `CompressionDecorator(IReportExporter)` tại `composition_root.py` mà không sửa `ReportService` hay Exporter gốc. |
| **Behavioral** | **Strategy** | `IPricingStrategy` (`pricing_strategy.py`), `Standard/EarlyBird/LongTermPricingStrategy`, Context: `LeasingService`; `IUtilityRateStrategy` (`TieredElectricRateStrategy`) | Tránh `if/elif` tính chiết khấu & kiểm tra điều kiện thời hạn rải rác trong Service. | Tạo lớp `Holiday20PricingStrategy(IPricingStrategy)` + gọi `registry.register("holiday20", lambda _=None: Holiday20PricingStrategy())` tại `composition_root.py`. |
| **Behavioral** | **State** | `ILeaseState` (`lease_state.py`), `DraftState..CancelledState`, Context: `Lease` | Tránh `switch/if` khổng lồ kiểm tra chuyển trạng thái và phân quyền duyệt/ký. | Thêm ConcreteState mới hoặc mở rộng Guard transition mà không sửa nhánh trạng thái khác. |
| **Behavioral** | **Observer** | `INotificationSubject` (`DomainEventBus`), `INotificationObserver` (`AuditLogObserver`, `SpyNotificationObserver`) | Tách rời logic nghiệp vụ TV1/TV2 khỏi ghi nhật ký & thông báo (0 Circular Dependency). | Gắn thêm `EmailAlertObserver(INotificationObserver)` qua `event_bus.attach(...)`. |
