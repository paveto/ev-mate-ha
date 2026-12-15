"""EVmate electrical measurements and EVSE state."""

from dataclasses import dataclass
from functools import partial
from typing import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass as DeviceClass,
    SensorEntity,
    SensorStateClass as StateClass,
)
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EVmateCoordinator
from .api import Snapshot, numeric_value

_STATES = ("disconnected", "connected", "charging", "ventilation_required")


def _reading(key, data, *, scale=1, signed=False, index=None):
    raw = data.readings.get(key)
    if index is not None:
        if isinstance(raw, (tuple, list)):
            raw = raw[index] if index < len(raw) else None
        elif index != 0:
            return None
    value = numeric_value(raw)
    if value is None:
        return None
    if signed and 32768 <= value <= 65535:
        value -= 65536
    return round(value * scale, 4)


def _sum(data, keys, *, signed=False, scale=1):
    values = [_reading(key, data, signed=signed) for key in keys]
    if any(v is None or (not signed and v < 0) for v in values):
        return None
    return round(sum(values) * scale, 4)


def _meter_energy(data, direction):
    keys = [f"E{phase}t{direction}" for phase in (1, 2, 3)]
    # SmartModul documents 10 Wh units. IoTMeter's HTTP counters use Wh.
    return _sum(data, keys, scale=0.01 if data.is_smart_module else 0.001)


def _evse_status(data, index):
    state = _reading("EV_STATE", data, index=index)
    if state is not None and state.is_integer() and 0 <= state < len(_STATES):
        return _STATES[int(state)]
    return None


@dataclass(frozen=True)
class Measurement:
    key: str
    read: Callable
    device_class: DeviceClass
    unit: str | None = None
    state_class: StateClass | None = None
    enabled: bool = True
    enum_options: tuple[str, ...] | None = None


def _measurements(data: Snapshot):
    watt = UnitOfPower.WATT
    kwh = UnitOfEnergy.KILO_WATT_HOUR
    amp = UnitOfElectricCurrent.AMPERE
    volt = UnitOfElectricPotential.VOLT
    instantaneous = StateClass.MEASUREMENT
    cumulative = StateClass.TOTAL_INCREASING
    yield Measurement(
        "charging_power" if data.is_smart_module else "meter_power",
        partial(_sum, keys=("P1", "P2", "P3"), signed=True), DeviceClass.POWER, watt, instantaneous,
    )
    yield Measurement(
        "charging_energy" if data.is_smart_module else "meter_import",
        partial(_meter_energy, direction="P"), DeviceClass.ENERGY, kwh, cumulative,
    )
    if not data.is_smart_module:
        yield Measurement(
            "meter_export", partial(_meter_energy, direction="N"), DeviceClass.ENERGY, kwh, cumulative,
        )
    for phase in (1, 2, 3):
        for prefix, key, kind, unit, scale in (
            ("P", "phase_power", DeviceClass.POWER, watt, 1),
            ("I", "phase_current", DeviceClass.CURRENT, amp, 0.01),
            ("U", "phase_voltage", DeviceClass.VOLTAGE, volt, 1),
        ):
            if f"{prefix}{phase}" in data.readings:
                yield Measurement(
                    f"{key}_{phase}", partial(_reading, f"{prefix}{phase}", scale=scale, signed=prefix == "P"),
                    kind, unit, instantaneous, enabled=False,
                )
    state = data.readings.get("EV_STATE")
    evse_count = numeric_value(data.readings.get("NUMBER_OF_EVSE", data.settings.get("NUMBER_OF_EVSE")))
    if data.is_smart_module:
        count = 1
    elif isinstance(state, (tuple, list)):
        count = min(len(state), int(evse_count)) if evse_count is not None else len(state)
    else:
        count = 1 if state is not None else 0
    for index in range(min(count, 10)):
        yield Measurement(f"evse_{index + 1}", partial(_evse_status, index=index), DeviceClass.ENUM, enum_options=_STATES)
    if data.is_smart_module:
        for field, key, kind, unit, scale in (
            ("SESSION_ENERGY", "session_energy", DeviceClass.ENERGY, kwh, 0.001),
            ("DURATION", "session_duration", DeviceClass.DURATION, UnitOfTime.MINUTES, 1),
            ("ACTUAL_OUTPUT_CURRENT", "output_current", DeviceClass.CURRENT, amp, 1),
        ):
            if field in data.readings:
                yield Measurement(key, partial(_reading, field, scale=scale), kind, unit)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(EVmateSensor(coordinator, metric) for metric in _measurements(coordinator.data))


class EVmateSensor(CoordinatorEntity[EVmateCoordinator], SensorEntity):
    """Expose one measurement as a recorder-compatible sensor."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, metric):
        super().__init__(coordinator)
        self.metric = metric
        self._attr_unique_id = f"{coordinator.entry.unique_id}_{metric.key}"
        self._attr_translation_key = metric.key
        self._attr_device_info = coordinator.device_info
        self._attr_device_class = metric.device_class
        self._attr_native_unit_of_measurement = metric.unit
        self._attr_state_class = metric.state_class
        self._attr_entity_registry_enabled_default = metric.enabled
        if metric.enum_options:
            self._attr_options = list(metric.enum_options)

    @property
    def native_value(self):
        return self.metric.read(self.coordinator.data)
