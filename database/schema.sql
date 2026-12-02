-- BaDu Mall Management System - 3NF Relational Schema (SQLite)
-- Covers TV1 (Leasing & Spatial Map), TV2 (Billing, Metering, Receipts & Finance), and Shared Operations.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tax_code TEXT NOT NULL UNIQUE,
    industry TEXT NOT NULL,
    email TEXT NOT NULL,
    registered_name TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    rep_name TEXT NOT NULL DEFAULT '',
    rep_title TEXT NOT NULL DEFAULT '',
    rep_phone TEXT NOT NULL DEFAULT '',
    rep_email TEXT NOT NULL DEFAULT '',
    contact_name TEXT NOT NULL DEFAULT '',
    contact_title TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    contact_address TEXT NOT NULL DEFAULT '',
    emergency_phone TEXT NOT NULL DEFAULT '',
    inactive INTEGER NOT NULL DEFAULT 0 CHECK (inactive IN (0, 1))
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN (
        'admin', 'manager', 'lease', 'bill', 'cskh',
        'fmcoord', 'tech', 'supervisor', 'marketing', 'tenant'
    )),
    display_name TEXT NOT NULL DEFAULT '',
    tenant_id TEXT REFERENCES tenants(id) ON DELETE SET NULL,
    technician_name TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS spaces (
    id TEXT PRIMARY KEY,
    floor INTEGER NOT NULL CHECK (floor BETWEEN 1 AND 5),
    zone TEXT NOT NULL CHECK (zone IN ('A', 'B', 'C')),
    kind TEXT NOT NULL CHECK (kind IN ('retail', 'food', 'anchor', 'kiosk')),
    area REAL NOT NULL CHECK (area > 0),
    rate INTEGER NOT NULL CHECK (rate >= 0),
    is_off INTEGER NOT NULL DEFAULT 0 CHECK (is_off IN (0, 1)),
    map_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS map_units (
    unit_key TEXT PRIMARY KEY,
    floor INTEGER NOT NULL CHECK (floor BETWEEN 1 AND 5),
    zone TEXT NOT NULL CHECK (zone IN ('A', 'B', 'C')),
    kind TEXT NOT NULL CHECK (kind IN (
        'retail', 'food', 'anchor', 'kiosk', 'reserve',
        'lift', 'escalator', 'wc', 'exit', 'info', 'atm', 'family', 'service'
    )),
    x REAL NOT NULL CHECK (x >= 0),
    y REAL NOT NULL CHECK (y >= 0),
    w REAL NOT NULL CHECK (w > 0),
    h REAL NOT NULL CHECK (h > 0),
    label TEXT NOT NULL DEFAULT '',
    space_id TEXT UNIQUE REFERENCES spaces(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS leases (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'Draft', 'PendingApproval', 'Approved', 'Signed',
        'Active', 'Closing', 'Closed', 'Cancelled'
    )),
    policy_code TEXT NOT NULL DEFAULT 'standard',
    deposit_held INTEGER NOT NULL DEFAULT 0 CHECK (deposit_held >= 0),
    deposit_refunded INTEGER NOT NULL DEFAULT 0 CHECK (deposit_refunded >= 0),
    deposit_received_at TEXT NOT NULL DEFAULT '',
    received_date TEXT NOT NULL DEFAULT '',
    returned_date TEXT NOT NULL DEFAULT '',
    closed_at TEXT NOT NULL DEFAULT '',
    approval_reply TEXT NOT NULL DEFAULT '',
    cancel_reason TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 0,
    CHECK (start_date <= end_date)
);

-- n-n junction table between leases and spaces with historical snapshots
CREATE TABLE IF NOT EXISTS lease_items (
    lease_id TEXT NOT NULL REFERENCES leases(id) ON DELETE CASCADE,
    space_id TEXT NOT NULL REFERENCES spaces(id) ON DELETE RESTRICT,
    area_snapshot REAL NOT NULL CHECK (area_snapshot > 0),
    monthly_rent_snapshot INTEGER NOT NULL CHECK (monthly_rent_snapshot > 0),
    PRIMARY KEY (lease_id, space_id)
);

CREATE TABLE IF NOT EXISTS lease_requests (
    id TEXT PRIMARY KEY,
    space_id TEXT NOT NULL REFERENCES spaces(id) ON DELETE RESTRICT,
    brand_name TEXT NOT NULL,
    industry TEXT NOT NULL,
    contact_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    expected_date TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('Chờ duyệt', 'Đã duyệt', 'Từ chối', 'Đã rút')),
    reply TEXT NOT NULL DEFAULT '',
    lease_id TEXT REFERENCES leases(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS renewal_requests (
    id TEXT PRIMARY KEY,
    lease_id TEXT NOT NULL REFERENCES leases(id) ON DELETE RESTRICT,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    request_type TEXT NOT NULL CHECK (request_type IN ('Gia hạn', 'Trả mặt bằng')),
    target_date TEXT NOT NULL,
    detail TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Mới', 'Đã tiếp nhận', 'Từ chối', 'Đã rút')),
    reply TEXT NOT NULL DEFAULT ''
);

-- TV2: Billing, Metering, Payment Methods, Invoices & Receipts
CREATE TABLE IF NOT EXISTS service_rates (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    e1_rate INTEGER NOT NULL CHECK (e1_rate >= 0),
    e2_rate INTEGER NOT NULL CHECK (e2_rate >= 0),
    e_threshold REAL NOT NULL CHECK (e_threshold >= 0),
    water_rate INTEGER NOT NULL CHECK (water_rate >= 0),
    common_rate INTEGER NOT NULL CHECK (common_rate >= 0),
    tax_rate REAL NOT NULL CHECK (tax_rate >= 0 AND tax_rate <= 1)
);

CREATE TABLE IF NOT EXISTS payment_methods (
    name TEXT PRIMARY KEY,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS meter_readings (
    id TEXT PRIMARY KEY,
    lease_id TEXT NOT NULL REFERENCES leases(id) ON DELETE RESTRICT,
    space_id TEXT NOT NULL REFERENCES spaces(id) ON DELETE RESTRICT,
    kind TEXT NOT NULL CHECK (kind IN ('OPEN', 'PERIOD', 'CLOSE')),
    month TEXT NOT NULL,
    reading_date TEXT NOT NULL,
    e0 REAL NOT NULL CHECK (e0 >= 0),
    e1 REAL NOT NULL CHECK (e1 >= e0),
    w0 REAL NOT NULL CHECK (w0 >= 0),
    w1 REAL NOT NULL CHECK (w1 >= w0),
    corrections_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    lease_id TEXT NOT NULL REFERENCES leases(id) ON DELETE RESTRICT,
    space_id TEXT NOT NULL REFERENCES spaces(id) ON DELETE RESTRICT,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    month TEXT NOT NULL,
    issued_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    billed_from TEXT NOT NULL DEFAULT '',
    billed_to TEXT NOT NULL DEFAULT '',
    discount INTEGER NOT NULL DEFAULT 0 CHECK (discount >= 0),
    tax_rate REAL NOT NULL CHECK (tax_rate >= 0 AND tax_rate <= 1),
    status TEXT NOT NULL CHECK (status IN ('Issued', 'PartialPaid', 'Paid', 'Cancelled')),
    locked INTEGER NOT NULL DEFAULT 0 CHECK (locked IN (0, 1)),
    cancel_reason TEXT NOT NULL DEFAULT '',
    CHECK (due_date >= issued_date)
);

-- Detail table for invoices storing historical unit price snapshots
CREATE TABLE IF NOT EXISTS invoice_lines (
    invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL,
    description TEXT NOT NULL,
    quantity REAL NOT NULL CHECK (quantity >= 0),
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (invoice_id, line_no)
);

CREATE TABLE IF NOT EXISTS receipts (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    receipt_date TEXT NOT NULL,
    method_name TEXT NOT NULL REFERENCES payment_methods(name) ON DELETE RESTRICT,
    reference_code TEXT NOT NULL DEFAULT '',
    claim_id TEXT NOT NULL DEFAULT '',
    voided INTEGER NOT NULL DEFAULT 0 CHECK (voided IN (0, 1)),
    void_reason TEXT NOT NULL DEFAULT '',
    void_at TEXT NOT NULL DEFAULT ''
);

-- n-n junction table between receipts and invoices with allocated amount
CREATE TABLE IF NOT EXISTS receipt_allocations (
    receipt_id TEXT NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE RESTRICT,
    amount INTEGER NOT NULL CHECK (amount > 0),
    PRIMARY KEY (receipt_id, invoice_id)
);

CREATE TABLE IF NOT EXISTS payment_claims (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE RESTRICT,
    amount INTEGER NOT NULL CHECK (amount > 0),
    ref_code TEXT NOT NULL,
    transfer_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Chờ duyệt', 'Đã xác nhận', 'Từ chối', 'Đã rút', 'Đã hoàn tác')),
    reply TEXT NOT NULL DEFAULT '',
    receipt_id TEXT REFERENCES receipts(id) ON DELETE SET NULL
);

-- Shared Operations, Maintenance, Marketing & Notifications
CREATE TABLE IF NOT EXISTS maintenance_tickets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    space_id TEXT NOT NULL REFERENCES spaces(id) ON DELETE RESTRICT,
    subject TEXT NOT NULL,
    detail TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Điện', 'Nước', 'Điều hòa', 'Nội thất', 'Khác')),
    priority TEXT NOT NULL CHECK (priority IN ('Bình thường', 'Cao', 'Khẩn')),
    status TEXT NOT NULL CHECK (status IN (
        'Mới', 'Đã tiếp nhận', 'Đã phân công', 'Đang xử lý',
        'Chờ nghiệm thu', 'Chờ bàn giao', 'Hoàn thành', 'Đã hủy'
    )),
    reply TEXT NOT NULL DEFAULT '',
    receiver TEXT NOT NULL DEFAULT '',
    coordinator TEXT NOT NULL DEFAULT '',
    technician TEXT NOT NULL DEFAULT '',
    supervisor TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ticket_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL REFERENCES maintenance_tickets(id) ON DELETE CASCADE,
    at_time TEXT NOT NULL,
    person TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS promotions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    space_id TEXT REFERENCES spaces(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Chờ duyệt', 'Đã duyệt', 'Từ chối', 'Đã rút', 'Đã ngừng')),
    reply TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS mall_events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    event_date TEXT NOT NULL,
    place TEXT NOT NULL,
    detail TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    status TEXT NOT NULL CHECK (status IN ('Nháp', 'Công khai', 'Đã hủy')),
    cancel_reason TEXT NOT NULL DEFAULT ''
);

-- n-n / registration link between events and visitors
CREATE TABLE IF NOT EXISTS event_registrations (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES mall_events(id) ON DELETE CASCADE,
    visitor_name TEXT NOT NULL,
    email TEXT NOT NULL,
    UNIQUE (event_id, email)
);

CREATE TABLE IF NOT EXISTS visitor_feedback (
    id TEXT PRIMARY KEY,
    visitor_name TEXT NOT NULL,
    email TEXT NOT NULL,
    feedback_type TEXT NOT NULL CHECK (feedback_type IN ('Đánh giá cửa hàng', 'Phản ánh dịch vụ', 'Góp ý chung')),
    space_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    detail TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Mới', 'Đang xử lý', 'Đã xử lý')),
    reply TEXT NOT NULL DEFAULT '',
    history_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS mall_notices (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    target TEXT NOT NULL,
    notice_date TEXT NOT NULL,
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1)),
    reason TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS inbox_notifications (
    recipient TEXT NOT NULL,
    note_key TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    dest TEXT NOT NULL,
    tag TEXT NOT NULL,
    ref_id TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at TEXT NOT NULL,
    PRIMARY KEY (recipient, note_key)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    role_name TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leases_tenant ON leases(tenant_id);
CREATE INDEX IF NOT EXISTS idx_leases_status ON leases(status);
CREATE INDEX IF NOT EXISTS idx_invoices_tenant_month ON invoices(tenant_id, month);
CREATE INDEX IF NOT EXISTS idx_invoices_lease_space ON invoices(lease_id, space_id);
CREATE INDEX IF NOT EXISTS idx_receipts_tenant_date ON receipts(tenant_id, receipt_date);
CREATE INDEX IF NOT EXISTS idx_readings_lease_space ON meter_readings(lease_id, space_id);
CREATE INDEX IF NOT EXISTS idx_tickets_tenant_status ON maintenance_tickets(tenant_id, status);
