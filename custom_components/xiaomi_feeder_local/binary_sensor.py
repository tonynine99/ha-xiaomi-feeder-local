from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    PROP_BOWL_ERROR,
    PROP_DEVICE_FAULT,
    PROP_DISPENSATION_ACTIVE,
    PROP_FOOD_HEAP,
    PROP_FOOD_JAM,
    PROP_LOW_INTAKE_ACTIVE,
    PROP_MEAL_REMINDER,
)
from .coordinator import FeederSnapshot, XiaomiFeederCoordinator

@dataclass(frozen=True, kw_only=True)
class FeederBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a hardware or safety binary sensor."""

    prop: tuple[int, int] | None = None
    coord_fn: Callable[[XiaomiFeederCoordinator, FeederSnapshot], bool | None] | None = None

BINARY_SENSORS: tuple[FeederBinarySensorDescription, ...] = (
    FeederBinarySensorDescription(
        key="device_fault",
        name="Device Fault",
        prop=PROP_DEVICE_FAULT,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    FeederBinarySensorDescription(
        key="food_jam",
        name="Food Jam",
        prop=PROP_FOOD_JAM,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    FeederBinarySensorDescription(
        key="bowl_error",
        name="Bowl Error",
        prop=PROP_BOWL_ERROR,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    FeederBinarySensorDescription(
        key="food_heap",
        name="Food Heap Status",
        prop=PROP_FOOD_HEAP,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    FeederBinarySensorDescription(
        key="meal_reminder",
        name="Meal Reminder",
        prop=PROP_MEAL_REMINDER,
    ),
    FeederBinarySensorDescription(
        key="dispensation_active",
        name="Dispensation Active",
        prop=PROP_DISPENSATION_ACTIVE,
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    FeederBinarySensorDescription(
        key="low_intake_active",
        name="Low Intake Active",
        prop=PROP_LOW_INTAKE_ACTIVE,
    ),
    FeederBinarySensorDescription(
        key="refill_required",
        name="Hopper Refill Required",
        device_class=BinarySensorDeviceClass.PROBLEM,
        coord_fn=lambda _coord, snap: snap.analytics.refill_required,
    ),
    FeederBinarySensorDescription(
        key="bowl_overflow_warning",
        name="Bowl Overflow Warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        coord_fn=lambda _coord, snap: snap.analytics.bowl_overflow_warning,
    ),
    FeederBinarySensorDescription(
        key="transaction_pending",
        name="Transaction In Progress",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, _snap: coord.transactions.is_busy,
    ),
    FeederBinarySensorDescription(
        key="unknown_transaction",
        name="Unknown Transaction Latch",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, _snap: coord.transactions.has_unknown_transaction,
    ),
    FeederBinarySensorDescription(
        key="daily_limit_reached",
        name="Daily Portion Limit Reached",
        device_class=BinarySensorDeviceClass.SAFETY,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda coord, snap: (
            snap.analytics.portions_today >= coord.safety.config.daily_portion_limit
        ),
    ),
    FeederBinarySensorDescription(
        key="power_loss_target_warning",
        name="Unsafe Target Measure Warning (PIID 7 >= 10)",
        device_class=BinarySensorDeviceClass.SAFETY,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _coord, snap: snap.power_loss_target_warning,
    ),
    FeederBinarySensorDescription(
        key="schedule_mismatch",
        name="Schedule Mismatch Detected",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _coord, snap: snap.analytics.schedule_mismatch_detected,
    ),
    FeederBinarySensorDescription(
        key="maintenance_required",
        name="Maintenance Required",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _coord, snap: snap.analytics.maintenance_required,
    ),
    FeederBinarySensorDescription(
        key="lan_connected",
        name="LAN Connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        coord_fn=lambda _coord, snap: snap.last_seen is not None,
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: XiaomiFeederCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        FeederBinarySensorEntity(coordinator, desc) for desc in BINARY_SENSORS
    )

class FeederBinarySensorEntity(CoordinatorEntity[FeederSnapshot], BinarySensorEntity):
    """Hardware or safety binary sensor entity."""

    entity_description: FeederBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: XiaomiFeederCoordinator,
        description: FeederBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_uid}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        if self.entity_description.key == "lan_connected":
            return True
        if not super().available or self.coordinator.data is None:
            return False
        if self.entity_description.prop is not None:
            return self.entity_description.prop in self.coordinator.data.values
        return True

    @property
    def is_on(self) -> bool | None:
        snap = self.coordinator.data
        if snap is None:
            return False if self.entity_description.key == "lan_connected" else None
        if self.entity_description.coord_fn is not None:
            return self.entity_description.coord_fn(self.coordinator, snap)
        if self.entity_description.prop is not None:
            raw = snap.values.get(self.entity_description.prop)
            if raw is None:
                return None
            if isinstance(raw, bool):
                return raw
            try:
                return int(raw) != 0
            except (TypeError, ValueError):
                return bool(raw)
        return None
