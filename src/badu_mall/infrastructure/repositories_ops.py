"""[Shared & Operations - DAL] Parameterized SQLite Repositories for Auth, Tickets, Marketing, Inbox & Audit."""
from __future__ import annotations

import json
import sqlite3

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
from ..domain.exceptions import DataAccessException
from ..domain.interfaces import IOperationsRepository, IUserRepository
from .db_connection import DatabaseManager


class SqliteUserRepository(IUserRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _to_user(row: sqlite3.Row) -> UserAccount:
        return UserAccount(
            user_id=row["id"],
            username=row["username"],
            password_hash=row["password_hash"],
            salt=row["salt"],
            role=row["role"],
            display_name=row["display_name"],
            tenant_id=row["tenant_id"],
            technician_name=row["technician_name"],
            active=bool(row["active"]),
        )

    def list_users(self) -> list[UserAccount]:
        rows = self._db.get_connection().execute("SELECT * FROM users ORDER BY id").fetchall()
        return [self._to_user(r) for r in rows]

    def get_by_username(self, username: str) -> UserAccount | None:
        r = self._db.get_connection().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return self._to_user(r) if r else None

    def get_by_tenant(self, tenant_id: str) -> UserAccount | None:
        r = self._db.get_connection().execute("SELECT * FROM users WHERE tenant_id = ? AND role = 'tenant'", (tenant_id,)).fetchone()
        return self._to_user(r) if r else None

    def save_user(self, user: UserAccount) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO users (id, username, password_hash, salt, role, display_name, tenant_id, technician_name, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    password_hash = excluded.password_hash,
                    salt = excluded.salt,
                    role = excluded.role,
                    display_name = excluded.display_name,
                    tenant_id = excluded.tenant_id,
                    technician_name = excluded.technician_name,
                    active = excluded.active
                """,
                (
                    user.id, user.username, user.password_hash, user.salt, user.role.value,
                    user.display_name, user.tenant_id, user.technician_name, int(user.active),
                ),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu người dùng {user.username}: {exc}") from exc


class SqliteOperationsRepository(IOperationsRepository):
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def _load_ticket_history(self, ticket_id: str | None = None) -> dict[str, list[TicketHistoryEntry]]:
        conn = self._db.get_connection()
        if ticket_id:
            rows = conn.execute("SELECT * FROM ticket_history WHERE ticket_id = ? ORDER BY id ASC", (ticket_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM ticket_history ORDER BY ticket_id, id ASC").fetchall()
        grouped: dict[str, list[TicketHistoryEntry]] = {}
        for r in rows:
            grouped.setdefault(r["ticket_id"], []).append(
                TicketHistoryEntry(r["at_time"], r["person"], r["status"], r["detail"])
            )
        return grouped

    @staticmethod
    def _to_ticket(r: sqlite3.Row, history: list[TicketHistoryEntry]) -> MaintenanceTicket:
        return MaintenanceTicket(
            ticket_id=r["id"],
            tenant_id=r["tenant_id"],
            space_id=r["space_id"],
            subject=r["subject"],
            detail=r["detail"],
            category=r["category"],
            priority=r["priority"],
            status=r["status"],
            reply=r["reply"],
            receiver=r["receiver"],
            coordinator=r["coordinator"],
            technician=r["technician"],
            supervisor=r["supervisor"],
            history=history,
        )

    def list_tickets(self) -> list[MaintenanceTicket]:
        rows = self._db.get_connection().execute("SELECT * FROM maintenance_tickets ORDER BY id").fetchall()
        hist_map = self._load_ticket_history()
        return [self._to_ticket(r, hist_map.get(r["id"], [])) for r in rows]

    def get_ticket(self, ticket_id: str) -> MaintenanceTicket | None:
        r = self._db.get_connection().execute("SELECT * FROM maintenance_tickets WHERE id = ?", (ticket_id,)).fetchone()
        if not r:
            return None
        hist_map = self._load_ticket_history(ticket_id)
        return self._to_ticket(r, hist_map.get(ticket_id, []))

    def save_ticket(self, ticket: MaintenanceTicket) -> None:
        conn = self._db.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO maintenance_tickets (
                    id, tenant_id, space_id, subject, detail, category, priority,
                    status, reply, receiver, coordinator, technician, supervisor
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    reply = excluded.reply,
                    receiver = excluded.receiver,
                    coordinator = excluded.coordinator,
                    technician = excluded.technician,
                    supervisor = excluded.supervisor
                """,
                (
                    ticket.id, ticket.tenant, ticket.space, ticket.subject, ticket.detail,
                    ticket.category, ticket.priority.value, ticket.status.value, ticket.reply,
                    ticket.receiver, ticket.coordinator, ticket.technician, ticket.supervisor,
                ),
            )
            conn.execute("DELETE FROM ticket_history WHERE ticket_id = ?", (ticket.id,))
            for h in ticket.history:
                conn.execute(
                    "INSERT INTO ticket_history (ticket_id, at_time, person, status, detail) VALUES (?, ?, ?, ?, ?)",
                    (ticket.id, h.at, h.person, h.status.value, h.detail),
                )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu phiếu bảo trì {ticket.id}: {exc}") from exc

    def list_promos(self) -> list[Promotion]:
        rows = self._db.get_connection().execute("SELECT * FROM promotions ORDER BY id").fetchall()
        return [
            Promotion(r["id"], r["tenant_id"], r["title"], r["detail"], r["end_date"], r["status"], r["space_id"], r["reply"], r["revision"])
            for r in rows
        ]

    def get_promo(self, promo_id: str) -> Promotion | None:
        r = self._db.get_connection().execute("SELECT * FROM promotions WHERE id = ?", (promo_id,)).fetchone()
        if not r:
            return None
        return Promotion(r["id"], r["tenant_id"], r["title"], r["detail"], r["end_date"], r["status"], r["space_id"], r["reply"], r["revision"])

    def save_promo(self, promo: Promotion) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO promotions (id, tenant_id, space_id, title, detail, end_date, status, reply, revision)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    space_id = excluded.space_id,
                    title = excluded.title,
                    detail = excluded.detail,
                    end_date = excluded.end_date,
                    status = excluded.status,
                    reply = excluded.reply,
                    revision = excluded.revision
                """,
                (promo.id, promo.tenant, promo.space_id, promo.title, promo.detail, promo.end, promo.status.value, promo.reply, promo.revision),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu ưu đãi {promo.id}: {exc}") from exc

    def list_events(self) -> list[MallEvent]:
        rows = self._db.get_connection().execute("SELECT * FROM mall_events ORDER BY id").fetchall()
        return [
            MallEvent(r["id"], r["title"], r["event_date"], r["place"], r["detail"], r["capacity"], r["status"], r["cancel_reason"])
            for r in rows
        ]

    def get_event(self, event_id: str) -> MallEvent | None:
        r = self._db.get_connection().execute("SELECT * FROM mall_events WHERE id = ?", (event_id,)).fetchone()
        if not r:
            return None
        return MallEvent(r["id"], r["title"], r["event_date"], r["place"], r["detail"], r["capacity"], r["status"], r["cancel_reason"])

    def save_event(self, ev: MallEvent) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO mall_events (id, title, event_date, place, detail, capacity, status, cancel_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    event_date = excluded.event_date,
                    place = excluded.place,
                    detail = excluded.detail,
                    capacity = excluded.capacity,
                    status = excluded.status,
                    cancel_reason = excluded.cancel_reason
                """,
                (ev.id, ev.title, ev.date, ev.place, ev.detail, ev.capacity, ev.status.value, ev.cancel_reason),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu sự kiện {ev.id}: {exc}") from exc

    def delete_event(self, event_id: str) -> None:
        try:
            self._db.get_connection().execute("DELETE FROM mall_events WHERE id = ?", (event_id,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi xóa sự kiện {event_id}: {exc}") from exc

    def list_registrations(self) -> list[EventRegistration]:
        rows = self._db.get_connection().execute("SELECT * FROM event_registrations ORDER BY id").fetchall()
        return [EventRegistration(r["id"], r["event_id"], r["visitor_name"], r["email"]) for r in rows]

    def save_registration(self, reg: EventRegistration) -> None:
        try:
            self._db.get_connection().execute(
                "INSERT INTO event_registrations (id, event_id, visitor_name, email) VALUES (?, ?, ?, ?)",
                (reg.id, reg.event, reg.name, reg.email),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu đăng ký sự kiện {reg.id}: {exc}") from exc

    def list_feedback(self) -> list[VisitorFeedback]:
        rows = self._db.get_connection().execute("SELECT * FROM visitor_feedback ORDER BY id").fetchall()
        return [
            VisitorFeedback(
                r["id"], r["visitor_name"], r["email"], r["feedback_type"], r["space_id"],
                r["rating"], r["detail"], r["status"], r["reply"], json.loads(r["history_json"] or "[]"),
            )
            for r in rows
        ]

    def get_feedback(self, feedback_id: str) -> VisitorFeedback | None:
        r = self._db.get_connection().execute("SELECT * FROM visitor_feedback WHERE id = ?", (feedback_id,)).fetchone()
        if not r:
            return None
        return VisitorFeedback(
            r["id"], r["visitor_name"], r["email"], r["feedback_type"], r["space_id"],
            r["rating"], r["detail"], r["status"], r["reply"], json.loads(r["history_json"] or "[]"),
        )

    def save_feedback(self, fb: VisitorFeedback) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO visitor_feedback (id, visitor_name, email, feedback_type, space_id, rating, detail, status, reply, history_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    reply = excluded.reply,
                    history_json = excluded.history_json
                """,
                (
                    fb.id, fb.name, fb.email, fb.type, fb.space, fb.rating, fb.detail,
                    fb.status.value, fb.reply, json.dumps(list(fb.history), ensure_ascii=False),
                ),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu phản ánh {fb.id}: {exc}") from exc

    def list_notices(self) -> list[MallNotice]:
        rows = self._db.get_connection().execute("SELECT * FROM mall_notices ORDER BY notice_date DESC, id DESC").fetchall()
        return [
            MallNotice(r["id"], r["title"], r["detail"], r["target"], r["notice_date"], bool(r["withdrawn"]), r["reason"])
            for r in rows
        ]

    def get_notice(self, notice_id: str) -> MallNotice | None:
        r = self._db.get_connection().execute("SELECT * FROM mall_notices WHERE id = ?", (notice_id,)).fetchone()
        if not r:
            return None
        return MallNotice(r["id"], r["title"], r["detail"], r["target"], r["notice_date"], bool(r["withdrawn"]), r["reason"])

    def save_notice(self, notice: MallNotice) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO mall_notices (id, title, detail, target, notice_date, withdrawn, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    withdrawn = excluded.withdrawn,
                    reason = excluded.reason
                """,
                (notice.id, notice.title, notice.detail, notice.target, notice.date, int(notice.withdrawn), notice.reason),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi lưu thông báo {notice.id}: {exc}") from exc

    def list_inbox(self, recipient: str | None = None) -> list[InboxNotification]:
        conn = self._db.get_connection()
        if recipient:
            rows = conn.execute("SELECT * FROM inbox_notifications WHERE recipient = ? ORDER BY created_at DESC", (recipient,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM inbox_notifications ORDER BY created_at DESC").fetchall()
        return [
            InboxNotification(
                r["recipient"], r["note_key"], r["title"], r["detail"], r["dest"],
                r["tag"], r["ref_id"], r["actor"], bool(r["is_read"]), r["created_at"],
            )
            for r in rows
        ]

    def upsert_inbox(self, note: InboxNotification) -> None:
        try:
            self._db.get_connection().execute(
                """
                INSERT INTO inbox_notifications (recipient, note_key, title, detail, dest, tag, ref_id, actor, is_read, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(recipient, note_key) DO UPDATE SET
                    title = excluded.title,
                    detail = excluded.detail,
                    dest = excluded.dest,
                    tag = excluded.tag,
                    ref_id = excluded.ref_id,
                    actor = excluded.actor,
                    is_read = excluded.is_read
                """,
                (note.recipient, note.key, note.title, note.detail, note.dest, note.tag, note.ref, note.actor, int(note.read), note.at),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi cập nhật hộp thông báo: {exc}") from exc

    def mark_inbox_read(self, recipient: str, note_key: str | None = None) -> None:
        conn = self._db.get_connection()
        try:
            if note_key:
                conn.execute("UPDATE inbox_notifications SET is_read = 1 WHERE recipient = ? AND note_key = ?", (recipient, note_key))
            else:
                conn.execute("UPDATE inbox_notifications SET is_read = 1 WHERE recipient = ?", (recipient,))
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi đánh dấu đã đọc: {exc}") from exc

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogEntry]:
        rows = self._db.get_connection().execute(
            "SELECT created_at, role_name, message FROM audit_logs ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [AuditLogEntry(r["created_at"], r["role_name"], r["message"]) for r in rows]

    def add_audit_log(self, entry: AuditLogEntry) -> None:
        try:
            self._db.get_connection().execute(
                "INSERT INTO audit_logs (created_at, role_name, message) VALUES (?, ?, ?)",
                (entry.date, entry.role, entry.msg),
            )
        except sqlite3.Error as exc:
            raise DataAccessException(f"Lỗi ghi nhật ký: {exc}") from exc
