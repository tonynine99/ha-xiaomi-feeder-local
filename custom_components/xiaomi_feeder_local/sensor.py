from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    PROP_BACKUP_BATTERY,
    PROP_BOWL_WEIGHT,
    PROP_DAILY_BOWL_FOOD,
    PROP_DESICCANT_DAYS,
    PROP_DESICCANT_REMAINING,
    PROP_DEVICE_TIMEZONE,
    PROP_DISPENSE_PROGRESS,
    PROP_EATEN_FOOD,
    PROP_FOOD_LEVEL,
    PROP_FOOD_LEVEL_STATUS,
    PROP_HARDWARE_SCHEDULE,
    PROP_INTAKE_DIFF,
    PROP_LAST_DISPENSED_MEASURE,
    PROP_LAST_FEEDING_TIME,
    PROP_LAST_FEEDING_TYPE,
    PROP_MAX_SCHEDULE_ENTRIES,
    PROP_PLAN_PROGRESS,
    PROP_SCHEDULE_PROGRESS,
    PROP_TARGET_PORTIONS,
)
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator


@dataclass(frozen=True, kw_only=True)
class FeederSensorDescription(SensorEntityDescription):
    """Describe a Read-Only feeder sensor."""

    prop: tuple[int, int] | None = None
    value_fn: Callable[[FeederSnapshot], Any] | None = None
    hide_if_constant_zero: bool = False


SENSORS: tuple[FeederSensorDescription, ...] = (
    FeederSensorDescription(
        key="bowl_weight",
        name="Bowl Weight",
        prop=PROP_BOWL_WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FeederSensorDescription(
        key="eaten_food",
        name="Eaten Food Measure",
        prop=PROP_EATEN_FOOD,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    FeederSensorDescription(
        key="daily_bowl_food",
        name="Daily Bowl Food",
        prop=PROP_DAILY_BOWL_FOOD,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FeederSensorDescription(
        key="intake_difference",
        name="Intake Difference",
        prop=PROP_INTAKE_DIFF,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FeederSensorDescription(
        key="food_level",
        name="Food Left Level",
        prop=PROP_FOOD_LEVEL,
        icon="mdi:silo",
    ),
    FeederSensorDescription(
        key="food_level_status",
        name="Food Level Status",
        prop=PROP_FOOD_LEVEL_STATUS,
        icon="mdi:information-outline",
    ),
    FeederSensorDescription(
        key="target_portions",
        name="Target Feeding Measure (PIID 7)",
        prop=PROP_TARGET_PORTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:numeric",
    ),
    FeederSensorDescription(
        key="last_dispensed_measure",
        name="Last Dispensed Measure",
        prop=PROP_LAST_DISPENSED_MEASURE,
        icon="mdi:food-drumstick",
    ),
    FeederSensorDescription(
        key="last_feeding_type",
        name="Last Feeding Type",
        prop=PROP_LAST_FEEDING_TYPE,
        icon="mdi:tag-outline",
    ),
    FeederSensorDescription(
        key="last_feeding_time",
        name="Last Feeding Timestamp",
        prop=PROP_LAST_FEEDING_TIME,
        icon="mdi:clock-outline",
    ),
    FeederSensorDescription(
        key="dispense_progress",
        name="Dispense Progress",
        prop=PROP_DISPENSE_PROGRESS,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:progress-clock",
    ),
    FeederSensorDescription(
        key="plan_progress",
        name="Feeding Plan Progress",
        prop=PROP_PLAN_PROGRESS,
        icon="mdi:calendar-check",
    ),
    FeederSensorDescription(
        key="schedule_progress",
        name="Schedule Execution Progress",
        prop=PROP_SCHEDULE_PROGRESS,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:calendar-clock",
    ),
    FeederSensorDescription(
        key="hardware_schedule",
        name="Hardware Schedule Raw",
        prop=PROP_HARDWARE_SCHEDULE,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:code-json",
    ),
    FeederSensorDescription(
        key="max_schedule_entries",
        name="Maximum Schedule Entries",
        prop=PROP_MAX_SCHEDULE_ENTRIES,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:counter",
    ),
    FeederSensorDescription(
        key="backup_battery",
        name="Backup Battery Raw (SIID 4)",
        prop=PROP_BACKUP_BATTERY,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:battery-unknown",
    ),
    FeederSensorDescription(
        key="desiccant_remaining",
        name="Desiccant Remaining Level (HW)",
        prop=PROP_DESICCANT_REMAINING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        hide_if_constant_zero=True,
        icon="mdi:water-percent",
    ),
    FeederSensorDescription(
        key="desiccant_days",
        name="Desiccant Remaining Days (HW)",
        prop=PROP_DESICCANT_DAYS,
        native_unit_of_measurement=UnitOfTime.DAYS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        hide_if_constant_zero=True,
        icon="mdi:calendar-range",
    ),
    FeederSensorDescription(
        key="device_timezone",
        name="Device Timezone",
        prop=PROP_DEVICE_TIMEZONE,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:map-clock",
    ),
    FeederSensorDescription(
        key="response_time",
        name="LAN Response Time",
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda snap: snap.response_time_ms,
        icon="mdi:timer-outline",
    ),
    FeederSensorDescription(
        key="last_seen",
        name="Last Seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda snap: snap.last_seen,
    ),
    FeederSensorDescription(
        key="firmware_version",
        name="Firmware Version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda snap: snap.device_info.firmware_version,
        icon="mdi:chip",
    ),
    FeederSensorDescription(
        key="protocol_version",
        name="MiIO Protocol Version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda snap: snap.device_info.protocol_version,
        icon="mdi:protocol",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(FeederSensorEntity(coordinator, desc) for desc in SENSORS)


class FeederSensorEntity(CoordinatorEntity[FeederSnapshot], SensorEntity):
    """Read-Only sensor entity for Xiaomi Smart Pet Food Feeder 2."""

    entity_description: FeederSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        description: FeederSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        uid_base = coordinator.entry.unique_id or coordinator.host
        self._attr_unique_id = f"{uid_base}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        if not super().available or self.coordinator.data is None:
            return False
        if self.entity_description.prop is not None:
            if self.entity_description.prop not in self.coordinator.data.values:
                return False
            val = self.coordinator.data.values.get(self.entity_description.prop)
            if self.entity_description.hide_if_constant_zero and val == 0:
                return False
        return True

    @property
    def native_value(self) -> Any:
        snap = self.coordinator.data
        if snap is None:
            return None
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(snap)
        if self.entity_description.prop is not None:
            val = snap.values.get(self.entity_description.prop)
            if isinstance(val, (dict, list)):
                return str(val)[:250]
            return val
        return None
