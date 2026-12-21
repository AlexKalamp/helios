"""All model defaults and service settings, in one place.

Everything in ASSUMPTIONS is shown to the user, so each entry names its unit and source.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Assumption:
    label: str
    value: float
    unit: str
    source: str


ASSUMPTIONS: dict[str, Assumption] = {
    "system_loss": Assumption(
        "System losses (cables, dirt, mismatch, ageing), excluding the inverter",
        0.14,
        "fraction",
        "PVWatts v5 default (14.08 %), rounded",
    ),
    "temp_coeff": Assumption(
        "Power change per degree of cell temperature above 25 °C",
        -0.004,
        "1/°C",
        "Typical crystalline silicon module",
    ),
    "inverter_efficiency": Assumption(
        "Nominal inverter efficiency", 0.96, "fraction", "PVWatts v5 default"
    ),
    "inverter_ac_ratio": Assumption(
        "Inverter AC rating relative to panel peak power",
        1.0,
        "kW/kWp",
        "Helios default: inverter sized to match the panels",
    ),
    "albedo": Assumption("Ground reflectance", 0.25, "fraction", "pvlib default"),
    "glass_refractive_index": Assumption(
        "Refractive index of the panel glass", 1.526, "ratio", "De Soto et al. 2006, via pvlib"
    ),
    "diffuse_transmission": Assumption(
        "Share of diffuse light that gets through the panel glass",
        0.95,
        "fraction",
        "Helios default for the reflection loss of diffuse light",
    ),
    "faiman_u0": Assumption(
        "Panel heat loss, constant part", 25.0, "W/(m²·°C)", "Faiman 2008, via pvlib"
    ),
    "faiman_u1": Assumption(
        "Panel heat loss, wind part", 6.84, "W·s/(m³·°C)", "Faiman 2008, via pvlib"
    ),
}


def default(key: str) -> float:
    return ASSUMPTIONS[key].value
