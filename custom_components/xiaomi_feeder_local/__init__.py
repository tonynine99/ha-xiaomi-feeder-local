from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import XiaomiFeederCoordinator
from .schedule import HardwareScheduleEntry

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
]


def _get_coordinator(hass: HomeAssistant, call: ServiceCall) -> XiaomiFeederCoordinator:
    entries = hass.data.get(DOMAIN, {})
    if not entries:
        raise HomeAssistantError("No Xiaomi Feeder Local instance configured.")
    entry_id = call.data.get("entry_id")
    if entry_id and entry_id in entries:
        return entries[entry_id]
    return next(iter(entries.values()))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Xiaomi Smart Pet Food Feeder 2 (Local) from a config entry."""
    coordinator = XiaomiFeederCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services(hass)
    return True


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "dispense"):
        return

    async def handle_dispense(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        portions = call.data["portions"]
        await coord.async_dispense_portions(portions)

    async def handle_refresh(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        await coord.async_request_refresh()

    async def handle_ack_unknown(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        await coord.transactions.async_acknowledge_unknown()
        await coord.async_request_refresh()

    async def handle_calibrate(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        await coord.async_calibrate_scale(bool(call.data.get("confirm_empty_bowl", False)))

    async def handle_reset_desiccant(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        await coord.async_reset_desiccant_tracker()

    async def handle_set_schedule(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call)
        raw_entries = call.data.get("entries", [])
        parsed = [
            HardwareScheduleEntry(
                hour=int(item["hour"]),
                minute=int(item["minute"]),
                portions=int(item["portions"]),
                enabled=bool(item.get("enabled", True)),
            )
            for item in raw_entries
        ]
        await coord.async_write_hardware_schedule(parsed)

    hass.services.async_register(
        DOMAIN,
        "dispense",
        handle_dispense,
        schema=vol.Schema(
            {
                vol.Required("portions"): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )
    hass.services.async_register(DOMAIN, "refresh", handle_refresh)
    hass.services.async_register(DOMAIN, "acknowledge_unknown_transaction", handle_ack_unknown)
    hass.services.async_register(
        DOMAIN,
        "calibrate_scale",
        handle_calibrate,
        schema=vol.Schema(
            {
                vol.Required("confirm_empty_bowl"): cv.boolean,
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )
    hass.services.async_register(DOMAIN, "reset_desiccant_tracker", handle_reset_desiccant)
    hass.services.async_register(
        DOMAIN,
        "set_schedule",
        handle_set_schedule,
        schema=vol.Schema(
            {
                vol.Required("entries"): list,
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
