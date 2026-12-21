"""Description of one rooftop PV system, shared by Plan and Forecast."""

from dataclasses import dataclass

from app.config import default


@dataclass(frozen=True)
class PVSystem:
    """Angles in degrees; azimuth is clockwise from north (180 = south)."""

    latitude: float
    longitude: float
    tilt: float
    azimuth: float
    kwp: float
    system_loss: float = default("system_loss")
    temp_coeff: float = default("temp_coeff")
    inverter_efficiency: float = default("inverter_efficiency")

    def __post_init__(self) -> None:
        # Written as "not (in range)" so that NaN is rejected too.
        checks = {
            "latitude": -90 <= self.latitude <= 90,
            "longitude": -180 <= self.longitude <= 180,
            "tilt": 0 <= self.tilt <= 90,
            "azimuth": 0 <= self.azimuth <= 360,
            "kwp": 0 < self.kwp < float("inf"),
            "system_loss": 0 <= self.system_loss < 1,
            "temp_coeff": -0.02 <= self.temp_coeff <= 0,
            "inverter_efficiency": 0 < self.inverter_efficiency <= 1,
        }
        for field, ok in checks.items():
            if not ok:
                raise ValueError(f"{field} is out of range: {getattr(self, field)}")

    @property
    def total_loss(self) -> float:
        """System and inverter losses combined, which is how PVGIS defines "system loss"."""
        return 1 - (1 - self.system_loss) * self.inverter_efficiency


def kwp_from_area(panel_area_m2: float) -> float:
    """Peak power that fits in an area fully covered by panels."""
    return panel_area_m2 * default("kwp_per_m2")
