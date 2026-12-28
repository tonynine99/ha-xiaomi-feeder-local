from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    PROP_INTAKE_THRESHOLD,
    PROP_REFILL_CYCLE,
    PROP_TARGET_PORTIONS,
)
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator


@dataclass(frozen=True, kw_only=True)
class FeederHwNumberDescription(NumberEntityDescription):
    """Describe a writable hardware number property."""

    prop: tuple[int, int]


HW_NUMBERS: tuple[FeederHwNumberDescription, ...] = (
    FeederHwNumberDescription(
        key="target_portions_hw",
        name="Hardware Target Measure (PIID 7)",
        prop=PROP_TARGET_PORTIONS,
        native_min_value=1,
        native_max_value=5,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:numeric",
    ),
    FeederHwNumberDescription(
        key="intake_threshold",
        name="Food Intake Threshold",
        prop=PROP_INTAKE_THRESHOLD,
        native_min_value=1,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:percent",
    ),
    FeederHwNumberDescription(
        key="refill_cycle",
        name="Meal Refill Reminder Cycle",
        prop=PROP_REFILL_CYCLE,
        native_min_value=1,
        native_max_value=30,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.DAYS,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        icon="mdi:calendar-refresh",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[NumberEntity] = [
        FeederHardwareNumber(coordinator, desc) for desc in HW_NUMBERS
    ]
    entities.extend(
        [
            FeederSoftwareLimitNumber(
                coordinator,
                key="max_single_feed",
                name="Max Single Feed Limit",
                min_val=1,
                max_val=5,
                step=1,
                unit=None,
                icon="mdi:shield-check",
                attr_name="max_single_portions",
            ),
            FeederSoftwareLimitNumber(
                coordinator,
                key="daily_portion_limit",
                name="Daily Portion Limit",
                min_val=1,
                max_val=30,
                step=1,
                unit=None,
                icon="mdi:counter",
                attr_name="daily_portion_limit",
            ),
            FeederSoftwareLimitNumber(
                coordinator,
                key="daily_gram_limit",
                name="Daily Gram Limit",
                min_val=10,
                max_val=500,
                step=5,
                unit=UnitOfMass.GRAMS,
                icon="mdi:scale",
                attr_name="daily_gram_limit",
            ),
            FeederSoftwareLimitNumber(
                coordinator,
                key="grams_per_portion_cal",
                name="Calibrated Grams per Portion",
                min_val=5,
                max_val=25,
                step=0.5,
                unit=UnitOfMass.GRAMS,
                icon="mdi:scale-balance",
                attr_name="grams_per_portion",
            ),
            FeederHopperCapacityNumber(coordinator),
        ]
    )
    async_add_entities(entities)


class FeederHardwareNumber(CoordinatorEntity[FeederSnapshot], NumberEntity):
    """Hardware-backed number entity with readback verification."""

    entity_description: FeederHwNumberDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        description: FeederHwNumberDescription,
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
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        val = self.coordinator.data.values.get(self.entity_description.prop)
        return float(val) if val is not None else None

    async def async_set_native_value(self, value: float) -> None:
        siid, piid = self.entity_description.prop
        await self.coordinator.async_set_hw_property(siid, piid, int(round(value)))


class FeederSoftwareLimitNumber(CoordinatorEntity[FeederSnapshot], NumberEntity):
    """Software-enforced safety limit persisted in Home Assistant."""

    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        *,
        key: str,
        name: str,
        min_val: float,
        max_val: float,
        step: float,
        unit: str | None,
        icon: str,
        attr_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_{key}"
        self._attr_name = name
        self._attr_native_min_value = min_val
        self._attr_native_max_value = max_val
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_device_info = coordinator.device_info
        self._attr_key = attr_name

    @property
    def native_value(self) -> float | None:
        val: Any = getattr(self.coordinator.safety.config, self._attr_key, None)
        return float(val) if val is not None else None

    async def async_set_native_value(self, value: float) -> None:
        typed_val: Any = float(value) if self._attr_key == "grams_per_portion" else int(round(value))
        setattr(self.coordinator.safety.config, self._attr_key, typed_val)
        setattr(self.coordinator.analytics.state, self._attr_key, typed_val)
        await self.hass.async_add_executor_job(self.coordinator.analytics.save_state_sync)
        self.async_write_ha_state()


class FeederHopperCapacityNumber(CoordinatorEntity[FeederSnapshot], NumberEntity):
    """Configured total hopper capacity in grams for local inventory estimation."""

    _attr_has_entity_name = True
    _attr_name = "Hopper Capacity"
    _attr_native_min_value = 200
    _attr_native_max_value = 5000
    _attr_native_step = 50
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:silo"

    def __init__(self, coordinator: XiaomiFeederCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_hopper_capacity"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float:
        return float(self.coordinator.analytics.state.hopper_capacity_grams)

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.analytics.state.hopper_capacity_grams = int(round(value))
        await self.hass.async_add_executor_job(self.coordinator.analytics.save_state_sync)
        await self.coordinator.async_request_refresh()
