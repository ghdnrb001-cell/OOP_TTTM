"""Presentation API & Serializer Tests (verifies FastAPI routes, error codes, and UI payload)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from badu_mall.domain.exceptions import ValidationException
from badu_mall.presentation.api_app import create_app
from badu_mall.presentation.composition_root import build_application
from badu_mall.presentation.state_serializer import serialize_bootstrap_state


class TestPresentationApiAndSerializer(unittest.TestCase):
    def setUp(self) -> None:
        self.container = build_application(db_override=":memory:", seed=True, pbkdf2_iterations_override=1000)
        self.app = create_app(self.container)

    def tearDown(self) -> None:
        self.container.db.close()

    def _route_endpoint(self, path: str, method: str = "GET"):
        for route in self.app.routes:
            if getattr(route, "path", None) == path and method in getattr(route, "methods", set()):
                return route.endpoint
        raise AssertionError(f"Route {method} {path} not found")

    def test_bootstrap_serializer_contains_all_expected_ui_keys(self) -> None:
        # Act
        payload = serialize_bootstrap_state(self.container)
        # Assert
        for key in ("spaces", "mapV5", "tenants", "leases", "rates", "methods", "readings", "invoices", "receipts", "tickets", "promos", "events", "notices", "users", "audit"):
            self.assertIn(key, payload)
        self.assertGreaterEqual(len(payload["spaces"]), 165)

    def test_staff_login_and_export_route_return_valid_binary(self) -> None:
        # Arrange
        login_fn = self._route_endpoint("/api/auth/staff-login", "POST")
        export_fn = self._route_endpoint("/api/reports/{code}/export", "GET")
        # Act
        session = login_fn({"username": "admin", "password": "demo123"})
        resp = export_fn(
            "BC5",
            fmt="xlsx",
            from_date="2026-09-01",
            to_date="2026-11-30",
            at_date="2026-11-30",
            floor=0,
            tenant_id="",
            x_auth_token=session["token"],
        )
        # Assert
        self.assertEqual(session["role"], "admin")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.body.startswith(b"PK"))

    def test_mutations_persist_to_sqlite_file_across_reload_and_inbox_read(self) -> None:
        # Arrange: file-backed SQLite database surviving container close & fresh reload
        db_file = Path(tempfile.gettempdir()) / "badu_test_reload_persist.db"
        db_file.unlink(missing_ok=True)
        try:
            c1 = build_application(db_override=str(db_file), seed=True, pbkdf2_iterations_override=1000)
            app1 = create_app(c1)

            def ep(app_obj, path: str, method: str):
                for route in app_obj.routes:
                    if getattr(route, "path", None) == path and method in getattr(route, "methods", set()):
                        return route.endpoint
                raise AssertionError(f"Route {method} {path} not found")

            login1 = ep(app1, "/api/auth/staff-login", "POST")({"username": "admin", "password": "demo123"})
            tok = login1["token"]
            sess_chk = ep(app1, "/api/auth/session", "GET")(x_auth_token=tok)
            self.assertTrue(sess_chk["valid"])

            # Act: mutate tenant & mark inbox notification read via API routes
            ep(app1, "/api/tenants", "POST")(
                {"id": "", "name": "Cửa hàng Bền Vững", "tax": "0188776655", "industry": "Ẩm thực", "email": "benvung@example.test"},
                x_auth_token=tok,
            )
            ep(app1, "/api/inbox/mark-read", "POST")(
                {
                    "recipient": "staff:admin",
                    "items": [{"key": "req:TEST1", "title": "Đã đọc", "detail": "OK", "dest": "applications", "tag": "Kinh doanh"}],
                }
            )
            ep(app1, "/api/tickets/{ticket_id}/advance", "POST")(
                "YC001",
                {"stage": "tech", "note": "Đã sửa xong điều hòa", "technician": "", "activeTechnician": "Trần An · Kỹ thuật viên"},
                x_auth_token=tok,
            )
            c1.db.close()

            # Reload from same SQLite file into brand new container (no re-seed)
            c2 = build_application(db_override=str(db_file), seed=False, pbkdf2_iterations_override=1000)
            reloaded = serialize_bootstrap_state(c2)
            c2.db.close()

            # Assert: tenant, inbox read state & YC001 ticket stage persisted on disk!
            self.assertTrue(any(t["name"] == "Cửa hàng Bền Vững" for t in reloaded["tenants"]))
            admin_notes = reloaded["inboxV6"].get("staff:admin", [])
            self.assertTrue(any(n["key"] == "req:TEST1" and n["read"] is True for n in admin_notes))
            yc001 = next(t for t in reloaded["tickets"] if t["id"] == "YC001")
            self.assertEqual(yc001["status"], "Chờ nghiệm thu")
        finally:
            db_file.unlink(missing_ok=True)

    def test_edge_invalid_numeric_payloads_raise_validation_exception_400(self) -> None:
        # Arrange
        tok = self._route_endpoint("/api/auth/staff-login", "POST")({"username": "admin", "password": "demo123"})["token"]
        tenants = serialize_bootstrap_state(self.container)["tenants"]
        active_tid = next(t["id"] for t in tenants if t.get("active", True))
        t_tok = self._route_endpoint("/api/auth/tenant-login", "POST")({"tenantId": active_tid, "password": "demo123"})["token"]
        bad_calls = [
            ("/api/map-units/{unit_key}/space", "POST", ("1|A101", {"code": "A101", "area": "abc", "rate": 100}), tok),
            ("/api/leases/{lease_id}/handover", "POST", ("HD001", {"kind": "open", "date": "2026-11-30", "readings": {"A101": {"e": "bad", "w": 1}}}), tok),
            ("/api/rates", "PUT", ({"e1": "NaN", "e2": 3200, "threshold": 300, "water": 18000, "common": 45000},), tok),
            ("/api/meters", "POST", ({"lease": "HD001", "space": "A101", "month": "2026-12", "date": "2026-12-01", "e1": "bad", "w1": 10},), tok),
            ("/api/meters", "POST", ({"lease": "HD001", "space": "A101", "month": "2026-12", "date": "2026-12-01", "e1": "NaN", "w1": 10},), tok),
            ("/api/meters", "POST", ({"lease": "HD001", "space": "A101", "month": "2026-12", "date": "2026-12-01", "e1": "inf", "w1": 10},), tok),
            ("/api/meters/{reading_id}", "PUT", ("CS001", {"date": "2026-12-01", "e1": "bad", "w1": 10, "reason": "x"}), tok),
            ("/api/invoices", "POST", ({"lease": "HD001", "space": "A101", "month": "2026-12", "discount": "bad", "due": "2026-12-15"},), tok),
            ("/api/receipts", "POST", ({"tenant": "K001", "method": "Chuyển khoản", "date": "2026-11-30", "alloc": [{"id": "HD1", "amount": "bad"}]},), tok),
            ("/api/tenant/claims", "POST", ({"invoice": "INV001", "amount": "bad", "ref": "CK1", "date": "2026-11-30"},), t_tok),
            ("/api/events", "POST", ({"title": "Test", "date": "2026-12-20", "place": "Sảnh A", "capacity": "bad"},), tok),
            ("/api/public/feedback", "POST", ({"name": "Khách", "rating": "not-int", "detail": "OK"},), None),
        ]
        # Act & Assert
        for path, method, args, token in bad_calls:
            fn = self._route_endpoint(path, method)
            kwargs = {"x_auth_token": token} if token else {}
            with self.subTest(path=path, method=method), self.assertRaises(ValidationException) as ctx:
                fn(*args, **kwargs)
            self.assertEqual(ctx.exception.http_status, 400)

    def test_all_15_report_exports_full_and_empty(self) -> None:
        # Arrange
        tok = self._route_endpoint("/api/auth/staff-login", "POST")({"username": "admin", "password": "demo123"})["token"]
        export_fn = self._route_endpoint("/api/reports/{code}/export", "GET")
        sigs = {"xlsx": b"PK", "pdf": b"%PDF", "csv": b"\xef\xbb\xbf"}
        # Act & Assert
        for code in ("BC1", "BC2", "BC3", "BC4", "BC5"):
            for fmt, sig in sigs.items():
                for from_d, to_d, at_d in [("2026-09-01", "2026-11-30", "2026-11-30"), ("2099-01-01", "2099-01-31", "2099-01-31")]:
                    resp = export_fn(code, fmt=fmt, from_date=from_d, to_date=to_d, at_date=at_d, floor=0, tenant_id="", x_auth_token=tok)
                    self.assertEqual(resp.status_code, 200)
                    self.assertTrue(resp.body.startswith(sig), f"{code}.{fmt} invalid prefix")
