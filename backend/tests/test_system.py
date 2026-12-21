import pytest

from app.model.system import PVSystem, kwp_from_area


def make(**overrides):
    params = {"latitude": 35.34, "longitude": 25.13, "tilt": 30, "azimuth": 180, "kwp": 5}
    return PVSystem(**{**params, **overrides})


def test_defaults_come_from_config():
    system = make()

    assert system.system_loss == 0.14
    assert system.temp_coeff == -0.004
    assert system.inverter_efficiency == 0.96


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", 91),
        ("longitude", -181),
        ("tilt", -1),
        ("tilt", 91),
        ("azimuth", 361),
        ("kwp", 0),
        ("system_loss", 1.0),
        ("system_loss", 14),  # a percentage passed where a fraction is expected
        ("temp_coeff", 0.004),
        ("temp_coeff", -0.4),
        ("inverter_efficiency", 0),
        ("kwp", float("nan")),
    ],
)
def test_rejects_impossible_values(field, value):
    with pytest.raises(ValueError, match=field):
        make(**{field: value})


def test_total_loss_combines_system_losses_and_inverter():
    # PVGIS counts the inverter inside its single "system loss" figure.
    assert make().total_loss == pytest.approx(1 - 0.86 * 0.96)


def test_panel_area_converts_to_peak_power():
    assert kwp_from_area(25) == pytest.approx(5.0)
