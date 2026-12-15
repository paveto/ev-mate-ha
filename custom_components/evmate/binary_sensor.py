"""Binary status entities for EVmate SmartModul automations."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EVmateCoordinator
from .api import AUTHORIZATION, EXTERNAL_SETTING, RFID_SETTING, flag, numeric_value


def _connected(snapshot):
    state = numeric_value(snapshot.readings.get("EV_STATE"))
    return state != 0 if state in (0, 1, 2, 3) else None


def _charging(snapshot):
    state = numeric_value(snapshot.readings.get("EV_STATE"))
    power = [numeric_value(snapshot.readings.get(f"P{phase}")) for phase in (1, 2, 3)]
    if state not in (0, 1, 2, 3) or None in power:
        return None
    watts = sum(value - 65536 if 32768 <= value <= 65535 else value for value in power)
    return state in (2, 3) and watts > 0



def _communication_error(raw):
    value = numeric_value(raw)
    return value != 0 if value is not None else flag(raw)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    data = coordinator.data
    if not data.is_smart_module:
        return
    entities = []
    if "EV_STATE" in data.readings:
        entities.extend((
            EVmateBinarySensor(coordinator, "vehicle_connected", _connected),
            EVmateBinarySensor(coordinator, "vehicle_charging", _charging),
        ))
    if RFID_SETTING in data.settings:
        entities.append(
            EVmateBinarySensor(
                coordinator, "rfid_mode", lambda snapshot: flag(snapshot.settings.get(RFID_SETTING)),
                diagnostic=True,
            )
        )
    if EXTERNAL_SETTING in data.settings:
        entities.append(
            EVmateBinarySensor(
                coordinator, "external_regulation", lambda snapshot: flag(snapshot.settings.get(EXTERNAL_SETTING)),
                diagnostic=True,
            )
        )
    if AUTHORIZATION in data.runtime:
        entities.append(
            EVmateBinarySensor(
                coordinator, "remote_control_ready", lambda snapshot: snapshot.can_authorize_charging,
                diagnostic=True,
            )
        )
    if "EV_COMM_ERR" in data.readings:
        entities.append(
            EVmateBinarySensor(
                coordinator, "charger_communication_error",
                lambda snapshot: _communication_error(snapshot.readings.get("EV_COMM_ERR")),
                BinarySensorDeviceClass.PROBLEM, diagnostic=True,
            )
        )
    async_add_entities(entities)


class EVmateBinarySensor(CoordinatorEntity[EVmateCoordinator], BinarySensorEntity):
    """Map a live EVmate condition to a Home Assistant binary sensor."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, key, read, device_class=None, *, diagnostic=False):
        super().__init__(coordinator)
        self._read = read
        self._attr_unique_id = f"{coordinator.entry.unique_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = coordinator.device_info
        self._attr_device_class = device_class
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        return self._read(self.coordinator.data)
