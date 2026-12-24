import numpy as np
import pytest

from app.model.battery import use_energy


def use(output, load, capacity=0.0, efficiency=1.0, power=100.0):
    return use_energy(np.array(output, float), np.array(load, float), capacity, efficiency, power)


def test_without_a_battery_only_simultaneous_use_counts():
    result = use([3, 0, 1], [1, 2, 1])

    assert result.used_directly == 2
    assert result.from_battery == 0
    assert result.exported == 2
    assert result.imported == 2


def test_a_battery_moves_surplus_to_later_hours():
    result = use([3, 0, 0], [1, 1, 3], capacity=5)

    assert result.from_battery == 2
    assert result.exported == 0
    assert result.imported == 2


def test_a_full_battery_exports_the_rest():
    result = use([5, 0], [0, 5], capacity=2)
    assert (result.from_battery, result.exported) == (2, 3)


def test_losses_happen_inside_the_battery():
    result = use([10, 0], [0, 10], capacity=4, efficiency=0.8)

    # Filling 4 kWh takes 5.
    assert result.from_battery == 4
    assert result.exported == pytest.approx(5)


def test_power_limits_charging_and_discharging():
    result = use([10, 0, 0], [0, 10, 10], capacity=8, power=3)
    assert result.exported == 7
    assert result.from_battery == 3


def test_nothing_is_created_or_lost_except_in_the_battery():
    rng = np.random.default_rng(1)
    output, load = rng.random(500) * 4, rng.random(500) * 2

    result = use(output, load, capacity=3, efficiency=0.85, power=1.5)

    assert result.used_directly + result.from_battery + result.imported == pytest.approx(load.sum())
    into_battery = output.sum() - result.used_directly - result.exported
    # At most one full battery is left over at the end.
    assert 0 <= into_battery * 0.85 - result.from_battery <= 3


def test_output_and_load_must_match():
    with pytest.raises(ValueError):
        use([1, 2], [1])
