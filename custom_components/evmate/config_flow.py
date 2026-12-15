"""Set up EVmate by validating the local endpoint with read-only requests."""

import ipaddress
import re

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import DOMAIN
from .api import DEFAULT_PORT, EVmateAPI, EVmateError, InvalidDevice

_HOSTNAME = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*", re.I)


def _host(value: str) -> str:
    value = value.strip().rstrip(".")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        if len(value) <= 253 and _HOSTNAME.fullmatch(value):
            return value.lower()
        raise vol.Invalid("Enter an IP address or hostname") from None


class EVmateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Store one validated local wallbox per device ID."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._async_configure("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._async_configure("reconfigure", user_input)

    async def _async_configure(self, step_id, user_input):
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        defaults = entry.data if entry else {}
        errors = {}
        if user_input is not None:
            try:
                host = _host(user_input[CONF_HOST])
            except vol.Invalid:
                errors[CONF_HOST] = "invalid_host"
            else:
                port = user_input[CONF_PORT]
                normalized = {CONF_HOST: host, CONF_PORT: port}
                client = EVmateAPI(async_get_clientsession(self.hass), host, port)
                try:
                    data = await client.read()
                except InvalidDevice:
                    errors["base"] = "invalid_device"
                except EVmateError:
                    errors["base"] = "cannot_connect"
                else:
                    identifier = (
                        f"{'smart' if data.is_smart_module else 'meter'}:{data.device_id}"
                        if data.device_id
                        else f"address:{host}:{port}"
                    )
                    if entry and entry.unique_id and not entry.unique_id.startswith("address:"):
                        await self.async_set_unique_id(identifier)
                        self._abort_if_unique_id_mismatch()
                    if any(
                        (not entry or other.entry_id != entry.entry_id)
                        and (other.unique_id == identifier or other.data == normalized)
                        for other in self._async_current_entries()
                    ):
                        return self.async_abort(reason="already_configured")
                    if entry:
                        return self.async_update_reload_and_abort(entry, data_updates=normalized)
                    await self.async_set_unique_id(identifier)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"EVmate {'SmartModul' if data.is_smart_module else 'IoTMeter'}",
                        data=normalized,
                    )
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, user_input or defaults),
            errors=errors,
        )
