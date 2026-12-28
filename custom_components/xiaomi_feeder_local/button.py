from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            FeederDispenseOneButton(coordinator),
            FeederDispenseSelectedButton(coordinator),
            FeederRefillHopperButton(coordinator),
            FeederRefreshButton(coordinator),
            FeederAcknowledgeUnknownButton(coordinator),
            FeederResetDesiccantButton(coordinator),
            FeederCalibrateScaleButton(coordinator),
            FeederClearScheduleButton(coordinator),
        ]
    )

class _BaseFeederButton(CoordinatorEntity[FeederSnapshot], ButtonEntity):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: XiaomiFeederCoordinator, key: str, name: str, icon: str
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = coordinator.device_info

class FeederDispenseOneButton(_BaseFeederButton):
    """Guarded button that strictly requests 1 explicit portion through the transaction manager."""

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator, "feed_one_portion", "Feed One Portion", "mdi:food-drumstick")

    async def async_press(self) -> None:
        await self.coordinator.async_dispense_portions(1)

class FeederDispenseSelectedButton(_BaseFeederButton):
    """Safely repeats the proven 1-portion cycle N times based on Portions to Dispense."""

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(
            coordinator,
            "feed_selected_portions",
            "Feed Selected Portions",
            "mdi:food-drumstick-outline",
        )

    async def async_press(self) -> None:
        await self.coordinator.async_dispense_selected_portions()

class FeederRefillHopperButton(_BaseFeederButton):
    """Reset estimated hopper remaining grams to full configured hopper capacity."""

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator, "refill_hopper_full", "Refill Hopper (Full)", "mdi:silo")
        self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.coordinator.async_refill_hopper_full()

class FeederRefreshButton(_BaseFeederButton):
    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator, "refresh", "Refresh Status", "mdi:refresh")
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()

class FeederAcknowledgeUnknownButton(_BaseFeederButton):
    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(
            coordinator,
            "acknowledge_unknown",
            "Acknowledge Unknown Transaction",
            "mdi:check-decagram",
        )
        self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.coordinator.transactions.async_acknowledge_unknown()
        await self.coordinator.async_request_refresh()

class FeederResetDesiccantButton(_BaseFeederButton):
    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(
            coordinator,
            "reset_desiccant",
            "Reset Desiccant Tracker",
            "mdi:water-check",
        )
        self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.coordinator.async_reset_desiccant_tracker()

class FeederCalibrateScaleButton(_BaseFeederButton):
    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(
            coordinator,
            "calibrate_scale",
            "Calibrate Empty Scale",
            "mdi:scale-balance",
        )
        self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.coordinator.async_calibrate_scale(confirm_empty_bowl=True)

class FeederClearScheduleButton(_BaseFeederButton):
    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(
            coordinator,
            "clear_schedule",
            "Clear Hardware Schedule",
            "mdi:calendar-remove",
        )
        self._attr_entity_category = EntityCategory.CONFIG

    async def async_press(self) -> None:
        await self.coordinator.async_write_hardware_schedule([])
