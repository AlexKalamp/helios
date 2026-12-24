"""Lists the assumptions behind a result, with the values that were actually used."""

from app.config import ASSUMPTIONS
from app.model.system import PVSystem
from app.schemas import AssumptionOut


def assumptions_for(system: PVSystem, with_battery: bool = False) -> list[AssumptionOut]:
    used = {
        "system_loss": system.system_loss,
        "temp_coeff": system.temp_coeff,
    }
    result = []
    for key, item in ASSUMPTIONS.items():
        if key.startswith("battery_") and not with_battery:
            continue
        value = used.get(key, item.value)
        source = item.source if value == item.value else "Your input"
        result.append(
            AssumptionOut(key=key, label=item.label, value=value, unit=item.unit, source=source)
        )
    return result
