"""Database Seeder matching BaDu Mall 5-floor spatial layout and 3-period historical data."""
from __future__ import annotations

import json

from ..application.security import PasswordHasher
from ..domain.entities_billing import (
    Invoice,
    InvoiceLine,
    MeterReading,
    PaymentMethod,
    Receipt,
    ReceiptAllocation,
    ServiceRateConfig,
)
from ..domain.entities_leasing import Lease, LeaseItem, MapUnit, Space, Tenant
from ..domain.entities_operations import (
    MaintenanceTicket,
    MallEvent,
    MallNotice,
    Promotion,
    TicketHistoryEntry,
    UserAccount,
    VisitorFeedback,
)
from ..domain.enums import EventStatus, InvoiceStatus, LeaseStatus, MeterReadingKind, PromoStatus, TicketPriority, TicketStatus, UserRole
from .db_connection import DatabaseManager, SqliteUnitOfWork
from .repositories_billing import SqliteBillingRepository, SqliteMeterRepository
from .repositories_leasing import SqliteLeaseRepository, SqliteSpaceRepository, SqliteTenantRepository
from .repositories_ops import SqliteOperationsRepository, SqliteUserRepository

BRANDS = {
    1: ["Maison Linen", "Urban Thread", "Bloom Beauty", "Nora Shoes", "Aria Bags", "Vita Sport", "Dawn Studio", "Mint Jewelry", "Cedar Fashion", "Olive Wear", "Sora Home", "Luna Optics"],
    2: ["Pixel Lab", "Nova Audio", "Orbit Mobile", "Maison Living", "Craft & Co", "Cloud Digital", "Paper House", "Vivid Tech", "Leaf Home", "Forma Design", "Sage Studio", "Metro Gear"],
    3: ["Bếp Mây", "Nori Kitchen", "Taro Tea", "Pasta Garden", "Rice & Roll", "Saffron Table", "Miso House", "Bánh Nhà", "Coco Dessert", "Green Bowl", "Haru Grill", "Amber Cinema"],
    4: ["Tiny World", "Little Steps", "Joy Books", "Bloom Kids", "Wellness Lab", "Care Studio", "Family Craft", "Bright Learning", "Play Nest", "Smile Care", "Daily Mart", "Petal Spa"],
    5: ["Sky Garden", "BaDu Play", "Cloud Lounge", "Vista Dining", "Sunset Kitchen", "Studio Motion", "Peak Fitness", "Art Loft", "Star Games", "Moon Cafe", "Zen Space", "North Terrace"],
}
INDUSTRIES = ["Thời trang", "Ẩm thực", "Mỹ phẩm", "Công nghệ", "Phụ kiện", "Gia đình", "Dịch vụ", "Giải trí"]


def seed_database_if_empty(db: DatabaseManager, hasher: PasswordHasher, force: bool = False) -> bool:
    conn = db.get_connection()
    if not force:
        count = conn.execute("SELECT COUNT(*) FROM spaces").fetchone()[0]
        if count > 0:
            return False

    if force:
        for tbl in (
            "audit_logs", "inbox_notifications", "mall_notices", "visitor_feedback",
            "event_registrations", "mall_events", "promotions", "ticket_history",
            "maintenance_tickets", "payment_claims", "receipt_allocations", "receipts",
            "invoice_lines", "invoices", "meter_readings", "payment_methods",
            "service_rates", "renewal_requests", "lease_requests", "lease_items",
            "leases", "map_units", "spaces", "users", "tenants",
        ):
            conn.execute(f"DELETE FROM {tbl}")

    space_repo = SqliteSpaceRepository(db)
    tenant_repo = SqliteTenantRepository(db)
    lease_repo = SqliteLeaseRepository(db)
    meter_repo = SqliteMeterRepository(db)
    billing_repo = SqliteBillingRepository(db)
    user_repo = SqliteUserRepository(db)
    ops_repo = SqliteOperationsRepository(db)
    uow = SqliteUnitOfWork(db)

    with uow:
        # 1. Base spaces (15 original) + tenants (3 original + 2 historical)
        base_spaces = [
            ("A101", 1, 100, 100000, False), ("A102", 1, 50, 100000, False), ("A103", 1, 50, 110000, False),
            ("A104", 1, 80, 120000, False), ("A105", 1, 45, 110000, True),
            ("B201", 2, 90, 90000, False), ("B202", 2, 60, 95000, False), ("B203", 2, 110, 85000, False),
            ("B204", 2, 75, 90000, False), ("B205", 2, 55, 95000, False),
            ("C301", 3, 120, 80000, False), ("C302", 3, 65, 80000, False), ("C303", 3, 100, 85000, False),
            ("C304", 3, 70, 85000, False), ("C305", 3, 50, 85000, False),
        ]
        tenants = [
            Tenant(
                "K1", "Mộc Coffee", "0100000001", "Ẩm thực", "moc@example.test",
                registered_name="Công ty Mộc Coffee (mẫu)", address="Địa chỉ doanh nghiệp giả lập, Hà Nội",
                rep_name="Nguyễn Minh (mẫu)", rep_title="Giám đốc", rep_phone="0900000001", rep_email="daidien.moc@example.test",
                contact_name="Trần An (mẫu)", contact_title="Quản lý cửa hàng", phone="0900000002", contact_address="Gian A101, BaDu Mall",
            ),
            Tenant(
                "K2", "Lumi Fashion", "0100000002", "Thời trang", "lumi@example.test",
                registered_name="Công ty Lumi Fashion (mẫu)", rep_name="Lê Anh (mẫu)", rep_title="Giám đốc",
                contact_name="Phạm Linh (mẫu)", contact_title="Quản lý cửa hàng", phone="0900000003", contact_address="Gian A102, BaDu Mall",
            ),
            Tenant("K3", "Nắng Studio", "0100000003", "Phụ kiện", "nang@example.test"),
            Tenant("KHIST7", "An Nhiên · dữ liệu lịch sử", "0109999977", "Phụ kiện", "history@example.test", inactive=True),
            Tenant("KHIST8", "Hoa Ban · dữ liệu đối chiếu", "0109999978", "Phụ kiện", "hoaban@example.test", inactive=False),
        ]
        for t in tenants:
            tenant_repo.save_tenant(t)

        # 2. Build 5-floor spatial layout + commercial units + seeded active leases
        base_by_floor: dict[int, list[tuple[str, int, int, int, bool]]] = {f: [] for f in range(1, 6)}
        for row in base_spaces:
            base_by_floor[row[1]].append(row)

        sectors = ["A", "B", "C"]
        seed_seq = 0
        reading_seq = 4
        inv_seq = 2
        receipt_seq = 2
        rates = ServiceRateConfig(2000, 2500, 100, 20000, 10000, 0.1)
        billing_repo.save_rates(rates)
        for m in ("Chuyển khoản", "Tiền mặt", "Thẻ"):
            billing_repo.save_method(PaymentMethod(m, True))

        all_spaces: dict[str, Space] = {}
        map_seeded_leases: list[Lease] = []

        for f in range(1, 6):
            idx = 0
            commercial: list[dict] = []

            def add_unit(zone: str, kind: str, x: float, y: float, w: float, h: float, label: str = "") -> MapUnit:
                nonlocal idx
                idx += 1
                return MapUnit(f"F{f}-{zone}-{idx:02d}", f, zone, kind, x, y, w, h, label)

            units_to_save: list[MapUnit] = []
            for z in range(3):
                sx, width = [(55, 410), (485, 530), (1035, 410)][z]
                zone = sectors[z]
                for row_i in range(2):
                    weights = [1, 1, 1, 1, 1] if (z == 0 and row_i == 0) else ([2, 1, 1] if (z == 2 and row_i == 0) else [1, 1.15, 0.9, 1.2])
                    usable = width - (len(weights) - 1) * 5
                    total_w = sum(weights)
                    xx = float(sx)
                    for i, v in enumerate(weights):
                        w = usable * v / total_w
                        kind = "anchor" if (z == 2 and row_i == 0 and i == 0) else ("food" if (f == 3 or (f == 5 and row_i == 1)) else "retail")
                        u = add_unit(zone, kind, xx, 76 if row_i == 0 else 675, w, 149)
                        units_to_save.append(u)
                        commercial.append({"unit": u})
                        xx += w + 5

            for side in range(2):
                for row_i in range(2):
                    for col_i in range(2):
                        x = (1080 if side else 100) + col_i * 165
                        y = 340 + row_i * 125
                        reserve = (row_i == 1 and col_i == 1)
                        zone = "C" if side else "A"
                        kind = "reserve" if reserve else ("food" if f == 3 else "retail")
                        u = add_unit(zone, kind, x, y, 155, 110, "Ô dự phòng" if reserve else "")
                        units_to_save.append(u)
                        if not reserve:
                            commercial.append({"unit": u})

            for i in range(4):
                reserve = (i == 3)
                u = add_unit("B", "reserve" if reserve else "kiosk", 590 + i * 85, 282, 70, 38, "Kiosk dự phòng" if reserve else "")
                units_to_save.append(u)
                if not reserve:
                    commercial.append({"unit": u})

            units_to_save.extend([
                add_unit("A", "exit", 32, 245, 55, 30, "EXIT A1"),
                add_unit("A", "exit", 32, 625, 55, 30, "EXIT A2"),
                add_unit("C", "exit", 1413, 245, 55, 30, "EXIT C1"),
                add_unit("C", "exit", 1413, 625, 55, 30, "EXIT C2"),
                add_unit("B", "lift", 480, 350, 70, 72, "Thang máy A"),
                add_unit("B", "lift", 950, 350, 70, 72, "Thang máy C"),
                add_unit("B", "escalator", 480, 436, 70, 105, "Thang cuốn"),
                add_unit("B", "escalator", 950, 436, 70, 105, "Thang cuốn"),
                add_unit("B", "wc", 480, 555, 70, 52, "WC / PWD"),
                add_unit("B", "wc", 950, 555, 70, 52, "WC / PWD"),
                add_unit("B", "info" if f == 1 else "family", 610, 588, 125, 42, "Quầy thông tin" if f == 1 else "Phòng gia đình"),
                add_unit("B", "atm" if f == 1 else "service", 765, 588, 125, 42, "ATM" if f == 1 else "Kỹ thuật"),
            ])

            existing_f = base_by_floor[f]
            for seq_i, entry in enumerate(commercial, start=1):
                u: MapUnit = entry["unit"]
                if seq_i <= len(existing_f):
                    sid, _, area, rate, off = existing_f[seq_i - 1]
                    sp = Space(sid, f, u.zone, u.kind, area, rate, off, u.key)
                else:
                    code = f"{u.zone}{f}-{seq_i:02d}"
                    while code in all_spaces:
                        code += "X"
                    area = 480 if u.kind == "anchor" else (18 if u.kind == "kiosk" else round(u.w * u.h / 170))
                    rate = 125000 if f == 1 else (110000 if f == 2 else 90000)
                    off = (seq_i % 19 == 0)
                    sp = Space(code, f, u.zone, u.kind, area, rate, off, u.key)
                    if not off and seq_i % 5 != 0:
                        seed_seq += 1
                        brand_name = BRANDS[f][(seq_i - 1) % len(BRANDS[f])] + f" · {u.zone}{seq_i:02d}"
                        ind = "Ẩm thực" if u.kind == "food" else ("Giải trí" if f in (3, 5) else ("Công nghệ" if f == 2 else ("Gia đình" if f == 4 else INDUSTRIES[(seq_i - 1) % 5])))
                        tid = f"KMAP{seed_seq}"
                        t = Tenant(tid, brand_name, f"019{seed_seq:07d}", ind, f"demo{seed_seq}@example.test")
                        tenants.append(t)
                        tenant_repo.save_tenant(t)
                        rent_amt = round(sp.area * sp.rate)
                        lease = Lease(
                            f"HDMAP{seed_seq:03d}", tid, "2026-11-01", "2027-11-30",
                            [LeaseItem(sp.id, sp.area, rent_amt)], LeaseStatus.ACTIVE, "standard",
                            deposit=rent_amt * 3, received="2026-11-01",
                        )
                        map_seeded_leases.append(lease)

                all_spaces[sp.id] = sp
                space_repo.save_space(sp)
                u.bind_space(sp, u.label, allow_initial=True)

            for u in units_to_save:
                space_repo.save_map_unit(u)

        # 3. Core leases HD001, HD002, HDHIST7, HDHIST8 + map seeded leases
        hd001 = Lease("HD001", "K1", "2026-11-01", "2026-11-30", [LeaseItem("A101", 100, 10000000)], LeaseStatus.ACTIVE, "standard", deposit=30000000, received="2026-11-01")
        hd002 = Lease("HD002", "K2", "2026-11-01", "2026-11-30", [LeaseItem("A102", 50, 5000000)], LeaseStatus.ACTIVE, "standard", deposit=15000000, received="2026-11-01")
        hd_hist7 = Lease("HDHIST7", "KHIST7", "2026-09-01", "2026-10-31", [LeaseItem("A105", 45, 4950000)], LeaseStatus.CLOSED, "standard", deposit=0, deposit_refunded=14850000, received="2026-09-01", returned="2026-10-31", closed_at="2026-11-05")
        hd_hist8 = Lease("HDHIST8", "KHIST8", "2026-10-01", "2026-12-31", [LeaseItem("A104", 80, 9600000)], LeaseStatus.ACTIVE, "standard", deposit=28800000, received="2026-10-01")

        for l in [hd001, hd002, hd_hist7, hd_hist8, *map_seeded_leases]:
            lease_repo.save_lease(l)

        # 4. Meter readings, Invoices, Receipts (3 billing periods: 2026-09, 2026-10, 2026-11)
        core_readings = [
            MeterReading("CS001", "HD001", "A101", MeterReadingKind.OPEN, "2026-11", "2026-11-01", 1000, 1000, 50, 50),
            MeterReading("CS002", "HD002", "A102", MeterReadingKind.OPEN, "2026-11", "2026-11-01", 500, 500, 20, 20),
            MeterReading("CS003", "HD001", "A101", MeterReadingKind.PERIOD, "2026-11", "2026-11-30", 1000, 1150, 50, 55),
            MeterReading("CS004", "HD002", "A102", MeterReadingKind.PERIOD, "2026-11", "2026-11-30", 500, 500, 20, 20),
            MeterReading("CSH701", "HDHIST7", "A105", MeterReadingKind.OPEN, "2026-09", "2026-09-01", 100, 100, 10, 10),
            MeterReading("CSH702", "HDHIST7", "A105", MeterReadingKind.PERIOD, "2026-09", "2026-09-30", 100, 150, 10, 12),
            MeterReading("CSH703", "HDHIST7", "A105", MeterReadingKind.CLOSE, "2026-10", "2026-10-31", 150, 200, 12, 16),
            MeterReading("CSH801", "HDHIST8", "A104", MeterReadingKind.OPEN, "2026-10", "2026-10-01", 0, 0, 0, 0),
            MeterReading("CSH802", "HDHIST8", "A104", MeterReadingKind.PERIOD, "2026-10", "2026-10-31", 0, 100, 0, 5),
            MeterReading("CSH803", "HDHIST8", "A104", MeterReadingKind.PERIOD, "2026-11", "2026-11-30", 100, 180, 5, 9),
        ]
        for r in core_readings:
            meter_repo.save_reading(r)

        inv001 = Invoice(
            "INV001", "HD001", "A101", "K1", "2026-11", "2026-11-30", "2026-12-10",
            [InvoiceLine("Tiền thuê", 1, 10000000), InvoiceLine("Điện bậc 1", 100, 2000), InvoiceLine("Điện bậc 2", 50, 2500), InvoiceLine("Nước", 5, 20000), InvoiceLine("Phí chung", 100, 10000)],
            status=InvoiceStatus.PARTIAL_PAID,
        )
        inv002 = Invoice(
            "INV002", "HD002", "A102", "K2", "2026-11", "2026-11-30", "2026-12-10",
            [InvoiceLine("Tiền thuê", 1, 5000000), InvoiceLine("Phí chung", 50, 10000)],
            status=InvoiceStatus.PAID,
        )
        invh701 = Invoice(
            "INVH701", "HDHIST7", "A105", "KHIST7", "2026-09", "2026-09-30", "2026-10-10",
            [InvoiceLine("Tiền thuê", 1, 4950000), InvoiceLine("Điện bậc 1", 50, 2000), InvoiceLine("Nước", 2, 20000), InvoiceLine("Phí chung", 45, 10000)],
            status=InvoiceStatus.PAID, locked=True,
        )
        invh702 = Invoice(
            "INVH702", "HDHIST7", "A105", "KHIST7", "2026-10", "2026-10-31", "2026-11-10",
            [InvoiceLine("Tiền thuê", 1, 4950000), InvoiceLine("Điện bậc 1", 50, 2000), InvoiceLine("Nước", 4, 20000), InvoiceLine("Phí chung", 45, 10000)],
            status=InvoiceStatus.PAID, locked=True,
        )
        invh700 = Invoice(
            "INVH700", "HDHIST7", "A105", "KHIST7", "2026-10", "2026-10-31", "2026-11-10",
            [InvoiceLine("Bản lập nhầm đã hủy", 1, 4950000)],
            status=InvoiceStatus.CANCELLED, locked=True, cancel_reason="Dữ liệu minh họa: lập sai, thay bằng INVH702.",
        )
        invh801 = Invoice(
            "INVH801", "HDHIST8", "A104", "KHIST8", "2026-10", "2026-10-31", "2026-11-10",
            [InvoiceLine("Tiền thuê", 1, 9600000), InvoiceLine("Điện bậc 1", 100, 2000), InvoiceLine("Nước", 5, 20000), InvoiceLine("Phí chung", 80, 10000)],
            status=InvoiceStatus.PARTIAL_PAID,
        )
        invh802 = Invoice(
            "INVH802", "HDHIST8", "A104", "KHIST8", "2026-11", "2026-11-30", "2026-12-10",
            [InvoiceLine("Tiền thuê", 1, 9600000), InvoiceLine("Điện bậc 1", 80, 2000), InvoiceLine("Nước", 4, 20000), InvoiceLine("Phí chung", 80, 10000)],
            status=InvoiceStatus.ISSUED,
        )
        for iv in [inv001, inv002, invh701, invh702, invh700, invh801, invh802]:
            billing_repo.save_invoice(iv)

        core_receipts = [
            Receipt("PT001", "K1", "2026-11-30", "Chuyển khoản", [ReceiptAllocation("INV001", 5000000)]),
            Receipt("PT002", "K2", "2026-11-30", "Chuyển khoản", [ReceiptAllocation("INV002", 6050000)]),
            Receipt("PTH701", "KHIST7", "2026-10-05", "Chuyển khoản", [ReceiptAllocation("INVH701", invh701.total_amount())], reference="QATA-HISTORY-1"),
            Receipt("PTH702", "KHIST7", "2026-11-05", "Chuyển khoản", [ReceiptAllocation("INVH702", invh702.total_amount())], reference="QATA-HISTORY-2"),
            Receipt("PTH801", "KHIST8", "2026-11-15", "Chuyển khoản", [ReceiptAllocation("INVH801", 2000000)], reference="QATA-HISTORY-3"),
        ]
        for rc in core_receipts:
            billing_repo.save_receipt(rc)

        for j, l in enumerate(map_seeded_leases):
            it = l.items[0]
            en = 400 + j * 19
            wn = 20 + j * 3
            de = 90 + (j * 37) % 340
            dw = 4 + j % 19
            reading_seq += 1
            meter_repo.save_reading(MeterReading(f"CS{reading_seq:03d}", l.id, it.space, MeterReadingKind.OPEN, "2026-11", l.start, en, en, wn, wn))
            reading_seq += 1
            meter_repo.save_reading(MeterReading(f"CS{reading_seq:03d}", l.id, it.space, MeterReadingKind.PERIOD, "2026-11", "2026-11-30", en, en + de, wn, wn + dw))

            lines = [
                InvoiceLine("Tiền thuê", 1, it.rent),
                InvoiceLine("Điện bậc 1", min(de, rates.threshold), rates.e1),
                InvoiceLine("Điện bậc 2", max(de - rates.threshold, 0), rates.e2),
                InvoiceLine("Nước", dw, rates.water),
                InvoiceLine("Phí chung", it.area, rates.common),
            ]
            lines = [ln for ln in lines if ln.quantity > 0]
            inv_seq += 1
            iv = Invoice(f"INV{inv_seq:03d}", l.id, it.space, l.tenant, "2026-11", "2026-11-30", "2026-12-10", lines, 0, rates.tax)
            total_val = iv.total_amount()
            paid_val = 0 if j % 5 == 0 else (round(total_val * 0.4) if j % 5 == 1 else total_val)
            iv.sync_payment_status(paid_val)
            billing_repo.save_invoice(iv)
            if paid_val > 0:
                receipt_seq += 1
                billing_repo.save_receipt(Receipt(f"PT{receipt_seq:03d}", l.tenant, "2026-11-30", "Chuyển khoản", [ReceiptAllocation(iv.id, paid_val)]))

        # 5. Operations seed (tickets, promos, events, notices, feedback)
        ticket1 = MaintenanceTicket(
            "YC001", "K1", "A101", "Kiểm tra điều hòa", "Điều hòa khu vực quầy pha chế yếu.",
            category="Điều hòa", priority=TicketPriority.NORMAL, status=TicketStatus.IN_PROGRESS,
            reply="Kỹ thuật sẽ kiểm tra trong ngày.", receiver="Lê Minh · Lễ tân kỹ thuật",
            coordinator="Nguyễn Hà · Điều phối FM", technician="Trần An · Kỹ thuật viên",
            history=[TicketHistoryEntry("09:00 30/11/2026", "Trần An · Kỹ thuật viên", TicketStatus.IN_PROGRESS, "Kỹ thuật sẽ kiểm tra trong ngày.")],
        )
        ops_repo.save_ticket(ticket1)
        ops_repo.save_promo(Promotion("KM001", "K1", "Cà phê sáng - giảm 20%", "Áp dụng đồ uống tại Mộc Coffee, 9:00–11:00.", "2026-12-31", PromoStatus.APPROVED))
        ops_repo.save_promo(Promotion("KM002", "K2", "Lumi Winter Sale", "Giảm đến 30% bộ sưu tập mùa đông.", "2026-12-31", PromoStatus.APPROVED))
        ops_repo.save_event(MallEvent("SK001", "Lễ hội mùa đông", "2026-12-12", "Sảnh trung tâm · Tầng 1", "Âm nhạc, quà tặng và không gian check-in.", 100, EventStatus.PUBLIC))
        ops_repo.save_event(MallEvent("SK002", "Workshop sáng tạo cuối tuần", "2026-12-19", "Khu trải nghiệm · Tầng 3", "Hoạt động dành cho gia đình và trẻ em.", 40, EventStatus.PUBLIC))
        ops_repo.save_notice(MallNotice("TB001", "Lịch hoạt động tháng 12", "TTTM mở cửa 09:00–22:00 mỗi ngày.", "Tất cả", "2026-11-27"))

        # 6. Salted PBKDF2-SHA256 User Accounts (all 9 staff roles + all tenants)
        staff_defs = [
            ("U_ADMIN", "admin", "admin", "Admin – Ban quản lý", ""),
            ("U_MANAGER", "director", "manager", "Giám đốc BQL", ""),
            ("U_LEASE", "leasing", "lease", "NV cho thuê", ""),
            ("U_BILL", "accountant", "bill", "Kế toán", ""),
            ("U_CSKH", "service_desk", "cskh", "CSKH / tiếp nhận", ""),
            ("U_FM", "fm_dispatch", "fmcoord", "Điều phối kỹ thuật", ""),
            ("U_TECH", "technician", "tech", "Trần An · Kỹ thuật viên", "Trần An · Kỹ thuật viên"),
            ("U_SUP", "fm_supervisor", "supervisor", "Giám sát vận hành", ""),
            ("U_MKT", "marketing", "marketing", "Marketing & sự kiện", ""),
        ]
        for uid, uname, urole, disp, tech_name in staff_defs:
            pw_hash, salt = hasher.hash_password("demo123")
            user_repo.save_user(UserAccount(uid, uname, pw_hash, salt, UserRole(urole), disp, None, tech_name, True))

        for t in tenants:
            pw_hash, salt = hasher.hash_password("demo123")
            user_repo.save_user(UserAccount(f"U_{t.id}", f"tenant_{t.id.lower()}", pw_hash, salt, UserRole.TENANT, t.name, t.id, "", not t.inactive))

        uow.commit()
    return True


TABLE_INSERT_ORDER = [
    "tenants",
    "users",
    "spaces",
    "map_units",
    "leases",
    "lease_items",
    "lease_requests",
    "renewal_requests",
    "service_rates",
    "payment_methods",
    "meter_readings",
    "invoices",
    "invoice_lines",
    "receipts",
    "receipt_allocations",
    "payment_claims",
    "maintenance_tickets",
    "ticket_history",
    "promotions",
    "mall_events",
    "event_registrations",
    "visitor_feedback",
    "mall_notices",
    "inbox_notifications",
    "audit_logs",
]


def export_seed_sql(db: DatabaseManager, out_path: str) -> int:
    """Export INSERT statements in parent-before-child topological order so FK checks pass."""
    import re
    from pathlib import Path

    conn = db.get_connection()
    order_index = {name: i for i, name in enumerate(TABLE_INSERT_ORDER)}
    raw_inserts = [
        line for line in conn.iterdump()
        if line.startswith("INSERT INTO") and "sqlite_sequence" not in line
    ]

    def sort_key(stmt: str) -> tuple[int, str]:
        m = re.match(r'^INSERT INTO "(\w+)"', stmt)
        tbl = m.group(1) if m else ""
        return (order_index.get(tbl, 999), tbl)

    ordered = sorted(raw_inserts, key=sort_key)
    Path(out_path).write_text("PRAGMA foreign_keys = ON;\n" + "\n".join(ordered) + "\n", encoding="utf-8")
    return len(ordered)

