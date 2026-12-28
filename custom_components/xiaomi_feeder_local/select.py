from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, PROP_DISPLAY_MODE
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator

DISPLAY_MODE_MAP: dict[int, str] = {
    0: "remaining_bowl_grams",
    1: "eaten_grams",
    2: "percentage",
}
DISPLAY_MODE_REV: dict[str, int] = {v: k for k, v in DISPLAY_MODE_MAP.items()}

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            FeederPortionsSelect(coordinator),
            FeederDisplayModeSelect(coordinator),
            FeederUnitSelect(coordinator),
        ]
    )

class FeederPortionsSelect(CoordinatorEntity[FeederSnapshot], SelectEntity):
    """Dropdown selector (1..5) for safe repeated 1-portion dispensing."""

    _attr_has_entity_name = True
    _attr_name = "Portions to Dispense"
    _attr_icon = "mdi:numeric-1-box-multiple-outline"
    _attr_options = ["1", "2", "3", "4", "5"]

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_selected_portions"
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str:
        return str(self.coordinator.selected_portions)

    async def async_select_option(self, option: str) -> None:
        self.coordinator.selected_portions = int(option)
        self.async_write_ha_state()

class FeederDisplayModeSelect(CoordinatorEntity[FeederSnapshot], SelectEntity):
    """Select screen display mode on the feeder (SIID 5 / PIID 18)."""

    _attr_has_entity_name = True
    _attr_name = "Display Mode"
    _attr_icon = "mdi:monitor-dashboard"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(DISPLAY_MODE_REV.keys())

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_display_mode"
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str | None:
        if self.coordinator.data is None:
            return None
        raw = self.coordinator.data.values.get(PROP_DISPLAY_MODE)
        if raw is None:
            return None
        return DISPLAY_MODE_MAP.get(int(raw), "remaining_bowl_grams")

    async def async_select_option(self, option: str) -> None:
        code = DISPLAY_MODE_REV.get(option, 0)
        await self.coordinator.async_set_hw_property(
            PROP_DISPLAY_MODE[0], PROP_DISPLAY_MODE[1], code
        )

class FeederUnitSelect(CoordinatorEntity[FeederSnapshot], SelectEntity):
    """Select display unit in HA (defaults strictly to portions)."""

    _attr_has_entity_name = True
    _attr_name = "Feeding Unit"
    _attr_icon = "mdi:scale-unbalanced"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = ["portions", "calibrated_grams"]

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_feeding_unit"
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str:
        return self.coordinator.analytics.state.feeding_unit

    async def async_select_option(self, option: str) -> None:
        self.coordinator.analytics.state.feeding_unit = option
        await self.hass.async_add_executor_job(self.coordinator.analytics.save_state_sync)
        self.async_write_ha_state()
