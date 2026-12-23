"""Database Seeder matching BaDu Mall 5-floor spatial layout and 3-period historical data."""
from __future__ import annotations

import json

from ..application.security import PasswordHasher
from ..domain.entities_billing import (
    Invoice,
    InvoiceLine,
    MeterReading,
    PaymentClaim,
    PaymentMethod,
    Receipt,
    ReceiptAllocation,
    ServiceRateConfig,
)
from ..domain.entities_leasing import Lease, LeaseItem, LeaseRequest, MapUnit, RenewalRequest, Space, Tenant
from ..domain.entities_operations import (
    AuditLogEntry,
    EventRegistration,
    InboxNotification,
    MaintenanceTicket,
    MallEvent,
    MallNotice,
    Promotion,
    TicketHistoryEntry,
    UserAccount,
    VisitorFeedback,
)
from ..domain.enums import EventStatus, InvoiceStatus, LeaseStatus, MeterReadingKind, PromoStatus, RequestStatus, TicketPriority, TicketStatus, UserRole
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
        for stmt in (
            "DELETE FROM audit_logs",
            "DELETE FROM inbox_notifications",
            "DELETE FROM mall_notices",
            "DELETE FROM visitor_feedback",
            "DELETE FROM event_registrations",
            "DELETE FROM mall_events",
            "DELETE FROM promotions",
            "DELETE FROM ticket_history",
            "DELETE FROM maintenance_tickets",
            "DELETE FROM payment_claims",
            "DELETE FROM receipt_allocations",
            "DELETE FROM receipts",
            "DELETE FROM invoice_lines",
            "DELETE FROM invoices",
            "DELETE FROM meter_readings",
            "DELETE FROM payment_methods",
            "DELETE FROM service_rates",
            "DELETE FROM renewal_requests",
            "DELETE FROM lease_requests",
            "DELETE FROM lease_items",
            "DELETE FROM leases",
            "DELETE FROM map_units",
            "DELETE FROM spaces",
            "DELETE FROM users",
            "DELETE FROM tenants",
        ):
            conn.execute(stmt)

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

        # 3b. Additional lifecycle leases (Draft, PendingApproval, Approved, Signed, Closing, Cancelled)
        # Uses vacant spaces OTHER than A103 (kept vacant for E2E integration tests)
        occupied_space_ids = {"A101", "A102", "A103", "A104", "A105"} | {it.space for l in map_seeded_leases for it in l.items}
        vacant_spaces = [sp for sid, sp in sorted(all_spaces.items()) if sid not in occupied_space_ids and not sp.off]
        if len(vacant_spaces) >= 6:
            v0, v1, v2, v3, v4, v5 = vacant_spaces[:6]
            extra_leases = [
                Lease("HD003", "K3", "2026-12-01", "2027-11-30", [LeaseItem(v0.id, v0.area, round(v0.area * v0.rate * 0.9))], LeaseStatus.DRAFT, "early"),
                Lease("HD004", "K1", "2026-12-01", "2030-01-31", [LeaseItem(v1.id, v1.area, round(v1.area * v1.rate * 0.85))], LeaseStatus.PENDING_APPROVAL, "long"),
                Lease("HD005", "K2", "2026-12-01", "2027-11-30", [LeaseItem(v2.id, v2.area, round(v2.area * v2.rate))], LeaseStatus.APPROVED, "standard", approval_reply="Giám đốc BQL đã phê duyệt."),
                Lease("HD006", "K3", "2026-12-01", "2027-11-30", [LeaseItem(v3.id, v3.area, round(v3.area * v3.rate))], LeaseStatus.SIGNED, "standard", deposit=round(v3.area * v3.rate) * 3, deposit_received_at="2026-11-28"),
                Lease("HD007", "K2", "2026-11-01", "2026-11-30", [LeaseItem(v4.id, v4.area, round(v4.area * v4.rate))], LeaseStatus.CLOSING, "standard", deposit=round(v4.area * v4.rate) * 3, received="2026-11-01", returned="2026-11-30"),
                Lease("HD008", "K3", "2026-12-01", "2027-05-31", [LeaseItem(v5.id, v5.area, round(v5.area * v5.rate))], LeaseStatus.CANCELLED, "standard", cancel_reason="Khách thay đổi kế hoạch mở chi nhánh."),
            ]
            for el in extra_leases:
                lease_repo.save_lease(el)

        # 3c. Lease Requests (15 realistic applications across all 4 statuses, avoiding A103)
        req_spaces = [sp.id for sp in vacant_spaces[6:21]] if len(vacant_spaces) >= 21 else [sp.id for sp in vacant_spaces[6:]]
        req_defs = [
            ("DK001", "Highlands Express", "Ẩm thực", "Nguyễn Bảo An", "an.highlands@example.test", "0901122301", "2026-12-15", "Mô hình cà phê mang đi tại khu vực sảnh.", RequestStatus.PENDING, "", None),
            ("DK002", "Uniqlo Mini", "Thời trang", "Trần Gia Huy", "huy.uniqlo@example.test", "0901122302", "2027-01-01", "Gian hàng trang phục cơ bản tối giản.", RequestStatus.APPROVED, "Đạt tiêu chuẩn ngành hàng tầng 1.", None),
            ("DK003", "Muji Corner", "Gia đình", "Lê Thu Hà", "ha.muji@example.test", "0901122303", "2027-01-10", "Đồ gia dụng và văn phòng phẩm Nhật Bản.", RequestStatus.PENDING, "", None),
            ("DK004", "Gong Cha", "Ẩm thực", "Phạm Minh Đức", "duc.gongcha@example.test", "0901122304", "2026-12-20", "Quầy trà sữa tại khu ẩm thực.", RequestStatus.APPROVED, "Đã duyệt hồ sơ, chờ ký hợp đồng.", "HD003"),
            ("DK005", "Lock&Lock", "Gia đình", "Hoàng Lan Chi", "chi.lock@example.test", "0901122305", "2027-01-05", "Gia dụng bếp và bình giữ nhiệt.", RequestStatus.REJECTED, "Ngành hàng tầng này đã đủ định mức.", None),
            ("DK006", "Innisfree", "Mỹ phẩm", "Đỗ Khánh Linh", "linh.inni@example.test", "0901122306", "2026-12-25", "Mỹ phẩm thiên nhiên Hàn Quốc.", RequestStatus.PENDING, "", None),
            ("DK007", "Phúc Long Tea", "Ẩm thực", "Vũ Quốc Anh", "anh.phuclong@example.test", "0901122307", "2027-02-01", "Trà và cà phê đặc sản.", RequestStatus.WITHDRAWN, "Chủ đầu tư dời kế hoạch sang quý 2/2027.", None),
            ("DK008", "Routine Wear", "Thời trang", "Bùi Thảo Vy", "vy.routine@example.test", "0901122308", "2027-01-15", "Thời trang công sở nam nữ.", RequestStatus.PENDING, "", None),
            ("DK009", "Biti's Hunter", "Phụ kiện", "Đặng Tiến Dũng", "dung.bitis@example.test", "0901122309", "2027-01-20", "Giày thể thao giới trẻ.", RequestStatus.APPROVED, "Đạt yêu cầu kỹ thuật trưng bày.", None),
            ("DK010", "Katinat Coffee", "Ẩm thực", "Ngô Phương Anh", "anh.katinat@example.test", "0901122310", "2027-02-01", "Không gian cà phê kết hợp check-in.", RequestStatus.PENDING, "", None),
            ("DK011", "Owndays Optics", "Phụ kiện", "Dương Mạnh Hùng", "hung.owndays@example.test", "0901122311", "2026-12-28", "Kính mắt đo khám nhanh 20 phút.", RequestStatus.APPROVED, "Phù hợp phân khu phụ kiện.", None),
            ("DK012", "Miniso Life", "Gia đình", "Trịnh Ngọc Mai", "mai.miniso@example.test", "0901122312", "2027-01-12", "Phụ kiện tiêu dùng phong cách trẻ.", RequestStatus.REJECTED, "Diện tích gian chưa đáp ứng yêu cầu 150m².", None),
            ("DK013", "Dookki Buffet", "Ẩm thực", "Lý Hải Nam", "nam.dookki@example.test", "0901122313", "2027-02-10", "Buffet lẩu tokbokki Hàn Quốc.", RequestStatus.PENDING, "", None),
            ("DK014", "Pizza 4P's Mini", "Ẩm thực", "Phan Nhật Minh", "minh.4ps@example.test", "0901122314", "2027-02-15", "Mô hình pizza lò củi tinh gọn.", RequestStatus.APPROVED, "Ưu tiên bố trí khu F&B tầng 3.", None),
            ("DK015", "Con Cưng Kids", "Gia đình", "Tạ Hồng Nhung", "nhung.concung@example.test", "0901122315", "2027-01-18", "Đồ dùng mẹ và bé.", RequestStatus.WITHDRAWN, "Chuyển sang thuê gian lớn hơn ở tầng 4.", None),
        ]
        for idx_r, rdef in enumerate(req_defs):
            sid = req_spaces[idx_r % len(req_spaces)] if req_spaces else "B201"
            lease_repo.save_request(
                LeaseRequest(rdef[0], sid, rdef[1], rdef[2], rdef[3], rdef[4], rdef[5], rdef[6], rdef[7], rdef[8], rdef[9], rdef[10])
            )

        # 3d. Renewal / Early Return Requests (12 records across all 4 statuses & 2 types)
        ren_defs = [
            ("YHD001", "Gia hạn", "2028-11-30", "Đề nghị gia hạn thêm 12 tháng theo chính sách khách hàng thân thiết.", "Mới", ""),
            ("YHD002", "Gia hạn", "2028-11-30", "Xin gia hạn hợp đồng và giữ nguyên mặt bằng hiện tại.", "Đã tiếp nhận", "Kinh doanh đã lên lịch thương thảo phụ lục."),
            ("YHD003", "Trả mặt bằng", "2027-06-30", "Tái cơ cấu điểm bán, đề nghị trả mặt bằng sớm.", "Mới", ""),
            ("YHD004", "Gia hạn", "2029-11-30", "Đăng ký gia hạn 24 tháng để hưởng ưu đãi dài hạn.", "Đã tiếp nhận", "Đã trình Giám đốc xem xét chính sách giá."),
            ("YHD005", "Trả mặt bằng", "2027-03-31", "Chuyển sang gian có diện tích lớn hơn tại tầng 2.", "Từ chối", "Cần báo trước tối thiểu 60 ngày theo điều khoản HĐ."),
            ("YHD006", "Gia hạn", "2028-05-31", "Gia hạn 6 tháng cho mùa bán hàng hè.", "Đã rút", "Doanh nghiệp sẽ ký hợp đồng mới 24 tháng."),
            ("YHD007", "Gia hạn", "2028-11-30", "Tiếp tục thuê ổn định thêm 1 năm.", "Mới", ""),
            ("YHD008", "Trả mặt bằng", "2027-08-31", "Hoàn tất chiến dịch pop-up, xin trả mặt bằng.", "Đã tiếp nhận", "Đã hướng dẫn quy trình chốt chỉ số & thanh lý."),
            ("YHD009", "Gia hạn", "2028-11-30", "Xin gia hạn và mở rộng thêm quầy kiosk kế bên.", "Mới", ""),
            ("YHD010", "Gia hạn", "2029-05-31", "Gia hạn 18 tháng kèm cải tạo nội thất.", "Đã tiếp nhận", "Chờ duyệt bản vẽ cải tạo kỹ thuật."),
            ("YHD011", "Trả mặt bằng", "2027-04-30", "Thu hẹp chi nhánh khu vực phía Bắc.", "Từ chối", "Chưa hoàn tất công nợ kỳ hiện tại."),
            ("YHD012", "Gia hạn", "2028-11-30", "Gia hạn tự động 12 tháng.", "Đã rút", "Sẽ nộp lại sau khi chốt ngân sách năm mới."),
        ]
        for idx_rn, rn in enumerate(ren_defs):
            if idx_rn < len(map_seeded_leases):
                ml = map_seeded_leases[idx_rn]
                lease_repo.save_renewal(RenewalRequest(rn[0], ml.id, ml.tenant, rn[1], rn[2], rn[3], rn[4], rn[5]))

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

        unpaid_invoices: list[Invoice] = []
        paid_invoices: list[tuple[Invoice, str]] = []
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
                rc_id = f"PT{receipt_seq:03d}"
                billing_repo.save_receipt(Receipt(rc_id, l.tenant, "2026-11-30", "Chuyển khoản", [ReceiptAllocation(iv.id, paid_val)], reference=f"FT20261130{receipt_seq:03d}"))
                paid_invoices.append((iv, rc_id))
            else:
                unpaid_invoices.append(iv)

        # 4b. Voided receipts (5 audit trail examples of reversed receipts)
        for v_idx, (iv, _rc) in enumerate(paid_invoices[:5], start=1):
            receipt_seq += 1
            billing_repo.save_receipt(
                Receipt(
                    f"PTV{v_idx:03d}", iv.tenant, "2026-11-30", "Chuyển khoản",
                    [ReceiptAllocation(iv.id, 500_000)],
                    reference=f"VOID-REF-{v_idx:03d}",
                    voided=True,
                    void_reason="Nhập trùng bút toán chuyển khoản, đã hoàn tác theo quy trình.",
                    void_at="2026-11-30T16:30:00Z",
                )
            )

        # 4c. Payment Claims (15 records covering all 5 statuses: Chờ duyệt, Đã xác nhận, Từ chối, Đã rút, Đã hoàn tác)
        claim_seq = 0
        for iv in unpaid_invoices[:5]:
            claim_seq += 1
            billing_repo.save_claim(
                PaymentClaim(f"XN{claim_seq:03d}", iv.tenant, iv.id, iv.total_amount(), f"CK-PENDING-{claim_seq:03d}", "2026-11-30", "Chờ duyệt", "")
            )
        for iv, rc_id in paid_invoices[5:10]:
            claim_seq += 1
            billing_repo.save_claim(
                PaymentClaim(f"XN{claim_seq:03d}", iv.tenant, iv.id, iv.total_amount(), f"CK-CONFIRMED-{claim_seq:03d}", "2026-11-30", "Đã xác nhận", "Kế toán đã đối chiếu sao kê ngân hàng.", rc_id)
            )
        for iv in unpaid_invoices[5:8]:
            claim_seq += 1
            billing_repo.save_claim(
                PaymentClaim(f"XN{claim_seq:03d}", iv.tenant, iv.id, 1_000_000, f"CK-REJECT-{claim_seq:03d}", "2026-11-30", "Từ chối", "Chưa nhận được tiền trên tài khoản BQL.")
            )
        for iv in unpaid_invoices[8:10]:
            claim_seq += 1
            billing_repo.save_claim(
                PaymentClaim(f"XN{claim_seq:03d}", iv.tenant, iv.id, 1_500_000, f"CK-WITHDRAW-{claim_seq:03d}", "2026-11-30", "Đã rút", "Khách nhập nhầm mã tham chiếu, rút để gửi lại.")
            )
        if len(paid_invoices) >= 11:
            iv_rev, _ = paid_invoices[10]
            claim_seq += 1
            billing_repo.save_claim(
                PaymentClaim(f"XN{claim_seq:03d}", iv_rev.tenant, iv_rev.id, 500_000, "CK-REVERSED-001", "2026-11-30", "Đã hoàn tác", "Phiếu thu liên kết đã được hoàn tác.")
            )

        # 5. Operations seed (18 maintenance tickets covering all 8 stages, 14 promos, 8 events, 35 registrations, 20 feedback, 8 notices, 25 inbox, 30 audit logs)
        ticket1 = MaintenanceTicket(
            "YC001", "K1", "A101", "Kiểm tra điều hòa", "Điều hòa khu vực quầy pha chế yếu.",
            category="Điều hòa", priority=TicketPriority.NORMAL, status=TicketStatus.IN_PROGRESS,
            reply="Kỹ thuật sẽ kiểm tra trong ngày.", receiver="Lê Minh · Lễ tân kỹ thuật",
            coordinator="Nguyễn Hà · Điều phối FM", technician="Trần An · Kỹ thuật viên",
            history=[
                TicketHistoryEntry("08:15 30/11/2026", "Lê Minh · Lễ tân kỹ thuật", TicketStatus.RECEIVED, "Đã tiếp nhận yêu cầu từ Mộc Coffee."),
                TicketHistoryEntry("08:30 30/11/2026", "Nguyễn Hà · Điều phối FM", TicketStatus.ASSIGNED, "Phân công Trần An kiểm tra dàn lạnh."),
                TicketHistoryEntry("09:00 30/11/2026", "Trần An · Kỹ thuật viên", TicketStatus.IN_PROGRESS, "Kỹ thuật sẽ kiểm tra trong ngày."),
            ],
        )
        ops_repo.save_ticket(ticket1)

        extra_ticket_defs = [
            ("YC002", "K2", "A102", "Thay bóng đèn ray trưng bày", "3 bóng đèn rọi tủ kính bị nhấp nháy.", "Điện", TicketPriority.NORMAL, TicketStatus.NEW, "", "", "", "", ""),
            ("YC003", "KHIST8", "A104", "Kiểm tra rò rỉ van nước", "Van nước dưới chậu rửa rỉ nhẹ.", "Nước", TicketPriority.HIGH, TicketStatus.RECEIVED, "Đã ghi nhận và chuyển điều phối.", "Lê Minh · Lễ tân kỹ thuật", "", "", ""),
            ("YC004", "K1", "A101", "Bảo dưỡng cửa kính tự động", "Cảm biến cửa mở chậm giờ cao điểm.", "Nội thất", TicketPriority.HIGH, TicketStatus.ASSIGNED, "Đã phân công đội kỹ thuật cơ điện.", "Lê Minh · Lễ tân kỹ thuật", "Nguyễn Hà · Điều phối FM", "Trần An · Kỹ thuật viên", ""),
            ("YC005", "K2", "A102", "Xử lý ổ cắm khu thu ngân", "Ổ cắm tầng trệt bị lỏng tiếp điểm.", "Điện", TicketPriority.URGENT, TicketStatus.PENDING_INSPECTION, "Đã thay ổ cắm công nghiệp mới, chờ nghiệm thu.", "Lê Minh · Lễ tân kỹ thuật", "Nguyễn Hà · Điều phối FM", "Trần An · Kỹ thuật viên", ""),
            ("YC006", "KHIST8", "A104", "Vệ sinh lưới lọc điều hòa trung tâm", "Lưu lượng gió yếu ở khu thử đồ.", "Điều hòa", TicketPriority.NORMAL, TicketStatus.PENDING_HANDOVER, "Giám sát đã nghiệm thu đạt chuẩn, chờ khách ký bàn giao.", "Lê Minh · Lễ tân kỹ thuật", "Nguyễn Hà · Điều phối FM", "Trần An · Kỹ thuật viên", "Phạm Linh · Giám sát vận hành"),
            ("YC007", "K1", "A101", "Thông tắc đường ống thoát sàn", "Nước thoát chậm khu pha chế.", "Nước", TicketPriority.HIGH, TicketStatus.COMPLETED, "Đã xử lý triệt để và khách thuê xác nhận hoàn thành.", "Lê Minh · Lễ tân kỹ thuật", "Nguyễn Hà · Điều phối FM", "Trần An · Kỹ thuật viên", "Phạm Linh · Giám sát vận hành"),
            ("YC008", "K2", "A102", "Lắp bổ sung biển chỉ dẫn khu thử đồ", "Khách tự thuê đơn vị nội thất nên hủy yêu cầu.", "Nội thất", TicketPriority.NORMAL, TicketStatus.CANCELLED, "Khách thuê chủ động hủy yêu cầu.", "Lê Minh · Lễ tân kỹ thuật", "", "", ""),
        ]
        for td in extra_ticket_defs:
            hist = [TicketHistoryEntry("09:30 28/11/2026", td[9] or "Hệ thống", td[7], td[8] or "Khởi tạo yêu cầu bảo trì.")]
            if td[10]:
                hist.append(TicketHistoryEntry("10:00 28/11/2026", td[10], TicketStatus.ASSIGNED, "Điều phối phân công kỹ thuật viên xử lý."))
            if td[12]:
                hist.append(TicketHistoryEntry("14:30 29/11/2026", td[12], TicketStatus.PENDING_HANDOVER, "Nghiệm thu chất lượng đạt yêu cầu."))
            ops_repo.save_ticket(
                MaintenanceTicket(td[0], td[1], td[2], td[3], td[4], td[5], td[6], td[7], td[8], td[9], td[10], td[11], td[12], hist)
            )
        # 10 more tickets across map-seeded tenants
        ticket_cats = ["Điện", "Nước", "Điều hòa", "Nội thất", "Khác"]
        ticket_prios = [TicketPriority.NORMAL, TicketPriority.HIGH, TicketPriority.URGENT]
        ticket_statuses = [TicketStatus.NEW, TicketStatus.RECEIVED, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.PENDING_INSPECTION, TicketStatus.PENDING_HANDOVER, TicketStatus.COMPLETED]
        for k_idx in range(10):
            if k_idx < len(map_seeded_leases):
                ml = map_seeded_leases[k_idx]
                st = ticket_statuses[k_idx % len(ticket_statuses)]
                tid_code = f"YC{9 + k_idx:03d}"
                cat = ticket_cats[k_idx % len(ticket_cats)]
                ops_repo.save_ticket(
                    MaintenanceTicket(
                        tid_code, ml.tenant, ml.items[0].space,
                        f"Kiểm tra hạng mục {cat.lower()} định kỳ #{k_idx + 1}",
                        f"Yêu cầu kiểm tra kỹ thuật hệ thống {cat.lower()} tại gian {ml.items[0].space}.",
                        category=cat,
                        priority=ticket_prios[k_idx % len(ticket_prios)],
                        status=st,
                        reply="Đang xử lý theo SLA vận hành BaDu Mall.",
                        receiver="Lê Minh · Lễ tân kỹ thuật",
                        coordinator="Nguyễn Hà · Điều phối FM" if st not in (TicketStatus.NEW, TicketStatus.RECEIVED) else "",
                        technician="Trần An · Kỹ thuật viên" if st in (TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.PENDING_INSPECTION, TicketStatus.PENDING_HANDOVER, TicketStatus.COMPLETED) else "",
                        supervisor="Phạm Linh · Giám sát vận hành" if st in (TicketStatus.PENDING_HANDOVER, TicketStatus.COMPLETED) else "",
                        history=[
                            TicketHistoryEntry(f"10:{10 + k_idx:02d} 2{k_idx % 9}/11/2026", "Lê Minh · Lễ tân kỹ thuật", TicketStatus.RECEIVED, "Tiếp nhận yêu cầu kỹ thuật."),
                            TicketHistoryEntry(f"15:{10 + k_idx:02d} 2{k_idx % 9}/11/2026", "Nguyễn Hà · Điều phối FM", st, f"Cập nhật trạng thái: {st.value}."),
                        ],
                    )
                )

        # Promotions (14 records across all 5 statuses)
        promo_defs = [
            ("KM001", "K1", "A101", "Cà phê sáng - giảm 20%", "Áp dụng đồ uống tại Mộc Coffee, 9:00–11:00.", "2026-12-31", PromoStatus.APPROVED, "Đã duyệt hiển thị cổng khách."),
            ("KM002", "K2", "A102", "Lumi Winter Sale", "Giảm đến 30% bộ sưu tập mùa đông.", "2026-12-31", PromoStatus.APPROVED, "Đã duyệt."),
            ("KM003", "KHIST8", "A104", "Ưu đãi Phụ kiện Giáng sinh", "Tặng hộp quà cho hóa đơn từ 500.000đ.", "2026-12-25", PromoStatus.PENDING, ""),
            ("KM004", "K1", "A101", "Combo Bánh + Trà chiều", "Đồng giá 79.000đ khung giờ 14:00–17:00.", "2026-12-30", PromoStatus.PENDING, ""),
            ("KM005", "K2", "A102", "Flash Sale Cuối tuần", "Giảm thêm 10% cho thành viên BaDu Mall.", "2026-12-20", PromoStatus.REJECTED, "Cần bổ sung điều kiện áp dụng cụ thể."),
            ("KM006", "K1", "A101", "Thứ 4 Vui vẻ - Mua 1 Tặng 1", "Áp dụng dòng trà trái cây nhiệt đới.", "2026-12-18", PromoStatus.WITHDRAWN, "Cửa hàng điều chỉnh lịch chạy sang tháng 1."),
            ("KM007", "K2", "A102", "Mid-Season Clearance", "Xả kho thu đông giảm 40%.", "2026-11-30", PromoStatus.STOPPED, "Đã hết số lượng sản phẩm khuyến mãi."),
        ]
        for pd in promo_defs:
            ops_repo.save_promo(Promotion(pd[0], pd[1], pd[3], pd[4], pd[5], pd[6], space_id=pd[2], reply=pd[7]))
        for p_i in range(7):
            if p_i < len(map_seeded_leases):
                ml = map_seeded_leases[p_i]
                p_st = [PromoStatus.APPROVED, PromoStatus.APPROVED, PromoStatus.PENDING, PromoStatus.APPROVED, PromoStatus.REJECTED, PromoStatus.APPROVED, PromoStatus.STOPPED][p_i]
                ops_repo.save_promo(
                    Promotion(
                        f"KM{8 + p_i:03d}", ml.tenant,
                        f"Ưu đãi Mùa lễ hội #{p_i + 1}",
                        f"Giảm {10 + p_i * 5}% toàn bộ sản phẩm tại gian {ml.items[0].space}.",
                        "2026-12-31", p_st, space_id=ml.items[0].space, reply="Kiểm duyệt bởi bộ phận Marketing.",
                    )
                )

        # Mall Events (8 events covering Draft, Public, Cancelled) & 35 Event Registrations
        event_defs = [
            ("SK001", "Lễ hội mùa đông", "2026-12-12", "Sảnh trung tâm · Tầng 1", "Âm nhạc, quà tặng và không gian check-in.", 100, EventStatus.PUBLIC, ""),
            ("SK002", "Workshop sáng tạo cuối tuần", "2026-12-19", "Khu trải nghiệm · Tầng 3", "Hoạt động dành cho gia đình và trẻ em.", 40, EventStatus.PUBLIC, ""),
            ("SK003", "Đêm nhạc Acoustic Giáng sinh", "2026-12-24", "Sảnh trung tâm · Tầng 1", "Biểu diễn ban nhạc acoustic và rút thăm trúng thưởng.", 150, EventStatus.PUBLIC, ""),
            ("SK004", "Hội chợ Ẩm thực Châu Á", "2026-12-26", "Khu F&B · Tầng 3", "Trải nghiệm 20 gian hàng ẩm thực đặc sắc.", 200, EventStatus.PUBLIC, ""),
            ("SK005", "Ngày hội Công nghệ & Gaming", "2026-12-28", "Sảnh Bắc · Tầng 2", "Trải nghiệm thiết bị mới và giải đấu mini.", 80, EventStatus.PUBLIC, ""),
            ("SK006", "Triển lãm Tranh Thiếu nhi", "2027-01-05", "Khu Gia đình · Tầng 4", "Trưng bày tác phẩm của học sinh tiểu học.", 60, EventStatus.DRAFT, ""),
            ("SK007", "Countdown Chào năm mới 2027", "2026-12-31", "Sân thượng · Tầng 5", "Sự kiện đếm ngược chào năm mới.", 300, EventStatus.DRAFT, ""),
            ("SK008", "Giải chạy Mini Indoor", "2026-12-15", "Hành lang · Tầng 5", "Hoạt động thể thao cộng đồng.", 50, EventStatus.CANCELLED, "Điều chỉnh phương án an toàn hành lang."),
        ]
        for ev in event_defs:
            ops_repo.save_event(MallEvent(ev[0], ev[1], ev[2], ev[3], ev[4], ev[5], ev[6], ev[7]))

        visitor_names = [
            "Nguyễn Minh Anh", "Trần Quốc Bảo", "Lê Hoàng Châu", "Phạm Thu Dung", "Hoàng Gia Huy",
            "Vũ Khánh Linh", "Đặng Tiến Mạnh", "Bùi Phương Nga", "Đỗ Hải Phong", "Ngô Thanh Thảo",
            "Dương Tuấn Kiệt", "Lý Ngọc Quỳnh", "Phan Văn Sơn", "Trịnh Bảo Trâm", "Tạ Đức Trung",
        ]
        public_event_ids = ["SK001", "SK002", "SK003", "SK004", "SK005"]
        for reg_i in range(35):
            ev_id = public_event_ids[reg_i % len(public_event_ids)]
            v_name = visitor_names[reg_i % len(visitor_names)]
            ops_repo.save_registration(
                EventRegistration(f"EVR{reg_i + 1:03d}", ev_id, v_name, f"khach{reg_i + 1:02d}@example.test")
            )

        # Visitor Feedback (20 records covering all 3 types, 3 statuses, ratings 1..5)
        fb_types = ["Đánh giá cửa hàng", "Phản ánh dịch vụ", "Góp ý chung"]
        fb_statuses = ["Mới", "Đang xử lý", "Đã xử lý"]
        fb_spaces = ["A101", "A102", "A104", "B201", "C301"]
        fb_texts = [
            "Không gian quán sạch sẽ, nhân viên phục vụ nhanh nhẹn.",
            "Khu vực nhà vệ sinh tầng 2 rất thoáng và thơm.",
            "Bãi đỗ xe giờ cao điểm cuối tuần hơi đông, mong tăng hướng dẫn.",
            "Cửa hàng trưng bày đẹp, nhiều mẫu mới hợp xu hướng.",
            "Điều hòa sảnh trung tâm mát dễ chịu.",
            "Mong bổ sung thêm ghế nghỉ gần khu thang cuốn tầng 3.",
            "Nhân viên quầy thông tin hỗ trợ tìm gian hàng rất nhiệt tình.",
            "Wi-Fi khu ẩm thực đôi lúc hơi chập chờn buổi tối.",
            "Sự kiện cuối tuần tổ chức chuyên nghiệp, trẻ em rất thích.",
            "Biển chỉ dẫn các tầng rõ ràng, dễ tìm lối thoát hiểm.",
        ]
        for fb_i in range(20):
            st = fb_statuses[fb_i % len(fb_statuses)]
            ops_repo.save_feedback(
                VisitorFeedback(
                    f"PA{fb_i + 1:03d}",
                    visitor_names[fb_i % len(visitor_names)],
                    f"feedback{fb_i + 1:02d}@example.test",
                    fb_types[fb_i % len(fb_types)],
                    fb_spaces[fb_i % len(fb_spaces)],
                    [5, 4, 3, 5, 4, 2, 5, 3, 5, 4][fb_i % 10],
                    fb_texts[fb_i % len(fb_texts)],
                    st,
                    "CSKH đã tiếp nhận và chuyển bộ phận liên quan xử lý." if st != "Mới" else "",
                    [{"at": "2026-11-29 10:00", "by": "CSKH", "status": st, "note": "Cập nhật xử lý phản ánh."}] if st != "Mới" else [],
                )
            )

        # Mall Notices (8 records: active + withdrawn)
        notice_defs = [
            ("TB001", "Lịch hoạt động tháng 12", "TTTM mở cửa 09:00–22:00 mỗi ngày.", "Tất cả", "2026-11-27", False, ""),
            ("TB002", "Lịch chốt chỉ số điện nước kỳ 11/2026", "Kỹ thuật tiến hành chốt chỉ số từ 28/11 đến 30/11/2026.", "Người thuê", "2026-11-25", False, ""),
            ("TB003", "Bảo trì định kỳ thang máy khu A", "Thang máy A bảo trì 06:00–08:00 ngày 05/12/2026.", "Tất cả", "2026-11-28", False, ""),
            ("TB004", "Hướng dẫn trang trí Giáng sinh an toàn PCCC", "Các gian hàng sử dụng vật liệu chống cháy theo quy chuẩn BQL.", "Người thuê", "2026-11-26", False, ""),
            ("TB005", "Họp giao ban Ban Quản lý tuần 48", "Tổng kết công nợ tháng 11 và kế hoạch sự kiện tháng 12.", "Nội bộ BQL", "2026-11-29", False, ""),
            ("TB006", "Quy định giao nhận hàng hóa ngoài giờ", "Xe tải giao hàng đăng ký trước 17:00 tại cổng kỹ thuật.", "Người thuê", "2026-11-20", False, ""),
            ("TB007", "Chính sách ưu đãi gia hạn hợp đồng 2027", "Áp dụng chiết khấu Dài hạn -15% cho hợp đồng trên 36 tháng.", "Người thuê", "2026-11-22", False, ""),
            ("TB008", "Thông báo tạm đóng bãi xe hầm B2 (đã hủy)", "Kế hoạch bảo trì hầm B2 được dời sang tháng 01/2027.", "Tất cả", "2026-11-18", True, "Dời lịch bảo trì sang năm sau."),
        ]
        for nd in notice_defs:
            ops_repo.save_notice(MallNotice(nd[0], nd[1], nd[2], nd[3], nd[4], nd[5], nd[6]))

        # Inbox Notifications (25 records for staff roles & tenants)
        inbox_defs = [
            ("admin", "N_ADM_01", "Hợp đồng chờ duyệt", "HD004 vượt ngưỡng 500 triệu đang chờ Giám đốc phê duyệt.", "leases", "Hợp đồng", "HD004", "lease", False),
            ("admin", "N_ADM_02", "Báo cáo kỳ 11/2026 sẵn sàng", "Đã hoàn tất chốt chỉ số và phát hành 125 hóa đơn.", "reports", "Báo cáo", "BC5", "bill", True),
            ("manager", "N_MGR_01", "Yêu cầu phê duyệt HD004", "Hợp đồng dài hạn vượt ngưỡng 500 triệu cần duyệt.", "leases", "Phê duyệt", "HD004", "lease", False),
            ("manager", "N_MGR_02", "Hợp đồng chờ thanh lý HD007", "HD007 đã trả mặt bằng, chờ kiểm tra quyết toán.", "handover", "Thanh lý", "HD007", "lease", False),
            ("manager", "N_MGR_03", "Tổng kết công nợ kỳ 11", "Đã có số liệu BC4 & BC5 đối chiếu ngày 30/11/2026.", "reports", "Báo cáo", "BC4", "bill", True),
            ("lease", "N_LSE_01", "Hồ sơ đăng ký mới DK001", "Highlands Express gửi đăng ký thuê gian trống.", "applications", "Đăng ký", "DK001", "public", False),
            ("lease", "N_LSE_02", "Yêu cầu gia hạn YHD001", "Khách thuê gửi yêu cầu gia hạn thêm 12 tháng.", "renewals", "Gia hạn", "YHD001", "tenant", False),
            ("lease", "N_LSE_03", "HD006 đã thu đủ cọc", "Kế toán xác nhận đã thu cọc HD006, sẵn sàng bàn giao.", "handover", "Bàn giao", "HD006", "bill", True),
            ("bill", "N_BIL_01", "5 thông báo chuyển khoản chờ duyệt", "XN001..XN005 đang chờ đối chiếu sao kê ngân hàng.", "claims", "Đối chiếu", "XN001", "tenant", False),
            ("bill", "N_BIL_02", "Hóa đơn quá hạn INVH801", "Khách KHIST8 còn dư nợ kỳ 10/2026 quá hạn.", "invoices", "Công nợ", "INVH801", "system", False),
            ("bill", "N_BIL_03", "Hoàn tác phiếu thu PTV001", "Đã ghi nhận hoàn tác bút toán trùng khớp.", "payments", "Phiếu thu", "PTV001", "bill", True),
            ("cskh", "N_CSK_01", "Yêu cầu bảo trì mới YC002", "Lumi Fashion báo hỏng bóng đèn ray trưng bày.", "support", "Bảo trì", "YC002", "tenant", False),
            ("cskh", "N_CSK_02", "Phản ánh khách tham quan PA001", "Có đánh giá mới cần CSKH phản hồi.", "reviews", "Phản ánh", "PA001", "public", False),
            ("fmcoord", "N_FMC_01", "YC003 cần phân công kỹ thuật", "Sự cố rò rỉ van nước mức ưu tiên Cao tại A104.", "support", "Điều phối", "YC003", "cskh", False),
            ("tech", "N_TEC_01", "Phân công xử lý YC001", "Kiểm tra điều hòa gian A101 - Mộc Coffee.", "support", "Kỹ thuật", "YC001", "fmcoord", False),
            ("tech", "N_TEC_02", "Phân công xử lý YC004", "Bảo dưỡng cửa kính tự động gian A101.", "support", "Kỹ thuật", "YC004", "fmcoord", True),
            ("supervisor", "N_SUP_01", "YC005 chờ nghiệm thu", "Kỹ thuật đã hoàn tất sửa ổ cắm tại A102.", "support", "Nghiệm thu", "YC005", "tech", False),
            ("marketing", "N_MKT_01", "Khuyến mãi chờ duyệt KM003", "Hoa Ban gửi chương trình ưu đãi Giáng sinh.", "marketing", "Khuyến mãi", "KM003", "tenant", False),
            ("marketing", "N_MKT_02", "35 lượt đăng ký sự kiện tháng 12", "Lễ hội mùa đông SK001 đã có khách đăng ký.", "eventsAdmin", "Sự kiện", "SK001", "public", True),
            ("K1", "N_K1_01", "Hóa đơn kỳ 11/2026 (INV001)", "Tổng phải thu 12.567.500đ, đã thu 5.000.000đ.", "invoices", "Hóa đơn", "INV001", "bill", False),
            ("K1", "N_K1_02", "Cập nhật bảo trì YC001", "Kỹ thuật viên Trần An đang xử lý điều hòa.", "support", "Bảo trì", "YC001", "tech", True),
            ("K2", "N_K2_01", "Hóa đơn INV002 đã thanh toán đủ", "Cảm ơn quý khách đã thanh toán đúng hạn.", "invoices", "Hóa đơn", "INV002", "bill", True),
            ("K2", "N_K2_02", "Khuyến mãi KM002 đã được duyệt", "Lumi Winter Sale đã hiển thị trên cổng khách.", "marketing", "Khuyến mãi", "KM002", "marketing", False),
            ("K3", "N_K3_01", "Hợp đồng HD006 sẵn sàng bàn giao", "Đã xác nhận đủ tiền cọc cho hợp đồng HD006.", "leases", "Hợp đồng", "HD006", "lease", False),
            ("KHIST8", "N_KH8_01", "Nhắc hạn thanh toán INVH801", "Vui lòng thanh toán phần công nợ còn lại kỳ 10/2026.", "invoices", "Công nợ", "INVH801", "bill", False),
        ]
        for ib in inbox_defs:
            ops_repo.upsert_inbox(
                InboxNotification(ib[0], ib[1], ib[2], ib[3], ib[4], ib[5], ib[6], ib[7], ib[8], "2026-11-30T09:00:00Z")
            )

        # Audit Logs (30 realistic entries across 3 months)
        audit_entries = [
            ("01/09/2026 08:30", "admin", "Khởi tạo dữ liệu hệ thống BaDu Mall 5 tầng (165 gian hàng)."),
            ("01/09/2026 09:00", "lease", "Bàn giao nhận mặt bằng HDHIST7 (A105) và chốt chỉ số OPEN."),
            ("30/09/2026 16:00", "tech", "Chốt chỉ số điện nước kỳ 2026-09 cho gian A105 (CSH702)."),
            ("30/09/2026 17:00", "bill", "Phát hành hóa đơn INVH701 (6.094.000đ) cho KHIST7."),
            ("01/10/2026 09:15", "lease", "Bàn giao nhận mặt bằng HDHIST8 (A104) cho Hoa Ban."),
            ("05/10/2026 10:20", "bill", "Ghi nhận phiếu thu PTH701 (6.094.000đ) thanh toán đủ INVH701."),
            ("31/10/2026 15:30", "lease", "Bàn giao trả mặt bằng HDHIST7 (A105) và chốt chỉ số CLOSE."),
            ("31/10/2026 16:00", "bill", "Hủy hóa đơn lập nhầm INVH700 và phát hành lại INVH702."),
            ("31/10/2026 16:30", "bill", "Phát hành hóa đơn kỳ 2026-10 INVH801 cho KHIST8."),
            ("01/11/2026 08:45", "lease", "Bàn giao mặt bằng HD001 (A101 - Mộc Coffee) và HD002 (A102 - Lumi Fashion)."),
            ("05/11/2026 11:00", "bill", "Ghi nhận phiếu thu PTH702 thanh toán đủ INVH702."),
            ("05/11/2026 14:00", "manager", "Quyết toán & đóng hợp đồng HDHIST7, hoàn cọc 14.850.000đ và khóa hóa đơn."),
            ("15/11/2026 09:30", "bill", "Ghi nhận thanh toán đợt 1 PTH801 (2.000.000đ) cho INVH801."),
            ("18/11/2026 10:00", "marketing", "Đăng công khai sự kiện Lễ hội mùa đông SK001 và Workshop SK002."),
            ("20/11/2026 13:45", "marketing", "Phê duyệt chương trình khuyến mãi KM001 (Mộc Coffee) và KM002 (Lumi Fashion)."),
            ("22/11/2026 10:15", "lease", "Tiếp nhận 15 hồ sơ đăng ký thuê mặt bằng mới (DK001..DK015)."),
            ("24/11/2026 11:30", "lease", "Trình duyệt hợp đồng vượt ngưỡng 500 triệu HD004 lên Giám đốc BQL."),
            ("25/11/2026 15:00", "manager", "Phê duyệt hợp đồng HD005 cho Lumi Fashion."),
            ("26/11/2026 09:00", "cskh", "Tiếp nhận 18 phiếu yêu cầu bảo trì kỹ thuật từ các gian hàng."),
            ("27/11/2026 14:20", "fmcoord", "Điều phối kỹ thuật viên xử lý sự cố điện/nước/điều hòa."),
            ("28/11/2026 10:40", "bill", "Thu đủ tiền cọc hợp đồng HD006 (K3 - Nắng Studio)."),
            ("28/11/2026 16:15", "supervisor", "Nghiệm thu hoàn tất phiếu bảo trì YC006 và YC007."),
            ("29/11/2026 11:00", "cskh", "Xử lý phản ánh dịch vụ và đánh giá cửa hàng từ khách tham quan."),
            ("30/11/2026 08:30", "tech", "Hoàn tất chốt chỉ số điện nước kỳ 2026-11 cho 120+ gian đang hoạt động."),
            ("30/11/2026 10:00", "bill", "Phát hành đồng loạt hóa đơn kỳ 2026-11 (INV001..INV125)."),
            ("30/11/2026 13:30", "bill", "Ghi nhận phiếu thu PT001 (K1 - 5.000.000đ) và PT002 (K2 - 6.050.000đ)."),
            ("30/11/2026 15:00", "bill", "Đối chiếu 15 thông báo chuyển khoản (XN001..XN015) từ cổng Người thuê."),
            ("30/11/2026 16:30", "bill", "Hoàn tác 5 phiếu thu nhập trùng (PTV001..PTV005) có lưu vết lý do."),
            ("30/11/2026 17:00", "admin", "Xuất báo cáo tổng hợp BC1–BC5 đối chiếu cuối kỳ 11/2026."),
            ("30/11/2026 17:30", "admin", "Kiểm toán toàn vẹn khóa ngoại SQLite 3NF (25 bảng — 0 lỗi)."),
        ]
        for dt_s, role_s, msg_s in audit_entries:
            ops_repo.add_audit_log(AuditLogEntry(dt_s, role_s, msg_s))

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

