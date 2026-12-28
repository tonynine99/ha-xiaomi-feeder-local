from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    PROP_ANTI_STACKING,
    PROP_CHILD_LOCK,
    PROP_DND_MODE,
    PROP_GRAIN_COMPENSATION,
    PROP_LOW_INTAKE_ALERT,
    PROP_PLAN_DISPLAY,
    PROP_REFILL_REMINDER,
    PROP_SCHEDULE_ENABLED,
)
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator

@dataclass(frozen=True, kw_only=True)
class FeederSwitchDescription(SwitchEntityDescription):
    """Describe a hardware or safety switch."""

    prop: tuple[int, int] | None = None
    is_bool_wire: bool = False

HW_SWITCHES: tuple[FeederSwitchDescription, ...] = (
    FeederSwitchDescription(
        key="child_lock",
        name="Child Lock",
        prop=PROP_CHILD_LOCK,
        is_bool_wire=True,
        icon="mdi:lock",
    ),
    FeederSwitchDescription(
        key="do_not_disturb",
        name="Do Not Disturb Mode",
        prop=PROP_DND_MODE,
        icon="mdi:bell-off",
    ),
    FeederSwitchDescription(
        key="schedule_enabled",
        name="Hardware Schedule Enabled",
        prop=PROP_SCHEDULE_ENABLED,
        icon="mdi:calendar-check",
    ),
    FeederSwitchDescription(
        key="grain_compensation",
        name="Automatic Grain Compensation",
        prop=PROP_GRAIN_COMPENSATION,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:grain",
    ),
    FeederSwitchDescription(
        key="anti_stacking",
        name="Prevent Food Stacking",
        prop=PROP_ANTI_STACKING,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:layers-off",
    ),
    FeederSwitchDescription(
        key="refill_reminder",
        name="Meal Refill Reminder",
        prop=PROP_REFILL_REMINDER,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:bell-ring",
    ),
    FeederSwitchDescription(
        key="plan_display",
        name="Plan Progress Display",
        prop=PROP_PLAN_DISPLAY,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:monitor",
    ),
    FeederSwitchDescription(
        key="low_intake_alert",
        name="Low Intake Alert",
        prop=PROP_LOW_INTAKE_ALERT,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:alert-circle-outline",
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = [FeederSafetyLockSwitch(coordinator)]
    entities.extend(FeederHardwareSwitch(coordinator, desc) for desc in HW_SWITCHES)
    async_add_entities(entities)

class FeederSafetyLockSwitch(CoordinatorEntity[FeederSnapshot], SwitchEntity):
    """Master software safety latch blocking all dispensing commands when ON."""

    _attr_has_entity_name = True
    _attr_name = "Dispense Safety Lock"
    _attr_icon = "mdi:shield-lock"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_safety_lock"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        return self.coordinator.safety.config.safety_lock_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.safety.config.safety_lock_enabled = True
        self.coordinator.analytics.state.safety_lock_enabled = True
        await self.hass.async_add_executor_job(self.coordinator.analytics.save_state_sync)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.safety.config.safety_lock_enabled = False
        self.coordinator.analytics.state.safety_lock_enabled = False
        await self.hass.async_add_executor_job(self.coordinator.analytics.save_state_sync)
        self.async_write_ha_state()

class FeederHardwareSwitch(CoordinatorEntity[FeederSnapshot], SwitchEntity):
    """Hardware switch mapped to SIID 3 / SIID 5 boolean or 0/1 MIoT property."""

    entity_description: FeederSwitchDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        description: FeederSwitchDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_uid}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        if not super().available or self.coordinator.data is None:
            return False
        return self.entity_description.prop in self.coordinator.data.values

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None or self.entity_description.prop is None:
            return None
        raw = self.coordinator.data.values.get(self.entity_description.prop)
        if raw is None:
            return None
        if isinstance(raw, bool):
            return raw
        return int(raw) != 0

    async def async_turn_on(self, **kwargs: Any) -> None:
        assert self.entity_description.prop is not None
        siid, piid = self.entity_description.prop
        wire_val: Any = True if self.entity_description.is_bool_wire else 1
        await self.coordinator.async_set_hw_property(siid, piid, wire_val)

    async def async_turn_off(self, **kwargs: Any) -> None:
        assert self.entity_description.prop is not None
        siid, piid = self.entity_description.prop
        wire_val: Any = False if self.entity_description.is_bool_wire else 0
        await self.coordinator.async_set_hw_property(siid, piid, wire_val)
