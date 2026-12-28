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
    PROP_DISPENSE_PROGRESS,
    PROP_EATEN_FOOD,
    PROP_FOOD_LEVEL,
    PROP_INTAKE_DIFF,
    PROP_MAX_SCHEDULE_ENTRIES,
    PROP_PLAN_PROGRESS,
    PROP_SCHEDULE_ENABLED,
    PROP_SCHEDULE_PROGRESS,
    PROP_TARGET_PORTIONS,
)
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator


@dataclass(frozen=True, kw_only=True)
class FeederSensorDescription(SensorEntityDescription):
    """Describe a hardware or software-derived feeder sensor."""

    prop: tuple[int, int] | None = None
    coord_fn: Callable[[XiaomiFeederCoordinator, FeederSnapshot], Any] | None = None
    hide_if_constant_zero: bool = False


def _format_schedule_with_state(snap: FeederSnapshot) -> str:
    raw_en = snap.values.get(PROP_SCHEDULE_ENABLED)
    is_active = bool(int(raw_en) if isinstance(raw_en, int) else raw_en)
    prefix = "[Active] " if is_active else "[Disabled] "
    return f"{prefix}{snap.parsed_schedule.summary()}"


SENSORS: tuple[FeederSensorDescription, ...] = (
    # Real Hardware Readings
    FeederSensorDescription(
        key="bowl_weight",
        name="Bowl Weight",
        prop=PROP_BOWL_WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FeederSensorDescription(
        key="bowl_status",
        name="Bowl Status",
        coord_fn=lambda _c, snap: snap.analytics.bowl_status,
        icon="mdi:bowl-mix",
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
        key="target_portions",
        name="Hardware Target Measure (PIID 7)",
        prop=PROP_TARGET_PORTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:numeric",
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
        key="hardware_schedule_parsed",
        name="Hardware Schedule",
        coord_fn=lambda _c, snap: _format_schedule_with_state(snap),
        icon="mdi:calendar-text",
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
        name="Backup Battery Status (SIID 4)",
        prop=PROP_BACKUP_BATTERY,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:battery-check",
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
    # Software-Derived Analytics & Safety Telemetry
    FeederSensorDescription(
        key="portions_today",
        name="Portions Dispensed Today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        coord_fn=lambda _c, snap: snap.analytics.portions_today,
        icon="mdi:food-drumstick",
    ),
    FeederSensorDescription(
        key="grams_dispensed_today",
        name="Grams Dispensed Today (Est.)",
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        coord_fn=lambda _c, snap: snap.analytics.grams_dispensed_today,
        icon="mdi:scale",
    ),
    FeederSensorDescription(
        key="meals_today",
        name="Meals Today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        coord_fn=lambda _c, snap: snap.analytics.meals_today,
        icon="mdi:silverware-fork-knife",
    ),
    FeederSensorDescription(
        key="minutes_since_last_meal",
        name="Minutes Since Last Meal",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        coord_fn=lambda _c, snap: snap.analytics.minutes_since_last_meal,
        icon="mdi:clock-alert-outline",
    ),
    FeederSensorDescription(
        key="average_portion_weight",
        name="Average Portion Weight",
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        coord_fn=lambda _c, snap: snap.analytics.average_portion_weight,
        icon="mdi:scale-balance",
    ),
    FeederSensorDescription(
        key="estimated_hopper_grams",
        name="Estimated Hopper Remaining",
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        coord_fn=lambda _c, snap: snap.analytics.estimated_hopper_grams,
        icon="mdi:silo-outline",
    ),
    FeederSensorDescription(
        key="estimated_hopper_days",
        name="Estimated Hopper Days Remaining",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        coord_fn=lambda _c, snap: snap.analytics.estimated_hopper_days,
        icon="mdi:calendar-clock-outline",
    ),
    FeederSensorDescription(
        key="days_since_desiccant_replacement",
        name="Days Since Desiccant Replacement (Tracker)",
        native_unit_of_measurement=UnitOfTime.DAYS,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _c, snap: snap.analytics.days_since_desiccant,
        icon="mdi:water-alert",
    ),
    FeederSensorDescription(
        key="days_since_calibration",
        name="Days Since Scale Calibration",
        native_unit_of_measurement=UnitOfTime.DAYS,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _c, snap: snap.analytics.days_since_calibration,
        icon="mdi:scale-off",
    ),
    FeederSensorDescription(
        key="transaction_state",
        name="Dispense Transaction State",
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, _snap: coord.transactions.current_state.value,
        icon="mdi:state-machine",
    ),
    FeederSensorDescription(
        key="last_command_result",
        name="Last Command Result",
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, _snap: (
            coord.transactions.last_record.state
            if coord.transactions.last_record
            else "NONE"
        ),
        icon="mdi:check-circle-outline",
    ),
    FeederSensorDescription(
        key="last_command_error",
        name="Last Command Error",
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, _snap: (
            coord.transactions.last_record.error_message
            if coord.transactions.last_record and coord.transactions.last_record.error_message
            else "None"
        ),
        icon="mdi:alert-outline",
    ),
    FeederSensorDescription(
        key="response_time",
        name="LAN Response Time",
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _c, snap: snap.response_time_ms,
        icon="mdi:timer-outline",
    ),
    FeederSensorDescription(
        key="last_seen",
        name="Last Seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _c, snap: snap.last_seen,
    ),
    FeederSensorDescription(
        key="firmware_version",
        name="Firmware Version",
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _c, snap: snap.device_info.firmware_version,
        icon="mdi:chip",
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
    """Hardware or local-analytics sensor entity."""

    entity_description: FeederSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        description: FeederSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_uid}_{description.key}"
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
        if self.entity_description.coord_fn is not None:
            return self.entity_description.coord_fn(self.coordinator, snap)
        if self.entity_description.prop is not None:
            val = snap.values.get(self.entity_description.prop)
            if isinstance(val, (dict, list)):
                return str(val)[:250]
            return val
        return None
