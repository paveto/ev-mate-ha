"""Remote session authorization for EVmate SmartModul."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EVmateCoordinator
from .api import AUTHORIZATION, EVmateError, flag


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    if coordinator.data.is_smart_module and AUTHORIZATION in coordinator.data.runtime:
        async_add_entities([ChargingAuthorization(coordinator)])


class ChargingAuthorization(CoordinatorEntity[EVmateCoordinator], SwitchEntity):
    """Grant or revoke the same session permission represented by the RFID API."""

    _attr_has_entity_name = True
    _attr_translation_key = "charging_permission"
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.unique_id}_charging_permission"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self):
        return super().available and self.coordinator.data.can_authorize_charging

    @property
    def is_on(self):
        return flag(self.coordinator.data.runtime.get(AUTHORIZATION))

    async def async_turn_on(self, **kwargs):
        await self._async_set_authorization(True)

    async def async_turn_off(self, **kwargs):
        await self._async_set_authorization(False)

    async def _async_set_authorization(self, enabled):
        try:
            await self.coordinator.async_authorize_charging(enabled)
        except EVmateError as err:
            raise HomeAssistantError(str(err)) from err
