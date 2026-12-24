"""Serializes live Domain Entities from SQLite into the BaDu Mall V9.5 UI payload."""
from __future__ import annotations

from ..domain.enums import UserRole
from .composition_root import ApplicationContainer


def serialize_bootstrap_state(c: ApplicationContainer) -> dict:
    rates = c.billing_repo.get_rates()
    inbox_map: dict[str, list[dict]] = {}
    for n in c.ops_repo.list_inbox():
        inbox_map.setdefault(n.recipient, []).append(
            {
                "key": n.key,
                "title": n.title,
                "detail": n.detail,
                "dest": n.dest,
                "tag": n.tag,
                "ref": n.ref,
                "actor": n.actor,
                "read": n.read,
                "at": n.at,
            }
        )

    return {
        "asOf": c.settings.as_of_date,
        "period": c.settings.billing_period,
        "spaces": [
            {
                "id": s.id,
                "floor": s.floor,
                "zone": s.zone,
                "kind": s.kind.value,
                "area": int(s.area) if float(s.area).is_integer() else s.area,
                "rate": s.rate,
                "off": s.off,
                "mapKey": s.map_key,
            }
            for s in c.space_repo.list_spaces()
        ],
        "mapV5": [
            {
                "key": u.key,
                "floor": u.floor,
                "zone": u.zone,
                "kind": u.kind,
                "x": u.x,
                "y": u.y,
                "w": u.w,
                "h": u.h,
                "label": u.label,
                "spaceId": u.space_id or "",
                "slot": bool(u.space_id or u.kind == "reserve"),
            }
            for u in c.space_repo.list_map_units()
        ],
        "tenants": [
            {
                "id": t.id,
                "name": t.name,
                "tax": t.tax,
                "industry": t.industry,
                "email": t.email,
                "registeredName": t.registered_name,
                "address": t.address,
                "repName": t.rep_name,
                "repTitle": t.rep_title,
                "repPhone": t.rep_phone,
                "repEmail": t.rep_email,
                "contactName": t.contact_name,
                "contactTitle": t.contact_title,
                "phone": t.phone,
                "contactAddress": t.contact_address,
                "emergencyPhone": t.emergency_phone,
                "inactive": t.inactive,
            }
            for t in c.tenant_repo.list_tenants()
        ],
        "leases": [
            {
                "id": l.id,
                "tenant": l.tenant,
                "start": l.start,
                "end": l.end,
                "status": l.status.value,
                "policy": l.policy,
                "items": [
                    {
                        "space": it.space,
                        "area": int(it.area) if float(it.area).is_integer() else it.area,
                        "rent": it.rent,
                    }
                    for it in l.items
                ],
                "deposit": l.deposit,
                "depositRefunded": l.deposit_refunded,
                "depositReceivedAt": l.deposit_received_at,
                "received": l.received,
                "returned": l.returned,
                "closedAt": l.closed_at,
                "approvalReply": l.approval_reply,
                "cancelReason": l.cancel_reason,
                "revision": l.revision,
            }
            for l in c.lease_repo.list_leases()
        ],
        "rates": {
            "e1": rates.e1,
            "e2": rates.e2,
            "threshold": rates.threshold,
            "water": rates.water,
            "common": rates.common,
            "tax": rates.tax,
            "strategy": c.settings.utility_rate_strategy,
        },
        "methods": [{"name": m.name, "active": m.active} for m in c.billing_repo.list_methods()],
        "readings": [
            {
                "id": r.id,
                "lease": r.lease,
                "space": r.space,
                "kind": r.kind.value,
                "month": r.month,
                "date": r.date,
                "e0": r.e0,
                "e1": r.e1,
                "w0": r.w0,
                "w1": r.w1,
                "corrections": list(r.corrections),
            }
            for r in c.meter_repo.list_readings()
        ],
        "invoices": [
            {
                "id": i.id,
                "lease": i.lease,
                "space": i.space,
                "month": i.month,
                "tenant": i.tenant,
                "due": i.due,
                "issued": i.issued,
                "billedFrom": i.billed_from,
                "billedTo": i.billed_to,
                "lines": [[ln.description, ln.quantity, ln.unit_price] for ln in i.lines],
                "discount": i.discount,
                "tax": i.tax,
                "status": i.status.value,
                "locked": i.locked,
                "cancelReason": i.cancel_reason,
            }
            for i in c.billing_repo.list_invoices()
        ],
        "receipts": [
            {
                "id": r.id,
                "tenant": r.tenant,
                "date": r.date,
                "method": r.method,
                "reference": r.reference,
                "claim": r.claim,
                "voided": r.voided,
                "voidReason": r.void_reason,
                "voidAt": r.void_at,
                "alloc": [{"id": a.invoice_id, "amount": a.amount} for a in r.allocations],
            }
            for r in c.billing_repo.list_receipts()
        ],
        "paymentClaims": [
            {
                "id": cl.id,
                "tenant": cl.tenant,
                "invoice": cl.invoice,
                "amount": cl.amount,
                "ref": cl.ref,
                "date": cl.date,
                "status": cl.status,
                "reply": cl.reply,
                "receiptId": cl.receipt_id,
            }
            for cl in c.billing_repo.list_claims()
        ],
        "requests": [
            {
                "id": rq.id,
                "space": rq.space,
                "name": rq.name,
                "industry": rq.industry,
                "contact": rq.contact,
                "email": rq.email,
                "phone": rq.phone,
                "date": rq.date,
                "detail": rq.detail,
                "status": rq.status,
                "reply": rq.reply,
                "leaseId": rq.lease_id,
            }
            for rq in c.lease_repo.list_requests()
        ],
        "renewals": [
            {
                "id": rn.id,
                "lease": rn.lease,
                "tenant": rn.tenant,
                "type": rn.type,
                "date": rn.date,
                "detail": rn.detail,
                "status": rn.status,
                "reply": rn.reply,
            }
            for rn in c.lease_repo.list_renewals()
        ],
        "tickets": [
            {
                "id": t.id,
                "tenant": t.tenant,
                "space": t.space,
                "subject": t.subject,
                "detail": t.detail,
                "category": t.category,
                "priority": t.priority.value,
                "status": t.status.value,
                "reply": t.reply,
                "receiver": t.receiver,
                "coordinator": t.coordinator,
                "technician": t.technician,
                "supervisor": t.supervisor,
                "history": [
                    {"at": h.at, "person": h.person, "status": h.status.value, "detail": h.detail}
                    for h in t.history
                ],
            }
            for t in c.ops_repo.list_tickets()
        ],
        "promos": [
            {
                "id": p.id,
                "tenant": p.tenant,
                "spaceId": p.space_id,
                "title": p.title,
                "detail": p.detail,
                "end": p.end,
                "status": p.status.value,
                "reply": p.reply,
                "revision": p.revision,
            }
            for p in c.ops_repo.list_promos()
        ],
        "events": [
            {
                "id": ev.id,
                "title": ev.title,
                "date": ev.date,
                "place": ev.place,
                "detail": ev.detail,
                "capacity": ev.capacity,
                "status": ev.status.value,
                "cancelReason": ev.cancel_reason,
            }
            for ev in c.ops_repo.list_events()
        ],
        "registrations": [
            {"id": rg.id, "event": rg.event, "name": rg.name, "email": rg.email}
            for rg in c.ops_repo.list_registrations()
        ],
        "feedback": [
            {
                "id": fb.id,
                "name": fb.name,
                "email": fb.email,
                "type": fb.type,
                "space": fb.space,
                "rating": fb.rating,
                "detail": fb.detail,
                "status": fb.status.value,
                "reply": fb.reply,
                "history": list(fb.history),
            }
            for fb in c.ops_repo.list_feedback()
        ],
        "notices": [
            {
                "id": n.id,
                "title": n.title,
                "detail": n.detail,
                "target": n.target,
                "date": n.date,
                "withdrawn": n.withdrawn,
                "reason": n.reason,
            }
            for n in c.ops_repo.list_notices()
        ],
        "users": [
            {"name": u.username, "role": u.role.value, "active": u.active}
            for u in c.user_repo.list_users()
            if u.role != UserRole.TENANT
        ],
        "audit": [
            {"date": a.date, "role": a.role, "msg": a.msg}
            for a in c.ops_repo.list_audit_logs(100)
        ],
        "inboxV6": inbox_map,
    }
