"""Charging current setting for EVmate SmartModul."""

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EVmateCoordinator
from .api import CURRENT, MIN_CURRENT, EVmateError, numeric_value


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if coordinator.data.is_smart_module and CURRENT in coordinator.data.runtime:
        async_add_entities([ChargingCurrent(coordinator)])


class ChargingCurrent(CoordinatorEntity[EVmateCoordinator], NumberEntity):
    """Report the confirmed runtime setting in amperes."""

    _attr_has_entity_name = True
    _attr_translation_key = "charging_current"
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.CURRENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_native_min_value = MIN_CURRENT
    _attr_native_step = 1
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.unique_id}_charging_current"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self):
        return super().available and self.coordinator.data.can_set_current

    @property
    def native_max_value(self):
        return self.coordinator.data.current_limit or MIN_CURRENT

    @property
    def native_value(self):
        value = numeric_value(self.coordinator.data.runtime.get(CURRENT))
        return value if value is not None and value >= MIN_CURRENT else None

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_set_current(value)
        except EVmateError as err:
            raise HomeAssistantError(str(err)) from err
