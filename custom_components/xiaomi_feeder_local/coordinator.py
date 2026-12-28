from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_HOST,
    CONF_NAME,
    CONF_TOKEN,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    MIOT_URN_IV2001,
    MODEL_IV2001,
    POWER_LOSS_UNSAFE_DEFAULT,
    PROP_TARGET_PORTIONS,
)
from .protocol import (
    FeederAuthenticationError,
    FeederConnectionError,
    FeederDeviceInfo,
    XiaomiFeederLocalProtocol,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class FeederSnapshot:
    """Normalized snapshot of hardware properties and connection telemetry."""

    values: dict[tuple[int, int], Any] = field(default_factory=dict)
    unsupported: dict[str, int] = field(default_factory=dict)
    response_time_ms: float = 0.0
    last_seen: datetime | None = None
    device_info: FeederDeviceInfo = field(default_factory=FeederDeviceInfo)
    power_loss_target_warning: bool = False


class XiaomiFeederCoordinator(DataUpdateCoordinator[FeederSnapshot]):
    """Read-Only GATE A/B coordinator for Xiaomi Smart Pet Food Feeder 2."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        opts = {**entry.data, **entry.options}
        self.host: str = str(opts[CONF_HOST]).strip()
        self.token: str = str(opts[CONF_TOKEN]).strip()
        self.device_name: str = str(opts.get(CONF_NAME) or DEFAULT_NAME)

        self.protocol = XiaomiFeederLocalProtocol(host=self.host, token=self.token)
        self.last_successful_update: datetime | None = None

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.host}",
            update_interval=timedelta(seconds=DEFAULT_POLL_INTERVAL),
        )

    @property
    def device_info(self) -> DeviceInfo:
        fw = self.data.device_info.firmware_version if self.data else None
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.unique_id or self.host)},
            name=self.device_name,
            manufacturer="Xiaomi",
            model=f"Smart Pet Food Feeder 2 ({MODEL_IV2001})",
            sw_version=fw or MIOT_URN_IV2001,
            configuration_url="https://github.com",
        )

    async def _async_update_data(self) -> FeederSnapshot:
        try:
            poll_res = await self.hass.async_add_executor_job(
                self.protocol.poll_all_properties_sync
            )
        except FeederAuthenticationError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FeederConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected feeder poll error: {err}") from err

        now_utc = datetime.now(timezone.utc)
        self.last_successful_update = now_utc

        raw_target = poll_res.values.get(PROP_TARGET_PORTIONS)
        unsafe_target = False
        try:
            if raw_target is not None and int(raw_target) >= POWER_LOSS_UNSAFE_DEFAULT:
                unsafe_target = True
                _LOGGER.warning(
                    "Feeder target measure (PIID 7) is %s (possible power-loss reset to 10); explicit action parameter remains enforced",
                    raw_target,
                )
        except (TypeError, ValueError):
            pass

        return FeederSnapshot(
            values=poll_res.values,
            unsupported=poll_res.unsupported,
            response_time_ms=poll_res.response_time_ms,
            last_seen=now_utc,
            device_info=poll_res.device_info,
            power_loss_target_warning=unsafe_target,
        )
