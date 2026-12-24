"""Regression guard against N+1 SELECTs in list/read paths on SQLite."""
from __future__ import annotations

import unittest

from badu_mall.application.security import ActorContext
from badu_mall.presentation.composition_root import build_application
from badu_mall.presentation.state_serializer import serialize_bootstrap_state


class TestQueryBudget(unittest.TestCase):
    def test_read_query_counts_do_not_grow_with_seeded_data(self):
        observed = {}
        for seed in (False, True):
            app = build_application(db_override=":memory:", seed=seed, pbkdf2_iterations_override=1000)
            try:
                conn = app.db.get_connection()
                actor = ActorContext("admin", "admin")
                paths = {
                    "leases": (app.lease_repo.list_leases, 2),
                    "invoices": (app.billing_repo.list_invoices, 2),
                    "receipts": (app.billing_repo.list_receipts, 2),
                    "tickets": (app.ops_repo.list_tickets, 2),
                    "bootstrap": (lambda: serialize_bootstrap_state(app), 25),
                }
                for idx in range(1, 7):
                    code = f"BC{idx}"
                    paths[code] = (lambda code=code: app.report_service.generate(actor, code), 9 if idx == 3 else 8)
                for label, (operation, budget) in paths.items():
                    with self.subTest(seed=seed, path=label):
                        selects = []
                        conn.set_trace_callback(lambda sql: selects.append(sql) if sql.lstrip().upper().startswith("SELECT") else None)
                        try:
                            result = operation()
                        finally:
                            conn.set_trace_callback(None)
                        self.assertLessEqual(len(selects), budget)
                        if seed and label in ("leases", "invoices", "receipts", "tickets"):
                            self.assertGreater(len(result), 1)
                        if seed:
                            self.assertEqual(len(selects), observed[label])
                        else:
                            observed[label] = len(selects)
            finally:
                app.db.close()
