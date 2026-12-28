from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .const import (
    DEFAULT_DAILY_GRAM_LIMIT,
    DEFAULT_DAILY_PORTION_LIMIT,
    DEFAULT_GRAMS_PER_PORTION,
    MAX_COMMISSIONING_PORTIONS,
    MIN_UPTIME_AFTER_REBOOT_SEC,
    POWER_LOSS_UNSAFE_DEFAULT,
    PROP_BOWL_ERROR,
    PROP_DEVICE_FAULT,
    PROP_DISPENSATION_ACTIVE,
    PROP_FOOD_HEAP,
    PROP_FOOD_JAM,
    PROP_TARGET_PORTIONS,
    SAFE_DEFAULT_PORTIONS,
)
from .protocol import FeederSafetyError

@dataclass
class SafetyConfig:
    """Mutable safety policy enforced by the integration (never trusted to firmware alone)."""

    safety_lock_enabled: bool = True
    max_single_portions: int = MAX_COMMISSIONING_PORTIONS
    daily_portion_limit: int = DEFAULT_DAILY_PORTION_LIMIT
    daily_gram_limit: int = DEFAULT_DAILY_GRAM_LIMIT
    grams_per_portion: float = DEFAULT_GRAMS_PER_PORTION
    safe_target_portions: int = SAFE_DEFAULT_PORTIONS

class FeederSafetyEngine:
    """Enforces all pre-dispense invariants and power-loss protection rules."""

    def __init__(self, config: SafetyConfig | None = None) -> None:
        self.config = config or SafetyConfig()

    def validate_dispense_request(
        self,
        *,
        portions: int,
        has_unknown_transaction: bool,
        is_transaction_busy: bool,
        hw_values: dict[tuple[int, int], Any] | None,
        uptime_seconds: int | None,
        portions_dispensed_today: int,
        grams_dispensed_today: float,
    ) -> None:
        """Raise FeederSafetyError if any safety precondition is violated."""
        if self.config.safety_lock_enabled:
            raise FeederSafetyError(
                "Safety Lock is ENABLED. Turn off switch.feeder_safety_lock before dispensing."
            )

        if has_unknown_transaction:
            raise FeederSafetyError(
                "Blocked: an unresolved UNKNOWN feeding transaction exists. Inspect the bowl and acknowledge it first."
            )

        if is_transaction_busy:
            raise FeederSafetyError(
                "Blocked: another feeding transaction is currently in progress."
            )

        if isinstance(portions, bool) or not isinstance(portions, int):
            raise FeederSafetyError(
                f"Blocked: portions must be an exact integer, got {type(portions).__name__}."
            )

        if portions < 1 or portions > self.config.max_single_portions:
            raise FeederSafetyError(
                f"Blocked: requested {portions} portion(s) exceeds max_single_feed={self.config.max_single_portions}."
            )

        if (portions_dispensed_today + portions) > self.config.daily_portion_limit:
            raise FeederSafetyError(
                f"Blocked: daily portion limit ({self.config.daily_portion_limit}) would be exceeded."
            )

        projected_grams = grams_dispensed_today + (portions * self.config.grams_per_portion)
        if projected_grams > float(self.config.daily_gram_limit):
            raise FeederSafetyError(
                f"Blocked: daily gram limit ({self.config.daily_gram_limit}g) would be exceeded."
            )

        if hw_values is None:
            raise FeederSafetyError("Blocked: feeder state is unavailable.")

        if uptime_seconds is not None and uptime_seconds < MIN_UPTIME_AFTER_REBOOT_SEC:
            raise FeederSafetyError(
                f"Blocked: feeder recently rebooted (uptime={uptime_seconds}s < {MIN_UPTIME_AFTER_REBOOT_SEC}s)."
            )

        fault_checks = (
            (PROP_DEVICE_FAULT, "Device Fault"),
            (PROP_FOOD_JAM, "Food Jam"),
            (PROP_BOWL_ERROR, "Bowl Error"),
            (PROP_FOOD_HEAP, "Food Heap"),
            (PROP_DISPENSATION_ACTIVE, "Dispensation Already Active"),
        )
        for prop, label in fault_checks:
            raw = hw_values.get(prop)
            if raw is not None and bool(int(raw) if not isinstance(raw, bool) else raw):
                raise FeederSafetyError(f"Blocked: active hardware condition ({label}).")

    def is_target_measure_unsafe(self, hw_values: dict[tuple[int, int], Any] | None) -> bool:
        """Return True if PIID 7 (Target Feeding Measure) reset to >= 10 after power loss."""
        if not hw_values:
            return False
        raw_target = hw_values.get(PROP_TARGET_PORTIONS)
        try:
            if raw_target is not None and int(raw_target) >= POWER_LOSS_UNSAFE_DEFAULT:
                return True
        except (TypeError, ValueError):
            return False
        return False
