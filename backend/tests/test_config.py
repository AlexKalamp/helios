from app import config


def test_every_assumption_can_be_shown_to_the_user():
    for key, assumption in config.ASSUMPTIONS.items():
        assert assumption.label, key
        assert assumption.unit, key
        assert assumption.source, key


def test_defaults_match_the_spec():
    values = {key: a.value for key, a in config.ASSUMPTIONS.items()}

    assert values["system_loss"] == 0.14
    assert values["temp_coeff"] == -0.004
    assert values["inverter_efficiency"] == 0.96
