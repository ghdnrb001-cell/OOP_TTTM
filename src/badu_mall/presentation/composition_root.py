"""Composition Root: wires all 3 layers via Constructor Injection (DIP)."""
from __future__ import annotations

from dataclasses import dataclass

from ..application.auth_service import AuthService
from ..application.billing_service import BillingService
from ..application.leasing_service import LeasingService
from ..application.operations_service import OperationsService
from ..application.report_service import ReportService
from ..application.security import PasswordHasher
from ..domain.entities_leasing import Lease
from ..domain.patterns.notification_observer import AuditLogObserver, DomainEventBus
from ..domain.patterns.pricing_strategy import PricingStrategyRegistry, UtilityRateStrategyRegistry
from ..domain.patterns.report_exporter_decorator import AuditedReportExporterDecorator
from ..domain.patterns.report_exporter_factory import ReportExporterFactory
from ..infrastructure.config import AppSettings
from ..infrastructure.db_connection import DatabaseManager, SqliteUnitOfWork
from ..infrastructure.exporters import CsvReportExporter, ExcelReportExporter, PdfReportExporter
from ..infrastructure.repositories_billing import SqliteBillingRepository, SqliteMeterRepository
from ..infrastructure.repositories_leasing import SqliteLeaseRepository, SqliteSpaceRepository, SqliteTenantRepository
from ..infrastructure.repositories_ops import SqliteOperationsRepository, SqliteUserRepository
from ..infrastructure.seed_loader import seed_database_if_empty
from ..infrastructure.system_clock import DemoBusinessClock


@dataclass
class ApplicationContainer:
    settings: AppSettings
    db: DatabaseManager
    uow: SqliteUnitOfWork
    clock: DemoBusinessClock
    hasher: PasswordHasher
    event_bus: DomainEventBus
    pricing_registry: PricingStrategyRegistry
    exporter_factory: ReportExporterFactory
    space_repo: SqliteSpaceRepository
    tenant_repo: SqliteTenantRepository
    lease_repo: SqliteLeaseRepository
    meter_repo: SqliteMeterRepository
    billing_repo: SqliteBillingRepository
    user_repo: SqliteUserRepository
    ops_repo: SqliteOperationsRepository
    auth_service: AuthService
    leasing_service: LeasingService
    billing_service: BillingService
    operations_service: OperationsService
    report_service: ReportService


def build_application(
    config_path: str | None = None,
    db_override: str | None = None,
    seed: bool = True,
    pbkdf2_iterations_override: int | None = None,
) -> ApplicationContainer:
    settings = AppSettings.load(config_path)
    Lease.configure_business_rules(settings.approval_threshold_vnd, settings.deposit_months)
    db_path = db_override if db_override is not None else settings.db_path
    db = DatabaseManager(db_path, settings.schema_path)
    db.ensure_schema()

    uow = SqliteUnitOfWork(db)
    clock = DemoBusinessClock(settings.as_of_date)
    hasher = PasswordHasher(pbkdf2_iterations_override or settings.pbkdf2_iterations)

    space_repo = SqliteSpaceRepository(db)
    tenant_repo = SqliteTenantRepository(db)
    lease_repo = SqliteLeaseRepository(db)
    meter_repo = SqliteMeterRepository(db)
    billing_repo = SqliteBillingRepository(db)
    user_repo = SqliteUserRepository(db)
    ops_repo = SqliteOperationsRepository(db)

    if seed:
        seed_database_if_empty(db, hasher, force=False)

    event_bus = DomainEventBus()
    event_bus.attach(AuditLogObserver(ops_repo, clock))

    pricing_registry = PricingStrategyRegistry()
    utility_strategy = UtilityRateStrategyRegistry().resolve(settings.utility_rate_strategy)

    exporter_factory = ReportExporterFactory()
    exporter_factory.register("xlsx", lambda: AuditedReportExporterDecorator(ExcelReportExporter(), event_bus, actor="report_export"))
    exporter_factory.register("pdf", lambda: AuditedReportExporterDecorator(PdfReportExporter(), event_bus, actor="report_export"))
    exporter_factory.register("csv", lambda: AuditedReportExporterDecorator(CsvReportExporter(), event_bus, actor="report_export"))

    auth_service = AuthService(user_repo, tenant_repo, hasher)
    leasing_service = LeasingService(
        space_repo, tenant_repo, lease_repo, meter_repo, billing_repo, user_repo,
        uow, clock, event_bus, pricing_registry, hasher,
        default_tenant_password=settings.demo_password_hint,
    )
    billing_service = BillingService(
        billing_repo, meter_repo, lease_repo, tenant_repo,
        uow, clock, event_bus, utility_strategy,
    )
    operations_service = OperationsService(
        ops_repo, lease_repo, space_repo, tenant_repo,
        uow, clock, event_bus,
    )
    report_service = ReportService(
        space_repo, tenant_repo, lease_repo, meter_repo, billing_repo,
        clock, exporter_factory,
    )

    return ApplicationContainer(
        settings=settings,
        db=db,
        uow=uow,
        clock=clock,
        hasher=hasher,
        event_bus=event_bus,
        pricing_registry=pricing_registry,
        exporter_factory=exporter_factory,
        space_repo=space_repo,
        tenant_repo=tenant_repo,
        lease_repo=lease_repo,
        meter_repo=meter_repo,
        billing_repo=billing_repo,
        user_repo=user_repo,
        ops_repo=ops_repo,
        auth_service=auth_service,
        leasing_service=leasing_service,
        billing_service=billing_service,
        operations_service=operations_service,
        report_service=report_service,
    )
