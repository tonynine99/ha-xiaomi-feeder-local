from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .analytics import DailyAnalyticsSnapshot, FeederAnalyticsEngine
from .const import (
    CONF_HOST,
    CONF_NAME,
    CONF_TOKEN,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    MIOT_URN_IV2001,
    MODEL_IV2001,
    PROP_BOWL_ERROR,
    PROP_BOWL_WEIGHT,
    PROP_HARDWARE_SCHEDULE,
    PROP_TARGET_PORTIONS,
)
from .protocol import (
    FeederAuthenticationError,
    FeederCalibrationError,
    FeederConnectionError,
    FeederDeviceInfo,
    FeederSafetyError,
    XiaomiFeederLocalProtocol,
)
from .safety import FeederSafetyEngine, SafetyConfig
from .schedule import (
    HardwareScheduleEntry,
    ParsedHardwareSchedule,
    parse_hardware_schedule,
    validate_schedule_entries,
)
from .transaction import FeedingTransactionManager, FeedingTransactionRecord

_LOGGER = logging.getLogger(__name__)

@dataclass
class FeederSnapshot:
    """Unified snapshot of hardware properties, safety state, and local analytics."""

    values: dict[tuple[int, int], Any] = field(default_factory=dict)
    unsupported: dict[str, int] = field(default_factory=dict)
    response_time_ms: float = 0.0
    last_seen: datetime | None = None
    device_info: FeederDeviceInfo = field(default_factory=FeederDeviceInfo)
    power_loss_target_warning: bool = False
    parsed_schedule: ParsedHardwareSchedule = field(
        default_factory=lambda: ParsedHardwareSchedule(0, [], "")
    )
    analytics: DailyAnalyticsSnapshot = field(default_factory=DailyAnalyticsSnapshot)

class XiaomiFeederCoordinator(DataUpdateCoordinator[FeederSnapshot]):
    """Coordinator for Xiaomi Smart Pet Food Feeder 2 (LAN-only, safety-first)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        opts = {**entry.data, **entry.options}
        self.host: str = str(opts[CONF_HOST]).strip()
        self.token: str = str(opts[CONF_TOKEN]).strip()
        self.device_name: str = str(opts.get(CONF_NAME) or DEFAULT_NAME)
        self.device_uid: str = str(entry.unique_id or self.host)
        self.selected_portions: int = 1

        self.protocol = XiaomiFeederLocalProtocol(host=self.host, token=self.token)
        self.analytics = FeederAnalyticsEngine(hass=hass, device_id=self.device_uid)

        st = self.analytics.state
        self.safety = FeederSafetyEngine(
            SafetyConfig(
                safety_lock_enabled=st.safety_lock_enabled,
                max_single_portions=st.max_single_portions,
                daily_portion_limit=st.daily_portion_limit,
                daily_gram_limit=st.daily_gram_limit,
                grams_per_portion=st.grams_per_portion,
            )
        )
        self.transactions = FeedingTransactionManager(
            hass=hass,
            device_id=self.device_uid,
            protocol=self.protocol,
            safety=self.safety,
        )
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
            identifiers={(DOMAIN, self.device_uid)},
            name=self.device_name,
            manufacturer="Xiaomi",
            model=f"Smart Pet Food Feeder 2 ({MODEL_IV2001}) • Local by TN9",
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

        unsafe_target = self.safety.is_target_measure_unsafe(poll_res.values)
        if unsafe_target:
            _LOGGER.warning(
                "Feeder PIID 7 is >= 10 (%s) — power-loss reset detected!",
                poll_res.values.get(PROP_TARGET_PORTIONS),
            )

        raw_sched = poll_res.values.get(PROP_HARDWARE_SCHEDULE)
        parsed_sched = parse_hardware_schedule(
            str(raw_sched) if raw_sched is not None else None
        )

        raw_bowl_w = poll_res.values.get(PROP_BOWL_WEIGHT)
        bowl_w = int(raw_bowl_w) if raw_bowl_w is not None else None
        raw_bowl_err = poll_res.values.get(PROP_BOWL_ERROR)
        bowl_err = bool(int(raw_bowl_err) if isinstance(raw_bowl_err, int) else raw_bowl_err)

        daily_stats = self.analytics.compute_daily_snapshot(
            records=self.transactions.records,
            current_hw_schedule=parsed_sched.raw_value,
            bowl_weight=bowl_w,
            bowl_error=bowl_err,
        )

        return FeederSnapshot(
            values=poll_res.values,
            unsupported=poll_res.unsupported,
            response_time_ms=poll_res.response_time_ms,
            last_seen=now_utc,
            device_info=poll_res.device_info,
            power_loss_target_warning=unsafe_target,
            parsed_schedule=parsed_sched,
            analytics=daily_stats,
        )

    async def async_set_hw_property(self, siid: int, piid: int, value: Any) -> None:
        try:
            await self.hass.async_add_executor_job(
                self.protocol.set_property_with_readback_sync, siid, piid, value
            )
            await self.async_request_refresh()
        except Exception as err:
            raise HomeAssistantError(f"Failed setting {siid}.{piid}: {err}") from err

    async def async_dispense_portions(self, portions: int) -> FeedingTransactionRecord:
        hw_vals = self.data.values if self.data else None
        uptime = self.data.device_info.uptime_seconds if self.data else None
        daily = (
            self.data.analytics
            if self.data
            else self.analytics.compute_daily_snapshot(self.transactions.records)
        )
        try:
            rec = await self.transactions.async_execute_dispense(
                portions=portions,
                hw_values=hw_vals,
                uptime_seconds=uptime,
                portions_dispensed_today=daily.portions_today,
                grams_dispensed_today=daily.grams_dispensed_today,
            )
            await self.hass.async_add_executor_job(
                self.analytics.record_completed_dispense, rec
            )
            await self.async_request_refresh()
            return rec
        except FeederSafetyError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(str(err)) from err
        except Exception as err:
            await self.async_request_refresh()
            raise HomeAssistantError(f"Dispense error: {err}") from err

    async def async_dispense_selected_portions(self) -> None:
        """Repeat the proven 1-portion dispense cycle N times sequentially."""
        count = max(1, min(5, int(self.selected_portions)))
        if count > self.safety.config.max_single_portions:
            raise HomeAssistantError(
                f"Blocked: selected {count} portion(s) exceeds Max Single Feed Limit ({self.safety.config.max_single_portions})."
            )
        for step in range(count):
            await self.async_dispense_portions(1)
            if step < count - 1:
                await asyncio.sleep(4.0)

    async def async_calibrate_scale(self, confirm_empty_bowl: bool) -> None:
        if not confirm_empty_bowl:
            raise HomeAssistantError(
                "Calibration aborted: confirm_empty_bowl must be True."
            )
        if self.data and self.data.values.get(PROP_BOWL_WEIGHT) not in (0, None):
            raise FeederCalibrationError(
                f"Bowl is not empty (weight={self.data.values.get(PROP_BOWL_WEIGHT)}g). Empty the bowl before calibrating."
            )
        await self.hass.async_add_executor_job(self.protocol.calibrate_scale_sync)
        self.analytics.state.last_calibration_iso = datetime.now(timezone.utc).isoformat()
        await self.hass.async_add_executor_job(self.analytics.save_state_sync)
        await self.async_request_refresh()

    async def async_reset_desiccant_tracker(self) -> None:
        self.analytics.state.desiccant_replacement_iso = datetime.now(timezone.utc).isoformat()
        await self.hass.async_add_executor_job(self.analytics.save_state_sync)
        await self.async_request_refresh()

    async def async_refill_hopper_full(self) -> None:
        await self.hass.async_add_executor_job(self.analytics.refill_hopper_full)
        await self.async_request_refresh()

    async def async_write_hardware_schedule(
        self, entries: list[HardwareScheduleEntry]
    ) -> None:
        validate_schedule_entries(
            entries=entries,
            max_entries=35,
            max_portions_per_meal=self.safety.config.max_single_portions,
        )
        header = self.data.parsed_schedule.header_flag if self.data else 0
        encoded = ParsedHardwareSchedule(
            header_flag=header, entries=entries, raw_value=""
        ).encode()
        await self.async_set_hw_property(
            PROP_HARDWARE_SCHEDULE[0], PROP_HARDWARE_SCHEDULE[1], encoded
        )
        self.analytics.state.desired_schedule_encoded = encoded
        await self.hass.async_add_executor_job(self.analytics.save_state_sync)
