from __future__ import annotations

from pathlib import Path
import struct
import zlib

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

def _render_feeder_icon_png(size: int) -> bytes:
    """Render a crisp, trademark-free minimalist smart feeder icon PNG."""
    raw_rows = bytearray()
    cx = size / 2.0
    pad = size * 0.08
    r_outer = size * 0.22

    for y in range(size):
        raw_rows.append(0)
        ny = y / size
        for x in range(size):
            nx = x / size
            dx = max(0.0, abs(x - cx) - (cx - pad - r_outer))
            dy = max(0.0, abs(y - cx) - (cx - pad - r_outer))
            dist = (dx * dx + dy * dy) ** 0.5
            if dist > r_outer:
                raw_rows.extend((0, 0, 0, 0))
                continue

            r, g, b, a = 32, 36, 44, 255
            if dist > r_outer - max(2.0, size * 0.012):
                r, g, b = 74, 82, 96

            if 0.30 <= nx <= 0.70 and 0.18 <= ny <= 0.60:
                r, g, b = 240, 243, 248
                if 0.25 <= ny <= 0.27:
                    r, g, b = 175, 184, 198
                if 0.45 <= nx <= 0.55 and 0.32 <= ny <= 0.50:
                    r, g, b = 238, 168, 68

            if 0.24 <= nx <= 0.76 and 0.64 <= ny <= 0.78:
                r, g, b = 218, 224, 234
                if 0.64 <= ny <= 0.67:
                    r, g, b = 238, 168, 68

            raw_rows.extend((r, g, b, a))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw_rows), level=6))
        + _chunk(b"IEND", b"")
    )

def _ensure_brand_icons_sync() -> None:
    """Create local brand/icon.png and brand/icon@2x.png at module import time."""
    try:
        brand_dir = Path(__file__).resolve().parent / "brand"
        brand_dir.mkdir(parents=True, exist_ok=True)
        (brand_dir / "icon.png").write_bytes(_render_feeder_icon_png(256))
        (brand_dir / "icon@2x.png").write_bytes(_render_feeder_icon_png(512))
    except Exception:
        pass

_ensure_brand_icons_sync()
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
