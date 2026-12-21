"""Simple payback. Ignores price changes, panel ageing, maintenance, tax and subsidies."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CostInputs:
    """Money in euros; self_consumption is the share of the output used at home (0 to 1)."""

    cost_per_kwp: float
    price_per_kwh: float
    self_consumption: float
    export_price_per_kwh: float

    def __post_init__(self) -> None:
        for field in ("cost_per_kwp", "price_per_kwh", "export_price_per_kwh"):
            if not 0 <= getattr(self, field) < float("inf"):
                raise ValueError(f"{field} is out of range: {getattr(self, field)}")
        if not 0 <= self.self_consumption <= 1:
            raise ValueError(f"self_consumption is out of range: {self.self_consumption}")


@dataclass(frozen=True)
class Payback:
    installed_cost: float
    annual_savings: float
    payback_years: float | None  # None when the system never pays for itself


def payback(annual_kwh: float, kwp: float, costs: CostInputs) -> Payback:
    value_per_kwh = (
        costs.self_consumption * costs.price_per_kwh
        + (1 - costs.self_consumption) * costs.export_price_per_kwh
    )
    installed_cost = kwp * costs.cost_per_kwp
    savings = annual_kwh * value_per_kwh
    return Payback(installed_cost, savings, installed_cost / savings if savings > 0 else None)
