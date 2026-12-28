from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum
import json
import logging
import os
from pathlib import Path
import time
from typing import Any
import uuid

from homeassistant.core import HomeAssistant

from .const import (
    PROP_BOWL_WEIGHT,
    PROP_DISPENSATION_ACTIVE,
    PROP_TARGET_PORTIONS,
    STORAGE_JOURNAL_FILE,
)
from .protocol import (
    FeederActionError,
    FeederConnectionError,
    FeederSafetyError,
    XiaomiFeederLocalProtocol,
)
from .safety import FeederSafetyEngine

_LOGGER = logging.getLogger(__name__)

class TransactionState(StrEnum):
    IDLE = "IDLE"
    VALIDATE = "VALIDATE"
    PREPARE = "PREPARE"
    SEND_ONCE = "SEND_ONCE"
    WAIT_FOR_DEVICE = "WAIT_FOR_DEVICE"
    VERIFY_EVENT_AND_STATE = "VERIFY_EVENT_AND_STATE"
    COMPLETED = "COMPLETED"
    UNKNOWN = "UNKNOWN"
    FAILED = "FAILED"

IN_FLIGHT_STATES = {
    TransactionState.VALIDATE,
    TransactionState.PREPARE,
    TransactionState.SEND_ONCE,
    TransactionState.WAIT_FOR_DEVICE,
    TransactionState.VERIFY_EVENT_AND_STATE,
}

@dataclass
class FeedingTransactionRecord:
    """Durable atomic audit record for a single feeding command."""

    transaction_id: str
    device_id: str
    requested_portions: int
    command_timestamp: str
    state: str
    command_acknowledged: bool = False
    previous_bowl_weight: int | None = None
    subsequent_bowl_weight: int | None = None
    weight_delta_grams: int | None = None
    target_measure_before: int | None = None
    target_measure_after: int | None = None
    error_message: str | None = None

class FeedingTransactionManager:
    """Single-flight dispensing transaction manager with atomic journal & zero retries."""

    def __init__(
        self,
        hass: HomeAssistant,
        device_id: str,
        protocol: XiaomiFeederLocalProtocol,
        safety: FeederSafetyEngine,
    ) -> None:
        self._hass = hass
        self._device_id = device_id
        self._protocol = protocol
        self._safety = safety
        self._lock = asyncio.Lock()

        storage_dir = Path(hass.config.path(".storage"))
        storage_dir.mkdir(parents=True, exist_ok=True)
        self._journal_path = storage_dir / STORAGE_JOURNAL_FILE

        self.current_state: TransactionState = TransactionState.IDLE
        self.records: list[FeedingTransactionRecord] = []
        self._load_and_recover_journal_sync()

    @property
    def is_busy(self) -> bool:
        return self._lock.locked() or self.current_state in IN_FLIGHT_STATES

    @property
    def has_unknown_transaction(self) -> bool:
        return any(r.state == TransactionState.UNKNOWN for r in self.records)

    @property
    def last_record(self) -> FeedingTransactionRecord | None:
        return self.records[-1] if self.records else None

    def _load_and_recover_journal_sync(self) -> None:
        """Load persisted transactions; mark any interrupted in-flight command as UNKNOWN."""
        if not self._journal_path.exists():
            return
        try:
            raw = json.loads(self._journal_path.read_text(encoding="utf-8"))
            all_items = raw.get(self._device_id, []) if isinstance(raw, dict) else []
            recovered = False
            for item in all_items[-100:]:
                if not isinstance(item, dict):
                    continue
                rec = FeedingTransactionRecord(
                    transaction_id=str(item.get("transaction_id", uuid.uuid4())),
                    device_id=self._device_id,
                    requested_portions=int(item.get("requested_portions", 1)),
                    command_timestamp=str(item.get("command_timestamp", "")),
                    state=str(item.get("state", TransactionState.UNKNOWN)),
                    command_acknowledged=bool(item.get("command_acknowledged", False)),
                    previous_bowl_weight=item.get("previous_bowl_weight"),
                    subsequent_bowl_weight=item.get("subsequent_bowl_weight"),
                    weight_delta_grams=item.get("weight_delta_grams"),
                    target_measure_before=item.get("target_measure_before"),
                    target_measure_after=item.get("target_measure_after"),
                    error_message=item.get("error_message"),
                )
                if rec.state in IN_FLIGHT_STATES:
                    rec.state = TransactionState.UNKNOWN
                    rec.error_message = (
                        "Home Assistant restarted while dispensing transaction was in flight; manual inspection required."
                    )
                    recovered = True
                self.records.append(rec)

            if self.has_unknown_transaction:
                self.current_state = TransactionState.UNKNOWN
            if recovered:
                self._save_journal_atomic_sync()
        except Exception:
            _LOGGER.exception("Failed loading feeding journal; blocking until inspected")
    def _save_journal_atomic_sync(self) -> None:
        """Atomically persist the transaction journal to disk."""
        existing: dict[str, Any] = {}
        if self._journal_path.exists():
            try:
                loaded = json.loads(self._journal_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}

        existing[self._device_id] = [asdict(r) for r in self.records[-100:]]
        tmp_path = self._journal_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._journal_path)

    async def async_acknowledge_unknown(self) -> None:
        """Clear UNKNOWN latch after the administrator physically inspects the bowl."""
        async with self._lock:
            changed = False
            for rec in self.records:
                if rec.state == TransactionState.UNKNOWN:
                    rec.state = TransactionState.FAILED
                    rec.error_message = (
                        f"Acknowledged by user: {rec.error_message or 'Unknown outcome'}"
                    )
                    changed = True
            self.current_state = TransactionState.IDLE
            if changed:
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)

    async def async_execute_dispense(
        self,
        *,
        portions: int,
        hw_values: dict[tuple[int, int], Any] | None,
        uptime_seconds: int | None,
        portions_dispensed_today: int,
        grams_dispensed_today: float,
    ) -> FeedingTransactionRecord:
        """Execute a strictly guarded single-flight feeding transaction with ZERO retries."""
        if self._lock.locked():
            raise FeederSafetyError("Another feeding transaction is already running.")

        async with self._lock:
            self.current_state = TransactionState.VALIDATE
            self._safety.validate_dispense_request(
                portions=portions,
                has_unknown_transaction=self.has_unknown_transaction,
                is_transaction_busy=False,
                hw_values=hw_values,
                uptime_seconds=uptime_seconds,
                portions_dispensed_today=portions_dispensed_today,
                grams_dispensed_today=grams_dispensed_today,
            )

            now_iso = datetime.now(timezone.utc).isoformat()
            prev_weight = (
                int(hw_values[PROP_BOWL_WEIGHT])
                if hw_values and hw_values.get(PROP_BOWL_WEIGHT) is not None
                else None
            )
            prev_target = (
                int(hw_values[PROP_TARGET_PORTIONS])
                if hw_values and hw_values.get(PROP_TARGET_PORTIONS) is not None
                else None
            )

            record = FeedingTransactionRecord(
                transaction_id=str(uuid.uuid4()),
                device_id=self._device_id,
                requested_portions=portions,
                command_timestamp=now_iso,
                state=TransactionState.PREPARE,
                previous_bowl_weight=prev_weight,
                target_measure_before=prev_target,
            )
            self.records.append(record)
            self.current_state = TransactionState.PREPARE
            await self._hass.async_add_executor_job(self._save_journal_atomic_sync)

            try:
                if prev_target is None or prev_target != self._safety.config.safe_target_portions:
                    verified_target = await self._hass.async_add_executor_job(
                        self._protocol.set_property_with_readback_sync,
                        PROP_TARGET_PORTIONS[0],
                        PROP_TARGET_PORTIONS[1],
                        self._safety.config.safe_target_portions,
                    )
                    record.target_measure_after = int(verified_target)
                else:
                    record.target_measure_after = prev_target

                record.state = TransactionState.SEND_ONCE
                self.current_state = TransactionState.SEND_ONCE
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)

                await self._hass.async_add_executor_job(
                    self._protocol.dispense_explicit_portions_sync,
                    portions,
                    self._safety.config.max_single_portions,
                )
                record.command_acknowledged = True

                record.state = TransactionState.WAIT_FOR_DEVICE
                self.current_state = TransactionState.WAIT_FOR_DEVICE
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)

                post_weight = await self._poll_dispense_completion()
                record.state = TransactionState.VERIFY_EVENT_AND_STATE
                self.current_state = TransactionState.VERIFY_EVENT_AND_STATE

                record.subsequent_bowl_weight = post_weight
                if prev_weight is not None and post_weight is not None:
                    record.weight_delta_grams = post_weight - prev_weight

                record.state = TransactionState.COMPLETED
                self.current_state = TransactionState.IDLE
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)
                return record

            except FeederActionError as err:
                record.state = TransactionState.FAILED
                record.error_message = str(err)
                self.current_state = TransactionState.IDLE
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)
                raise

            except (FeederConnectionError, Exception) as err:
                record.state = TransactionState.UNKNOWN
                record.error_message = f"Uncertain dispensing outcome (DO NOT RETRY): {err}"
                self.current_state = TransactionState.UNKNOWN
                await self._hass.async_add_executor_job(self._save_journal_atomic_sync)
                raise

    async def _poll_dispense_completion(self) -> int | None:
        """Poll motor status (2.26) and bowl weight (2.22) for up to 10 seconds."""
        deadline = time.monotonic() + 10.0
        last_weight: int | None = None
        await asyncio.sleep(2.0)

        while time.monotonic() < deadline:
            try:
                active = await self._hass.async_add_executor_job(
                    self._protocol.read_single_property_sync,
                    PROP_DISPENSATION_ACTIVE[0],
                    PROP_DISPENSATION_ACTIVE[1],
                )
                weight = await self._hass.async_add_executor_job(
                    self._protocol.read_single_property_sync,
                    PROP_BOWL_WEIGHT[0],
                    PROP_BOWL_WEIGHT[1],
                )
                if weight is not None:
                    last_weight = int(weight)
                if not bool(int(active) if not isinstance(active, bool) else active):
                    return last_weight
            except Exception:
                break
            await asyncio.sleep(1.5)

        return last_weight
