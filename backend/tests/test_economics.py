import pytest

from app.model.economics import CostInputs, payback

INPUTS = CostInputs(
    cost_per_kwp=1000, price_per_kwh=0.20, self_consumption=0.5, export_price_per_kwh=0.05
)


def test_savings_combine_used_and_exported_energy():
    # 5 kWp making 8000 kWh: 4000 x 0.20 + 4000 x 0.05 = 1000 a year, for a 5000 system.
    result = payback(annual_kwh=8000, kwp=5, costs=INPUTS)

    assert result.installed_cost == pytest.approx(5000)
    assert result.annual_savings == pytest.approx(1000)
    assert result.payback_years == pytest.approx(5)


def test_no_payback_when_nothing_is_saved():
    free_power = CostInputs(1000, price_per_kwh=0, self_consumption=1, export_price_per_kwh=0)

    result = payback(annual_kwh=8000, kwp=5, costs=free_power)

    assert result.annual_savings == 0
    assert result.payback_years is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cost_per_kwp", -1),
        ("price_per_kwh", -0.1),
        ("self_consumption", 1.5),
        ("export_price_per_kwh", float("nan")),
    ],
)
def test_rejects_impossible_costs(field, value):
    values = {
        "cost_per_kwp": 1000,
        "price_per_kwh": 0.2,
        "self_consumption": 0.5,
        "export_price_per_kwh": 0.05,
    }

    with pytest.raises(ValueError, match=field):
        CostInputs(**{**values, field: value})
