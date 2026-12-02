"""Thin FastAPI Presentation Adapter connecting BaDu Mall Web UI to OOP BLL & SQLite."""
from __future__ import annotations

import math
from typing import Any

from fastapi import Body, FastAPI, Header, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from ..application.security import ActorContext
from ..domain.exceptions import BaduException, UnauthorizedRoleException, ValidationException
from ..infrastructure.seed_loader import seed_database_if_empty
from .composition_root import ApplicationContainer, build_application
from .state_serializer import serialize_bootstrap_state


def _parse_int(value: Any, label: str, field: str | None = None) -> int:
    if isinstance(value, bool) or value is None or str(value).strip() == "":
        raise ValidationException(f"{label} phải là số nguyên hợp lệ.", field=field)
    try:
        num = float(str(value).strip())
    except (ValueError, TypeError) as exc:
        raise ValidationException(f"{label} phải là số nguyên hợp lệ.", field=field) from exc
    if not math.isfinite(num) or not num.is_integer():
        raise ValidationException(f"{label} phải là số nguyên.", field=field)
    return int(num)


def _parse_float(value: Any, label: str, field: str | None = None) -> float:
    if isinstance(value, bool) or value is None or str(value).strip() == "":
        raise ValidationException(f"{label} phải là số hợp lệ.", field=field)
    try:
        num = float(str(value).strip())
    except (ValueError, TypeError) as exc:
        raise ValidationException(f"{label} phải là số hợp lệ.", field=field) from exc
    if not math.isfinite(num):
        raise ValidationException(f"{label} phải là số hợp lệ.", field=field)
    return num


def create_app(container: ApplicationContainer | None = None) -> FastAPI:
    c = container or build_application()
    app = FastAPI(title="BaDu Mall Management System API", version=c.settings.version)

    @app.middleware("http")
    async def no_store_api_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/") or request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.exception_handler(BaduException)
    async def badu_exception_handler(_req: Request, exc: BaduException) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content={"error": exc.message, "field": exc.field, "code": exc.code})

    @app.exception_handler(Exception)
    async def fallback_exception_handler(_req: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=500, content={"error": "Lỗi xử lý hệ thống.", "code": "INTERNAL_ERROR"})

    def require_actor(x_auth_token: str | None) -> ActorContext:
        actor = c.auth_service.resolve_token(x_auth_token)
        if not actor:
            raise UnauthorizedRoleException("Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")
        return actor

    # --- UI Static Files ---
    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(c.settings.frontend_dir / "index.html")

    if c.settings.frontend_dir.exists():
        app.mount("/static", StaticFiles(directory=str(c.settings.frontend_dir)), name="static")

    # --- Bootstrap & Auth ---
    @app.get("/api/bootstrap")
    def get_bootstrap() -> dict:
        return serialize_bootstrap_state(c)

    @app.post("/api/auth/staff-login")
    def staff_login(payload: dict[str, Any] = Body(...)) -> dict:
        sess = c.auth_service.login_staff(payload.get("username", ""), payload.get("password", ""))
        return {
            "token": sess.token,
            "role": sess.role,
            "username": sess.username,
            "displayName": sess.display_name,
            "technicianName": sess.technician_name,
        }

    @app.post("/api/auth/tenant-login")
    def tenant_login(payload: dict[str, Any] = Body(...)) -> dict:
        sess = c.auth_service.login_tenant(payload.get("tenantId", ""), payload.get("password", ""))
        return {
            "token": sess.token,
            "role": sess.role,
            "username": sess.username,
            "displayName": sess.display_name,
            "tenantId": sess.tenant_id,
        }

    @app.post("/api/auth/logout")
    def logout(x_auth_token: str | None = Header(default=None)) -> dict:
        c.auth_service.logout(x_auth_token)
        return {"ok": True}

    @app.get("/api/auth/session")
    def check_session(x_auth_token: str | None = Header(default=None)) -> dict:
        actor = c.auth_service.resolve_token(x_auth_token)
        if not actor:
            return {"valid": False, "role": None, "username": None, "tenantId": None}
        return {"valid": True, "role": actor.role, "username": actor.username, "tenantId": actor.tenant_id}

    @app.post("/api/inbox/mark-read")
    def mark_inbox_read(payload: dict[str, Any] = Body(...)) -> dict:
        recipient = str(payload.get("recipient", "")).strip()
        note_key = payload.get("key")
        items = payload.get("items")
        if recipient:
            c.operations_service.mark_inbox_read(recipient, note_key, items=items if isinstance(items, list) else None)
        return serialize_bootstrap_state(c)

    # --- TV1: Spaces, Map, Tenants, Leases, Handover, Applications, Renewals ---
    @app.post("/api/map-units/{unit_key}/space")
    def save_map_space(unit_key: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.save_map_space(
            actor, unit_key, payload.get("code", ""), payload.get("kind", "retail"),
            _parse_float(payload.get("area"), "Diện tích", "v5area"),
            _parse_int(payload.get("rate"), "Đơn giá", "v5rate"),
            bool(payload.get("off", False)),
            payload.get("label", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/spaces/{space_id}/toggle-off")
    def toggle_space_off(space_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.toggle_space_off(actor, space_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.delete("/api/spaces/{space_id}")
    def delete_space(space_id: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.delete_space(actor, space_id, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/tenants")
    def save_tenant(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.save_tenant(actor, payload)
        return serialize_bootstrap_state(c)

    @app.put("/api/tenant/profile")
    def update_tenant_profile(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.update_tenant_profile(actor, payload)
        return serialize_bootstrap_state(c)

    @app.post("/api/tenants/{tenant_id}/toggle-active")
    def toggle_tenant_active(tenant_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.toggle_tenant_active(actor, tenant_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.delete("/api/tenants/{tenant_id}")
    def delete_tenant(tenant_id: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.delete_tenant(actor, tenant_id, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/leases")
    def save_draft_lease(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.save_draft_lease(
            actor, payload.get("id"), payload.get("tenant", ""), payload.get("start", ""),
            payload.get("end", ""), payload.get("policy", "standard"), list(payload.get("spaces", [])),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/status")
    def change_lease_status(lease_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.change_lease_status(actor, lease_id, payload.get("status", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/return-draft")
    def return_lease(lease_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.return_lease_to_draft(actor, lease_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/cancel")
    def cancel_lease(lease_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.cancel_lease(actor, lease_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.delete("/api/leases/{lease_id}")
    def delete_draft_lease(lease_id: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.delete_draft_lease(actor, lease_id, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/deposit")
    def collect_deposit(lease_id: str, x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.collect_deposit(actor, lease_id)
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/handover")
    def handover(lease_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        raw_readings = payload.get("readings") or {}
        if not isinstance(raw_readings, dict):
            raise ValidationException("Dữ liệu chỉ số bàn giao không hợp lệ.")
        parsed = {
            k: (_parse_float(v.get("e"), f"Điện gian {k}"), _parse_float(v.get("w"), f"Nước gian {k}"))
            for k, v in raw_readings.items()
            if isinstance(v, dict)
        }
        c.leasing_service.handover(actor, lease_id, payload.get("kind", ""), payload.get("date", ""), parsed)
        return serialize_bootstrap_state(c)

    @app.post("/api/leases/{lease_id}/close")
    def close_lease(lease_id: str, x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.settle_and_close_lease(actor, lease_id)
        return serialize_bootstrap_state(c)

    @app.post("/api/public/requests")
    def submit_public_request(payload: dict[str, Any] = Body(...)) -> dict:
        req = c.leasing_service.submit_public_request(payload)
        return {"id": req.id, "state": serialize_bootstrap_state(c)}

    @app.post("/api/public/requests/{request_id}/withdraw")
    def withdraw_public_request(request_id: str, payload: dict[str, Any] = Body(...)) -> dict:
        c.leasing_service.withdraw_public_request(request_id, payload.get("email", ""), payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/applications/{request_id}/process")
    def process_application(request_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.process_application(actor, request_id, payload.get("status", ""), payload.get("reply", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/applications/{request_id}/convert")
    def convert_application(request_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.convert_application_to_lease(actor, request_id, payload.get("tax", ""), payload.get("start", ""), payload.get("end", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/renewals")
    def submit_renewal(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.submit_renewal(actor, payload.get("leaseId", ""), payload.get("type", ""), payload.get("date", ""), payload.get("detail", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/renewals/{renewal_id}/withdraw")
    def withdraw_renewal(renewal_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.withdraw_renewal(actor, renewal_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/renewals/{renewal_id}/process")
    def process_renewal(renewal_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.leasing_service.process_renewal(actor, renewal_id, payload.get("status", ""), payload.get("reply", ""))
        return serialize_bootstrap_state(c)

    # --- TV2: Rates, Methods, Meters, Invoices, Receipts, Claims ---
    @app.put("/api/rates")
    def update_rates(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.update_rates(
            actor,
            _parse_int(payload.get("e1"), "Giá điện bậc 1", "re1"),
            _parse_int(payload.get("e2"), "Giá điện bậc 2", "re2"),
            _parse_float(payload.get("threshold"), "Ngưỡng bậc", "rthreshold"),
            _parse_int(payload.get("water"), "Đơn giá nước", "rwater"),
            _parse_int(payload.get("common"), "Phí chung", "rcommon"),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/methods")
    def add_method(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.add_payment_method(actor, payload.get("name", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/methods/{name}/toggle")
    def toggle_method(name: str, x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.toggle_payment_method(actor, name)
        return serialize_bootstrap_state(c)

    @app.delete("/api/methods/{name}")
    def delete_method(name: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.delete_payment_method(actor, name, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/meters")
    def record_meter(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.record_meter(
            actor, payload.get("lease", ""), payload.get("space", ""), payload.get("month", ""),
            payload.get("date", ""),
            _parse_float(payload.get("e1"), "Chỉ số điện mới", "ne"),
            _parse_float(payload.get("w1"), "Chỉ số nước mới", "nw"),
        )
        return serialize_bootstrap_state(c)

    @app.put("/api/meters/{reading_id}")
    def edit_meter(reading_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.edit_meter(
            actor, reading_id, payload.get("date", ""),
            _parse_float(payload.get("e1"), "Chỉ số điện mới", "meElectric"),
            _parse_float(payload.get("w1"), "Chỉ số nước mới", "meWater"),
            payload.get("reason", ""),
        )
        return serialize_bootstrap_state(c)

    @app.delete("/api/meters/{reading_id}")
    def delete_meter(reading_id: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.delete_meter(actor, reading_id, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/invoices")
    def issue_invoice(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.issue_invoice(
            actor, payload.get("lease", ""), payload.get("space", ""),
            payload.get("month", ""),
            _parse_int(payload.get("discount", 0), "Giảm giá", "disc"),
            payload.get("due", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/invoices/{invoice_id}/cancel")
    def cancel_invoice(invoice_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.cancel_invoice(actor, invoice_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/receipts")
    def create_receipt(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        raw_alloc = payload.get("alloc") or []
        if not isinstance(raw_alloc, list):
            raise ValidationException("Danh sách phân bổ hóa đơn không hợp lệ.")
        allocs = [
            (str(a.get("id", "")), _parse_int(a.get("amount"), f"Số tiền phân bổ {a.get('id', '')}"))
            for a in raw_alloc
            if isinstance(a, dict)
        ]
        c.billing_service.create_receipt(
            actor, payload.get("tenant", ""), payload.get("method", ""),
            payload.get("date", ""), payload.get("reference", ""), allocs,
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/receipts/{receipt_id}/reverse")
    def reverse_receipt(receipt_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.reverse_receipt(actor, receipt_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/claims")
    def submit_claim(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.submit_payment_claim(
            actor, payload.get("invoice", ""),
            _parse_int(payload.get("amount"), "Số tiền thanh toán", "clAmount"),
            payload.get("ref", ""), payload.get("date", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/claims/{claim_id}/withdraw")
    def withdraw_claim(claim_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.withdraw_payment_claim(actor, claim_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/claims/{claim_id}/process")
    def process_claim(claim_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.billing_service.process_payment_claim(actor, claim_id, payload.get("status", ""), payload.get("reply", ""))
        return serialize_bootstrap_state(c)

    # --- Operations: Maintenance, Promos, Events, Feedback, Notices, Inbox ---
    @app.post("/api/tenant/tickets")
    def create_ticket(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.create_ticket(
            actor, payload.get("space", ""), payload.get("category", ""),
            payload.get("priority", ""), payload.get("subject", ""), payload.get("detail", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/tickets/{ticket_id}/advance")
    def advance_ticket(ticket_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.process_ticket_staff(
            actor, ticket_id, payload.get("stage", ""), payload.get("note", ""),
            payload.get("technician", ""), payload.get("activeTechnician", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/tickets/{ticket_id}/reject-inspection")
    def reject_inspection(ticket_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.reject_ticket_inspection(actor, ticket_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/tickets/{ticket_id}/action")
    def tenant_ticket_action(ticket_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.tenant_ticket_action(actor, ticket_id, payload.get("action", ""), payload.get("note", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/promos")
    def save_promo(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.save_tenant_promo(
            actor, payload.get("id"), payload.get("spaceId", ""),
            payload.get("title", ""), payload.get("detail", ""), payload.get("end", ""),
        )
        return serialize_bootstrap_state(c)

    @app.post("/api/tenant/promos/{promo_id}/withdraw")
    def withdraw_promo(promo_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.withdraw_tenant_promo(actor, promo_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/promos/{promo_id}/moderate")
    def moderate_promo(promo_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.moderate_promo(actor, promo_id, payload.get("status", ""), payload.get("reply", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/promos/{promo_id}/revoke")
    def revoke_promo(promo_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.revoke_promo(actor, promo_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/events")
    def save_event(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.save_event(
            actor, payload.get("id"), payload.get("title", ""), payload.get("date", ""),
            payload.get("place", ""), payload.get("detail", ""),
            _parse_int(payload.get("capacity"), "Sức chứa sự kiện", "evtCap"),
            payload.get("status", "Nháp"),
        )
        return serialize_bootstrap_state(c)

    @app.delete("/api/events/{event_id}")
    def delete_event(event_id: str, reason: str = Query(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.delete_draft_event(actor, event_id, reason)
        return serialize_bootstrap_state(c)

    @app.post("/api/events/{event_id}/cancel")
    def cancel_event(event_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.cancel_event(actor, event_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/public/events/{event_id}/register")
    def register_event(event_id: str, payload: dict[str, Any] = Body(...)) -> dict:
        c.operations_service.register_event(event_id, payload.get("name", ""), payload.get("email", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/notices")
    def create_notice(payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.create_notice(actor, payload.get("target", ""), payload.get("title", ""), payload.get("detail", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/notices/{notice_id}/withdraw")
    def withdraw_notice(notice_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.withdraw_notice(actor, notice_id, payload.get("reason", ""))
        return serialize_bootstrap_state(c)

    @app.post("/api/public/feedback")
    def submit_feedback(payload: dict[str, Any] = Body(...)) -> dict:
        fb = c.operations_service.submit_feedback(
            payload.get("name", ""), payload.get("email", ""), payload.get("type", ""),
            payload.get("space", "TTTM"),
            _parse_int(payload.get("rating", 5), "Đánh giá sao", "fbRate"),
            payload.get("detail", ""),
        )
        return {"id": fb.id, "state": serialize_bootstrap_state(c)}

    @app.post("/api/feedback/{feedback_id}/respond")
    def respond_feedback(feedback_id: str, payload: dict[str, Any] = Body(...), x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        c.operations_service.respond_feedback(actor, feedback_id, payload.get("status", ""), payload.get("reply", ""))
        return serialize_bootstrap_state(c)

    # --- Reports & Export (XLSX / PDF / CSV) ---
    @app.get("/api/reports/{code}")
    def get_report(
        code: str,
        from_date: str = Query("2026-09-01"),
        to_date: str = Query("2026-11-30"),
        at_date: str = Query("2026-11-30"),
        floor: int = Query(0),
        tenant_id: str = Query(""),
        x_auth_token: str | None = Header(default=None),
    ) -> dict:
        actor = require_actor(x_auth_token)
        res = c.report_service.generate(actor, code, from_date, to_date, at_date, floor, tenant_id)
        return {
            "code": res.code,
            "title": res.title,
            "headers": res.headers,
            "rows": res.rows,
            "note": res.note,
            "fromDate": res.from_date,
            "toDate": res.to_date,
            "asOfDate": res.as_of_date,
        }

    @app.get("/api/reports/{code}/export")
    def export_report(
        code: str,
        fmt: str = Query("xlsx"),
        from_date: str = Query("2026-09-01"),
        to_date: str = Query("2026-11-30"),
        at_date: str = Query("2026-11-30"),
        floor: int = Query(0),
        tenant_id: str = Query(""),
        x_auth_token: str | None = Header(default=None),
    ) -> Response:
        actor = require_actor(x_auth_token)
        exported = c.report_service.export_report(actor, code, fmt, from_date, to_date, at_date, floor, tenant_id)
        return Response(
            content=exported.content,
            media_type=exported.content_type,
            headers={"Content-Disposition": f'attachment; filename="{exported.filename}"'},
        )

    @app.post("/api/admin/reset-seed")
    def reset_seed(x_auth_token: str | None = Header(default=None)) -> dict:
        actor = require_actor(x_auth_token)
        if actor.role != "admin":
            raise UnauthorizedRoleException("Chỉ admin được khôi phục dữ liệu mẫu.")
        seed_database_if_empty(c.db, c.hasher, force=True)
        return serialize_bootstrap_state(c)

    return app
