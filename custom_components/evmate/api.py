"""Client for the local EVmate HTTP API."""

from asyncio import TimeoutError
from dataclasses import dataclass
from math import isfinite

from aiohttp import ClientError, ClientSession, ClientTimeout
from yarl import URL

DEFAULT_PORT = 8000
MIN_CURRENT = 6
MAX_CURRENT = 32
CURRENT = "EVSE_CURRENT"
AUTHORIZATION = "RFID_VERIFY"
RFID_SETTING = "sw,RFID VERIFICATION"
EXTERNAL_SETTING = "sw,EXTERNAL REGULATION"
MAX_SETTING = "in,EVSE-MAX-CURRENT-A"


class EVmateError(Exception):
    """The device did not return the expected response."""


class InvalidDevice(EVmateError):
    """The endpoint did not identify itself as an EVmate device."""


def numeric_value(value):
    """Convert finite numeric values without treating flags as measurements."""
    if isinstance(value, bool):
        return None
    try:
        converted = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return converted if isfinite(converted) else None


def flag(value):
    """Parse the device's 0/1 flags, including its string representations."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"1", "on", "true"}:
        return True
    if text in {"0", "off", "false"}:
        return False
    return None


@dataclass(frozen=True)
class Snapshot:
    """Measurements and capabilities read during one poll."""

    readings: dict
    settings: dict
    runtime: dict
    is_smart_module: bool
    device_id: str | None

    @property
    def current_limit(self) -> int | None:
        """Return the usable limit inside the device's configured bound."""
        maximum = numeric_value(self.settings.get(MAX_SETTING))
        if maximum is None or maximum < MIN_CURRENT:
            return None
        return min(int(maximum), MAX_CURRENT)

    @property
    def can_set_current(self) -> bool:
        """Check support and whether the device allows external control."""
        external = self.settings.get(EXTERNAL_SETTING)
        return (
            self.is_smart_module
            and self.current_limit is not None
            and numeric_value(self.runtime.get(CURRENT)) is not None
            and (external is None or flag(external) is True)
        )


    @property
    def can_authorize_charging(self) -> bool:
        """RFID runtime authorization only controls charging in RFID mode."""
        return (
            self.is_smart_module
            and flag(self.settings.get(RFID_SETTING)) is True
            and flag(self.settings.get(EXTERNAL_SETTING)) is not True
            and flag(self.runtime.get(AUTHORIZATION)) is not None
        )


class EVmateAPI:
    """Read metering data and write the SmartModul runtime setpoint."""

    def __init__(self, session: ClientSession, host: str, port: int) -> None:
        self.session = session
        self.url = URL.build(scheme="http", host=host, port=port)

    async def _read(self, endpoint: str, *, optional: bool = False) -> dict:
        try:
            async with self.session.get(
                self.url / endpoint, timeout=ClientTimeout(total=5), allow_redirects=False
            ) as response:
                if optional and response.status in (404, 405, 501):
                    return {}
                if response.status >= 300:
                    raise EVmateError(f"{endpoint}: HTTP {response.status}")
                result = await response.json(content_type=None)
        except (ClientError, TimeoutError, ValueError, UnicodeError) as err:
            raise EVmateError(f"{endpoint}: read failed") from err
        if not isinstance(result, dict):
            raise EVmateError(f"{endpoint}: expected a JSON object")
        return result

    async def read(self) -> Snapshot:
        """Identify the controller and fetch its available data."""
        settings = await self._read("updateSetting")
        readings = await self._read("updateData")
        device_type = str(settings.get("TYPE", readings.get("TYPE", ""))).strip()
        smart = device_type == "2"
        if not smart and not (
            "inp,EVSE1" in settings or "NUMBER_OF_EVSE" in settings or "NUMBER_OF_EVSE" in readings
        ):
            raise InvalidDevice("The response did not identify SmartModul or IoTMeter")
        if not any(key in readings for key in ("P1", "P2", "P3", "EV_STATE")):
            raise InvalidDevice("No EVmate measurements in updateData")
        runtime = await self._read("updateRamSetting" if smart else "updateEvse", optional=True)
        if not smart:
            readings = readings | runtime
        device_id = readings.get("ID") or settings.get("ID")
        if device_id is not None:
            device_id = str(device_id).strip()
            if device_id.lower() in {"", "0", "none", "null"}:
                device_id = None
        return Snapshot(readings, settings, runtime, smart, device_id)

    async def set_current(self, amps: int) -> None:
        """Set the runtime current limit without touching persistent settings."""
        await self._write_runtime(CURRENT, amps)

    async def authorize_charging(self, enabled: bool) -> None:
        """Grant or revoke the current session's authorization."""
        await self._write_runtime(AUTHORIZATION, int(enabled))

    async def _write_runtime(self, variable: str, value: int) -> None:
        """Send the requested command once."""
        try:
            async with self.session.post(
                self.url / "updateRamSetting",
                json={"variable": variable, "value": value},
                timeout=ClientTimeout(total=5),
                allow_redirects=False,
            ) as response:
                if response.status >= 300:
                    raise EVmateError(f"SmartModul rejected {variable}: HTTP {response.status}")
                await response.read()
        except (ClientError, TimeoutError) as err:
            raise EVmateError(f"SmartModul did not confirm the write to {variable}") from err
