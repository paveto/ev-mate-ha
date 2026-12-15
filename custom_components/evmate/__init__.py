"""Home Assistant EVmate integration."""

from asyncio import Lock
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AUTHORIZATION,
    CURRENT,
    MIN_CURRENT,
    EVmateAPI,
    EVmateError,
    Snapshot,
    flag,
    numeric_value,
)

DOMAIN = "evmate"
PLATFORMS = (Platform.SENSOR, Platform.NUMBER, Platform.SWITCH, Platform.BINARY_SENSOR)
_LOGGER = logging.getLogger(__name__)


class EVmateCoordinator(DataUpdateCoordinator[Snapshot]):
    """Share a device connection across entities and sequence its requests."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=timedelta(seconds=10)
        )
        self.entry = entry
        self.api = EVmateAPI(
            async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_PORT]
        )
        self.lock = Lock()

    async def _async_update_data(self) -> Snapshot:
        try:
            async with self.lock:
                return await self.api.read()
        except EVmateError as err:
            raise UpdateFailed(str(err)) from err

    async def async_set_current(self, requested: float) -> None:
        """Validate against fresh device limits and confirm the setpoint."""
        async with self.lock:
            data = await self.api.read()
            limit = data.current_limit
            if (
                not data.can_set_current
                or limit is None
                or not MIN_CURRENT <= requested <= limit
                or int(requested) != requested
            ):
                raise EVmateError("Charging current is outside the permitted range or control is disabled")
            amps = int(requested)
            if numeric_value(data.runtime.get(CURRENT)) != amps:
                await self.api.set_current(amps)
                data = await self.api.read()
                if numeric_value(data.runtime.get(CURRENT)) != amps:
                    raise EVmateError("SmartModul did not confirm the requested current")
            self.async_set_updated_data(data)

    async def async_authorize_charging(self, enabled: bool) -> None:
        """Change session authorization and publish the state confirmed by the device."""
        async with self.lock:
            data = await self.api.read()
            if not data.can_authorize_charging:
                raise EVmateError(
                    "SmartModul requires RFID authorization mode for remote charging permission"
                )
            if flag(data.runtime.get(AUTHORIZATION)) != enabled:
                await self.api.authorize_charging(enabled)
                data = await self.api.read()
                if not data.can_authorize_charging or flag(data.runtime.get(AUTHORIZATION)) != enabled:
                    self.async_set_updated_data(data)
                    raise EVmateError("SmartModul did not confirm the requested charging authorization")
            self.async_set_updated_data(data)

    @property
    def device_info(self) -> DeviceInfo:
        """Put all entities for this connection on the same HA device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.unique_id or self.entry.entry_id)},
            manufacturer="EVmate",
            name="EVmate" if self.data.is_smart_module else "EVmate IoTMeter",
            model="SmartModul" if self.data.is_smart_module else "IoTMeter",
            sw_version=self.data.settings.get("txt,ACTUAL SW VERSION"),
            configuration_url=str(self.api.url),
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Start the shared coordinator and forward the platform setup."""
    coordinator = EVmateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload this connection's entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
