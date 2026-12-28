from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_TOKEN, DOMAIN
from .coordinator import XiaomiFeederCoordinator

TO_REDACT = {CONF_TOKEN, "token"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted GATE A/B diagnostics for Xiaomi Smart Pet Food Feeder 2."""
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    snap = coordinator.data

    raw_values_dump: dict[str, Any] = {}
    unsupported_dump: dict[str, int] = {}
    device_meta: dict[str, Any] = {}

    if snap is not None:
        raw_values_dump = {
            f"{siid}.{piid}": val for (siid, piid), val in sorted(snap.values.items())
        }
        unsupported_dump = dict(sorted(snap.unsupported.items()))
        device_meta = {
            "model": snap.device_info.model,
            "firmware_version": snap.device_info.firmware_version,
            "protocol_version": snap.device_info.protocol_version,
            "uptime_seconds": snap.device_info.uptime_seconds,
            "response_time_ms": snap.response_time_ms,
            "power_loss_target_warning": snap.power_loss_target_warning,
        }

    return {
        "entry": async_redact_data(
            {
                "entry_id": entry.entry_id,
                "version": entry.version,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "runtime": {
            "host": coordinator.host,
            "last_update_success": coordinator.last_update_success,
            "last_successful_update": (
                coordinator.last_successful_update.isoformat()
                if coordinator.last_successful_update
                else None
            ),
            "supported_properties_count": len(coordinator.protocol.supported_properties),
            "unsupported_properties_count": len(coordinator.protocol.unsupported_properties),
            "recent_protocol_errors": list(coordinator.protocol.last_protocol_errors),
        },
        "device_info": device_meta,
        "supported_values_siid_piid": raw_values_dump,
        "unsupported_siid_piid_codes": unsupported_dump,
    }
