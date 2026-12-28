from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import (
    BOWL_OVERFLOW_GRAMS,
    DEFAULT_GRAMS_PER_PORTION,
    DEFAULT_HOPPER_CAPACITY_GRAMS,
    STORAGE_STATE_FILE,
)
from .transaction import FeedingTransactionRecord, TransactionState


@dataclass
class LocalMaintenanceState:
    """Durable software-only state for calibration, desiccant tracker & hopper estimate."""

    last_calibration_iso: str | None = None
    desiccant_replacement_iso: str | None = None
    hopper_capacity_grams: int = DEFAULT_HOPPER_CAPACITY_GRAMS
    estimated_hopper_grams: float = float(DEFAULT_HOPPER_CAPACITY_GRAMS)
    total_portions_dispensed: int = 0
    total_grams_dispensed: float = 0.0
    desired_schedule_encoded: str | None = None
    safety_lock_enabled: bool = True
    max_single_portions: int = 1
    daily_portion_limit: int = 6
    daily_gram_limit: int = 80
    grams_per_portion: float = DEFAULT_GRAMS_PER_PORTION
    feeding_unit: str = "portions"


@dataclass
class DailyAnalyticsSnapshot:
    """Software-derived daily feeding, bowl intelligence & maintenance metrics."""

    portions_today: int = 0
    grams_dispensed_today: float = 0.0
    meals_today: int = 0
    average_portion_weight: float = DEFAULT_GRAMS_PER_PORTION
    last_meal_iso: str | None = None
    minutes_since_last_meal: int | None = None
    total_food_dispensed_grams: float = 0.0
    estimated_hopper_grams: float = float(DEFAULT_HOPPER_CAPACITY_GRAMS)
    estimated_hopper_days: float = 0.0
    refill_required: bool = False
    bowl_status: str = "Empty"
    bowl_overflow_warning: bool = False
    days_since_calibration: int | None = None
    days_since_desiccant: int | None = None
    maintenance_required: bool = False
    schedule_mismatch_detected: bool = False


class FeederAnalyticsEngine:
    """Calculates local feeding analytics and manages durable maintenance state."""

    def __init__(self, hass: HomeAssistant, device_id: str) -> None:
        self._hass = hass
        self._device_id = device_id
        storage_dir = Path(hass.config.path(".storage"))
        storage_dir.mkdir(parents=True, exist_ok=True)
        self._state_path = storage_dir / STORAGE_STATE_FILE
        self.state = LocalMaintenanceState()
        self._load_state_sync()

    def _load_state_sync(self) -> None:
        if not self._state_path.exists():
            return
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
            dev = raw.get(self._device_id) if isinstance(raw, dict) else None
            if isinstance(dev, dict):
                self.state.last_calibration_iso = dev.get("last_calibration_iso")
                self.state.desiccant_replacement_iso = dev.get("desiccant_replacement_iso")
                self.state.hopper_capacity_grams = int(
                    dev.get("hopper_capacity_grams", DEFAULT_HOPPER_CAPACITY_GRAMS)
                )
                self.state.estimated_hopper_grams = float(
                    dev.get("estimated_hopper_grams", self.state.hopper_capacity_grams)
                )
                self.state.total_portions_dispensed = int(dev.get("total_portions_dispensed", 0))
                self.state.total_grams_dispensed = float(dev.get("total_grams_dispensed", 0.0))
                self.state.desired_schedule_encoded = dev.get("desired_schedule_encoded")
                self.state.safety_lock_enabled = bool(dev.get("safety_lock_enabled", True))
                self.state.max_single_portions = int(dev.get("max_single_portions", 1))
                self.state.daily_portion_limit = int(dev.get("daily_portion_limit", 6))
                self.state.daily_gram_limit = int(dev.get("daily_gram_limit", 80))
                self.state.grams_per_portion = float(
                    dev.get("grams_per_portion", DEFAULT_GRAMS_PER_PORTION)
                )
                self.state.feeding_unit = str(dev.get("feeding_unit", "portions"))
        except Exception:
            pass
    def save_state_sync(self) -> None:
        existing: dict[str, Any] = {}
        if self._state_path.exists():
            try:
                loaded = json.loads(self._state_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}

        existing[self._device_id] = {
            "last_calibration_iso": self.state.last_calibration_iso,
            "desiccant_replacement_iso": self.state.desiccant_replacement_iso,
            "hopper_capacity_grams": self.state.hopper_capacity_grams,
            "estimated_hopper_grams": self.state.estimated_hopper_grams,
            "total_portions_dispensed": self.state.total_portions_dispensed,
            "total_grams_dispensed": self.state.total_grams_dispensed,
            "desired_schedule_encoded": self.state.desired_schedule_encoded,
            "safety_lock_enabled": self.state.safety_lock_enabled,
            "max_single_portions": self.state.max_single_portions,
            "daily_portion_limit": self.state.daily_portion_limit,
            "daily_gram_limit": self.state.daily_gram_limit,
            "grams_per_portion": self.state.grams_per_portion,
            "feeding_unit": self.state.feeding_unit,
        }
        tmp = self._state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        os.replace(tmp, self._state_path)

    def refill_hopper_full(self) -> None:
        """Reset estimated remaining hopper grams to configured hopper capacity."""
        self.state.estimated_hopper_grams = float(self.state.hopper_capacity_grams)
        self.save_state_sync()

    def record_completed_dispense(self, record: FeedingTransactionRecord) -> None:
        grams = (
            float(record.weight_delta_grams)
            if record.weight_delta_grams and record.weight_delta_grams > 0
            else float(record.requested_portions) * self.state.grams_per_portion
        )
        self.state.total_portions_dispensed += record.requested_portions
        self.state.total_grams_dispensed = round(self.state.total_grams_dispensed + grams, 1)
        self.state.estimated_hopper_grams = max(
            0.0, round(self.state.estimated_hopper_grams - grams, 1)
        )
        self.save_state_sync()

    def compute_daily_snapshot(
        self,
        records: list[FeedingTransactionRecord],
        current_hw_schedule: str | None = None,
        bowl_weight: int | None = None,
        bowl_error: bool = False,
    ) -> DailyAnalyticsSnapshot:
        now_utc = datetime.now(timezone.utc)
        today_str = now_utc.date().isoformat()

        portions_today = 0
        grams_today = 0.0
        meals_today = 0
        measured_samples: list[float] = []
        last_meal_dt: datetime | None = None

        for rec in records:
            if rec.state != TransactionState.COMPLETED:
                continue
            if rec.weight_delta_grams and rec.weight_delta_grams > 0 and rec.requested_portions > 0:
                measured_samples.append(rec.weight_delta_grams / rec.requested_portions)

            if rec.command_timestamp.startswith(today_str):
                meals_today += 1
                portions_today += rec.requested_portions
                g = (
                    float(rec.weight_delta_grams)
                    if rec.weight_delta_grams and rec.weight_delta_grams > 0
                    else float(rec.requested_portions) * self.state.grams_per_portion
                )
                grams_today += g

            try:
                dt = datetime.fromisoformat(rec.command_timestamp)
                if last_meal_dt is None or dt > last_meal_dt:
                    last_meal_dt = dt
            except ValueError:
                pass

        avg_portion = (
            round(sum(measured_samples) / len(measured_samples), 1)
            if measured_samples
            else self.state.grams_per_portion
        )
        mins_since = (
            int((now_utc - last_meal_dt).total_seconds() // 60)
            if last_meal_dt is not None
            else None
        )

        daily_target_grams = max(10.0, float(self.state.daily_gram_limit))
        est_days = round(self.state.estimated_hopper_grams / daily_target_grams, 1)
        refill_needed = self.state.estimated_hopper_grams < 150.0

        overflow = bool(bowl_weight is not None and bowl_weight >= BOWL_OVERFLOW_GRAMS)
        if bowl_error:
            bowl_st = "Bowl Error"
        elif overflow:
            bowl_st = "Overflow Warning"
        elif bowl_weight is not None and bowl_weight > 0:
            bowl_st = "Has Food"
        else:
            bowl_st = "Empty"

        days_cal = _days_since_iso(self.state.last_calibration_iso, now_utc.date())
        days_des = _days_since_iso(self.state.desiccant_replacement_iso, now_utc.date())

        maint_needed = (days_des is not None and days_des >= 30) or refill_needed
        sched_mismatch = bool(
            self.state.desired_schedule_encoded
            and current_hw_schedule
            and self.state.desired_schedule_encoded != current_hw_schedule
        )

        return DailyAnalyticsSnapshot(
            portions_today=portions_today,
            grams_dispensed_today=round(grams_today, 1),
            meals_today=meals_today,
            average_portion_weight=avg_portion,
            last_meal_iso=last_meal_dt.isoformat() if last_meal_dt else None,
            minutes_since_last_meal=mins_since,
            total_food_dispensed_grams=self.state.total_grams_dispensed,
            estimated_hopper_grams=self.state.estimated_hopper_grams,
            estimated_hopper_days=est_days,
            refill_required=refill_needed,
            bowl_status=bowl_st,
            bowl_overflow_warning=overflow,
            days_since_calibration=days_cal,
            days_since_desiccant=days_des,
            maintenance_required=maint_needed,
            schedule_mismatch_detected=sched_mismatch,
        )


def _days_since_iso(iso_str: str | None, today: date) -> int | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str).date()
        return max(0, (today - dt).days)
    except ValueError:
        return None
