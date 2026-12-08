"""[Module TV1 - DAL] Parameterized SQLite Repositories for Spaces, Map, Tenants & Leases."""
from __future__ import annotations

import sqlite3

from ..domain.entities_leasing import Lease, LeaseItem, LeaseRequest, MapUnit, RenewalRequest, Space, Tenant
from ..domain.exceptions import DataAccessException
from ..domain.interfaces import ILeaseRepository, ISpaceRepository, ITenantRepository
from .db_connection import DatabaseManager


class SqliteSpaceRepository(ISpaceRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _to_space(row: sqlite3.Row) -> Space:
        return Space(
            space_id=row["id"],
            floor=row["floor"],
            zone=row["zone"],
            kind=row["kind"],
            area=row["area"],
            rate=row["rate"],
            off=bool(row["is_off"]),
            map_key=row["map_key"],
        )

    @staticmethod
    def _to_map_unit(row: sqlite3.Row) -> MapUnit:
        return MapUnit(
            key=row["unit_key"],
            floor=row["floor"],
            zone=row["zone"],
            kind=row["kind"],
            x=row["x"],
            y=row["y"],
            w=row["w"],
            h=row["h"],
            label=row["label"],
            space_id=row["space_id"],
        )

    def list_spaces(self) -> list[Space]:
        rows = self._db.get_connection().execute("SELECT * FROM spaces ORDER BY floor, id").fetchall()
        return [self._to_space(r) for r in rows]

    def get_space(self, space_id: str) -> Space | None:
        row = self._db.get_connection().execute("SELECT * FROM spaces WHERE id = ?", (space_id,)).fetchone()
        return self._to_space(row) if row else None

    def save_space(self, space: Space) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO spaces (id, floor, zone, kind, area, rate, is_off, map_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    floor = excluded.floor,
                    zone = excluded.zone,
                    kind = excluded.kind,
                    area = excluded.area,
                    rate = excluded.rate,
                    is_off = excluded.is_off,
                    map_key = excluded.map_key
                """,
                (space.id, space.floor, space.zone, space.kind.value, space.area, space.rate, int(space.off), space.map_key),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu gian hàng {space.id}: {exc}") from exc

    def delete_space(self, space_id: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM spaces WHERE id = ?", (space_id,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa gian hàng {space_id}: {exc}") from exc

    def list_map_units(self) -> list[MapUnit]:
        rows = self._db.get_connection().execute("SELECT * FROM map_units ORDER BY floor, unit_key").fetchall()
        return [self._to_map_unit(r) for r in rows]

    def get_map_unit(self, unit_key: str) -> MapUnit | None:
        row = self._db.get_connection().execute("SELECT * FROM map_units WHERE unit_key = ?", (unit_key,)).fetchone()
        return self._to_map_unit(row) if row else None

    def save_map_unit(self, unit: MapUnit) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO map_units (unit_key, floor, zone, kind, x, y, w, h, label, space_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(unit_key) DO UPDATE SET
                    floor = excluded.floor,
                    zone = excluded.zone,
                    kind = excluded.kind,
                    x = excluded.x,
                    y = excluded.y,
                    w = excluded.w,
                    h = excluded.h,
                    label = excluded.label,
                    space_id = excluded.space_id
                """,
                (unit.key, unit.floor, unit.zone, unit.kind, unit.x, unit.y, unit.w, unit.h, unit.label, unit.space_id),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu vị trí sơ đồ {unit.key}: {exc}") from exc


class SqliteTenantRepository(ITenantRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _to_tenant(row: sqlite3.Row) -> Tenant:
        return Tenant(
            tenant_id=row["id"],
            name=row["name"],
            tax=row["tax_code"],
            industry=row["industry"],
            email=row["email"],
            registered_name=row["registered_name"],
            address=row["address"],
            rep_name=row["rep_name"],
            rep_title=row["rep_title"],
            rep_phone=row["rep_phone"],
            rep_email=row["rep_email"],
            contact_name=row["contact_name"],
            contact_title=row["contact_title"],
            phone=row["phone"],
            contact_address=row["contact_address"],
            emergency_phone=row["emergency_phone"],
            inactive=bool(row["inactive"]),
        )

    def list_tenants(self) -> list[Tenant]:
        rows = self._db.get_connection().execute("SELECT * FROM tenants ORDER BY id").fetchall()
        return [self._to_tenant(r) for r in rows]

    def get_tenant(self, tenant_id: str) -> Tenant | None:
        row = self._db.get_connection().execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
        return self._to_tenant(row) if row else None

    def find_by_tax_code(self, tax_code: str) -> Tenant | None:
        row = self._db.get_connection().execute("SELECT * FROM tenants WHERE tax_code = ?", (tax_code,)).fetchone()
        return self._to_tenant(row) if row else None

    def save_tenant(self, tenant: Tenant) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO tenants (
                    id, name, tax_code, industry, email, registered_name, address,
                    rep_name, rep_title, rep_phone, rep_email,
                    contact_name, contact_title, phone, contact_address, emergency_phone, inactive
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    tax_code = excluded.tax_code,
                    industry = excluded.industry,
                    email = excluded.email,
                    registered_name = excluded.registered_name,
                    address = excluded.address,
                    rep_name = excluded.rep_name,
                    rep_title = excluded.rep_title,
                    rep_phone = excluded.rep_phone,
                    rep_email = excluded.rep_email,
                    contact_name = excluded.contact_name,
                    contact_title = excluded.contact_title,
                    phone = excluded.phone,
                    contact_address = excluded.contact_address,
                    emergency_phone = excluded.emergency_phone,
                    inactive = excluded.inactive
                """,
                (
                    tenant.id, tenant.name, tenant.tax, tenant.industry, tenant.email,
                    tenant.registered_name, tenant.address, tenant.rep_name, tenant.rep_title,
                    tenant.rep_phone, tenant.rep_email, tenant.contact_name, tenant.contact_title,
                    tenant.phone, tenant.contact_address, tenant.emergency_phone, int(tenant.inactive),
                ),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu khách thuê {tenant.id}: {exc}") from exc

    def delete_tenant(self, tenant_id: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa khách thuê {tenant_id}: {exc}") from exc


class SqliteLeaseRepository(ILeaseRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def _load_items_map(self, lease_ids: list[str] | None = None) -> dict[str, list[LeaseItem]]:
        conn = self._db.get_connection()
        if lease_ids is not None and len(lease_ids) == 1:
            rows = conn.execute("SELECT * FROM lease_items WHERE lease_id = ? ORDER BY space_id", (lease_ids[0],)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM lease_items ORDER BY lease_id, space_id").fetchall()
        grouped: dict[str, list[LeaseItem]] = {}
        for r in rows:
            grouped.setdefault(r["lease_id"], []).append(
                LeaseItem(r["space_id"], r["area_snapshot"], r["monthly_rent_snapshot"])
            )
        return grouped

    @staticmethod
    def _to_lease(row: sqlite3.Row, items: list[LeaseItem]) -> Lease:
        return Lease(
            lease_id=row["id"],
            tenant_id=row["tenant_id"],
            start=row["start_date"],
            end=row["end_date"],
            items=items,
            status=row["status"],
            policy=row["policy_code"],
            deposit=row["deposit_held"],
            deposit_refunded=row["deposit_refunded"],
            deposit_received_at=row["deposit_received_at"],
            received=row["received_date"],
            returned=row["returned_date"],
            closed_at=row["closed_at"],
            approval_reply=row["approval_reply"],
            cancel_reason=row["cancel_reason"],
            revision=row["revision"],
        )

    def list_leases(self) -> list[Lease]:
        rows = self._db.get_connection().execute("SELECT * FROM leases ORDER BY id").fetchall()
        items_map = self._load_items_map()
        return [self._to_lease(r, items_map.get(r["id"], [])) for r in rows]

    def get_lease(self, lease_id: str) -> Lease | None:
        row = self._db.get_connection().execute("SELECT * FROM leases WHERE id = ?", (lease_id,)).fetchone()
        if not row:
            return None
        items_map = self._load_items_map([lease_id])
        return self._to_lease(row, items_map.get(lease_id, []))

    def save_lease(self, lease: Lease) -> None:
        conn = self._db.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO leases (
                    id, tenant_id, start_date, end_date, status, policy_code,
                    deposit_held, deposit_refunded, deposit_received_at,
                    received_date, returned_date, closed_at, approval_reply, cancel_reason, revision
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    tenant_id = excluded.tenant_id,
                    start_date = excluded.start_date,
                    end_date = excluded.end_date,
                    status = excluded.status,
                    policy_code = excluded.policy_code,
                    deposit_held = excluded.deposit_held,
                    deposit_refunded = excluded.deposit_refunded,
                    deposit_received_at = excluded.deposit_received_at,
                    received_date = excluded.received_date,
                    returned_date = excluded.returned_date,
                    closed_at = excluded.closed_at,
                    approval_reply = excluded.approval_reply,
                    cancel_reason = excluded.cancel_reason,
                    revision = excluded.revision
                """,
                (
                    lease.id, lease.tenant, lease.start, lease.end, lease.status.value, lease.policy,
                    lease.deposit, lease.deposit_refunded, lease.deposit_received_at,
                    lease.received, lease.returned, lease.closed_at, lease.approval_reply,
                    lease.cancel_reason, lease.revision,
                ),
            )
            conn.execute("DELETE FROM lease_items WHERE lease_id = ?", (lease.id,))
            for it in lease.items:
                conn.execute(
                    "INSERT INTO lease_items (lease_id, space_id, area_snapshot, monthly_rent_snapshot) VALUES (?, ?, ?, ?)",
                    (lease.id, it.space, it.area, it.rent),
                )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu hợp đồng {lease.id}: {exc}") from exc

    def delete_lease(self, lease_id: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM leases WHERE id = ?", (lease_id,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa hợp đồng {lease_id}: {exc}") from exc

    def list_requests(self) -> list[LeaseRequest]:
        rows = self._db.get_connection().execute("SELECT * FROM lease_requests ORDER BY id").fetchall()
        return [
            LeaseRequest(
                r["id"], r["space_id"], r["brand_name"], r["industry"], r["contact_name"],
                r["email"], r["phone"], r["expected_date"], r["detail"], r["status"], r["reply"], r["lease_id"],
            )
            for r in rows
        ]

    def get_request(self, request_id: str) -> LeaseRequest | None:
        r = self._db.get_connection().execute("SELECT * FROM lease_requests WHERE id = ?", (request_id,)).fetchone()
        if not r:
            return None
        return LeaseRequest(
            r["id"], r["space_id"], r["brand_name"], r["industry"], r["contact_name"],
            r["email"], r["phone"], r["expected_date"], r["detail"], r["status"], r["reply"], r["lease_id"],
        )

    def save_request(self, req: LeaseRequest) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO lease_requests (
                    id, space_id, brand_name, industry, contact_name, email, phone, expected_date, detail, status, reply, lease_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    reply = excluded.reply,
                    lease_id = excluded.lease_id
                """,
                (req.id, req.space, req.name, req.industry, req.contact, req.email, req.phone, req.date, req.detail, req.status, req.reply, req.lease_id),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu hồ sơ đăng ký {req.id}: {exc}") from exc

    def list_renewals(self) -> list[RenewalRequest]:
        rows = self._db.get_connection().execute("SELECT * FROM renewal_requests ORDER BY id").fetchall()
        return [
            RenewalRequest(r["id"], r["lease_id"], r["tenant_id"], r["request_type"], r["target_date"], r["detail"], r["status"], r["reply"])
            for r in rows
        ]

    def get_renewal(self, renewal_id: str) -> RenewalRequest | None:
        r = self._db.get_connection().execute("SELECT * FROM renewal_requests WHERE id = ?", (renewal_id,)).fetchone()
        if not r:
            return None
        return RenewalRequest(r["id"], r["lease_id"], r["tenant_id"], r["request_type"], r["target_date"], r["detail"], r["status"], r["reply"])

    def save_renewal(self, renewal: RenewalRequest) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO renewal_requests (id, lease_id, tenant_id, request_type, target_date, detail, status, reply)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    reply = excluded.reply
                """,
                (renewal.id, renewal.lease, renewal.tenant, renewal.type, renewal.date, renewal.detail, renewal.status, renewal.reply),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu yêu cầu hợp đồng {renewal.id}: {exc}") from exc
