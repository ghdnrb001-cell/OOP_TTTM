"""[GoF Behavioral - Strategy Pattern] Rent & Utility Pricing Strategies.

Roles:
- Strategy: IPricingStrategy, IUtilityRateStrategy
- ConcreteStrategy: StandardPricingStrategy, EarlyBirdPricingStrategy,
  LongTermPricingStrategy, SnapshotPricingStrategy, TieredElectricRateStrategy
- Context: LeasingService / BillingService
"""
from __future__ import annotations

from typing import Callable

from ..date_utils import term_end
from ..entities_billing import ServiceRateConfig
from ..entities_leasing import Lease, Space
from ..exceptions import ValidationException
from ..interfaces import IPricingStrategy, IPricingStrategyRegistry, IUtilityRateStrategy


class StandardPricingStrategy(IPricingStrategy):
    @property
    def code(self) -> str:
        return "standard"

    @property
    def label(self) -> str:
        return "Tiêu chuẩn"

    def validate_term(self, start_date: str, end_date: str) -> None:
        return None

    def compute_monthly_rent(self, space: Space) -> int:
        return round(space.rate * space.area)


class EarlyBirdPricingStrategy(IPricingStrategy):
    """-10% discount for contracts <= 12 calendar months."""

    @property
    def code(self) -> str:
        return "early"

    @property
    def label(self) -> str:
        return "Early Bird -10% (≤12 tháng)"

    def validate_term(self, start_date: str, end_date: str) -> None:
        if end_date > term_end(start_date, 12):
            raise ValidationException(
                "Early Bird chỉ áp dụng hợp đồng không quá 12 tháng lịch; chọn lại giá khi đổi thời hạn."
            )

    def compute_monthly_rent(self, space: Space) -> int:
        return round(space.rate * space.area * 0.9)


class LongTermPricingStrategy(IPricingStrategy):
    """-15% discount for contracts > 36 calendar months."""

    @property
    def code(self) -> str:
        return "long"

    @property
    def label(self) -> str:
        return "Dài hạn -15% (>36 tháng)"

    def validate_term(self, start_date: str, end_date: str) -> None:
        if end_date <= term_end(start_date, 36):
            raise ValidationException(
                "Dài hạn yêu cầu trên 36 tháng lịch; chọn lại giá khi đổi thời hạn."
            )

    def compute_monthly_rent(self, space: Space) -> int:
        return round(space.rate * space.area * 0.85)


class SnapshotPricingStrategy(IPricingStrategy):
    """Preserves saved item rent for existing spaces on draft edit."""

    def __init__(self, existing_lease: Lease | None = None) -> None:
        self._existing = existing_lease

    @property
    def code(self) -> str:
        return "snapshot"

    @property
    def label(self) -> str:
        return "Giữ giá đã lưu"

    def validate_term(self, start_date: str, end_date: str) -> None:
        if self._existing and self._existing.policy == "early":
            EarlyBirdPricingStrategy().validate_term(start_date, end_date)
        elif self._existing and self._existing.policy == "long":
            LongTermPricingStrategy().validate_term(start_date, end_date)

    def compute_monthly_rent(self, space: Space) -> int:
        if self._existing:
            for item in self._existing.items:
                if item.space == space.id:
                    return item.rent
        return round(space.rate * space.area)


class PricingStrategyRegistry(IPricingStrategyRegistry):
    """OCP Registry: register new IPricingStrategy variants without modifying LeasingService."""

    def __init__(self) -> None:
        self._strategies: dict[str, Callable[[Lease | None], IPricingStrategy]] = {}
        self.register("standard", lambda _=None: StandardPricingStrategy())
        self.register("early", lambda _=None: EarlyBirdPricingStrategy())
        self.register("long", lambda _=None: LongTermPricingStrategy())
        self.register("snapshot", lambda existing=None: SnapshotPricingStrategy(existing))

    def register(self, code: str, factory: Callable[[Lease | None], IPricingStrategy]) -> None:
        self._strategies[code] = factory

    def resolve(self, code: str, existing_lease: Lease | None = None) -> IPricingStrategy:
        factory = self._strategies.get(code)
        if not factory:
            raise ValidationException(f"Chính sách giá '{code}' không hợp lệ.")
        return factory(existing_lease)


class TieredElectricRateStrategy(IUtilityRateStrategy):
    """Concrete Strategy computing tiered electricity, water, and common service lines."""

    def build_utility_lines(
        self,
        kwh: float,
        water_m3: float,
        area_m2: float,
        rates: ServiceRateConfig,
    ) -> list[tuple[str, float, int]]:
        tier1 = min(kwh, rates.threshold)
        tier2 = max(kwh - rates.threshold, 0.0)
        raw = [
            ("Điện bậc 1", tier1, rates.e1),
            ("Điện bậc 2", tier2, rates.e2),
            ("Nước", water_m3, rates.water),
            ("Phí chung (theo tháng)", area_m2, rates.common),
        ]
        return [line for line in raw if line[1] > 0]


class FlatElectricRateStrategy(IUtilityRateStrategy):
    """Apply rate e1 to all kWh; water and common fees retain their rates."""

    def build_utility_lines(self, kwh: float, water_m3: float, area_m2: float,
                            rates: ServiceRateConfig) -> list[tuple[str, float, int]]:
        lines = [
            ("Điện cố định", kwh, rates.e1),
            ("Nước", water_m3, rates.water),
            ("Phí chung (theo tháng)", area_m2, rates.common),
        ]
        return [line for line in lines if line[1] > 0]


class UtilityRateStrategyRegistry:
    """Named strategy factories. Register alternatives without editing the billing service."""

    def __init__(self) -> None:
        self._factories: dict[str, Callable[[], IUtilityRateStrategy]] = {}
        self.register("tiered", TieredElectricRateStrategy)
        self.register("flat", FlatElectricRateStrategy)

    def register(self, code: str, factory: Callable[[], IUtilityRateStrategy]) -> None:
        self._factories[code] = factory

    def resolve(self, code: str) -> IUtilityRateStrategy:
        factory = self._factories.get(code)
        if factory is None:
            raise ValidationException(f"Chiến lược giá dịch vụ '{code}' không hợp lệ.")
        return factory()
