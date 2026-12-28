from __future__ import annotations

from dataclasses import dataclass
import re

from .protocol import FeederSafetyError

ENTRY_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})(\d{2})$")

@dataclass(frozen=True)
class HardwareScheduleEntry:
    """Single meal entry in the iv2001 non-volatile EEPROM schedule."""

    hour: int
    minute: int
    portions: int
    enabled: bool = True

    def encode(self) -> str:
        return f"{self.hour:02d}{self.minute:02d}{self.portions:02d}{1 if self.enabled else 0:02d}"

    def format_human(self) -> str:
        status = "ON" if self.enabled else "OFF"
        return f"{self.hour:02d}:{self.minute:02d} ({self.portions}p, {status})"

@dataclass
class ParsedHardwareSchedule:
    """Decoded EEPROM schedule from SIID 5 / PIID 1."""

    header_flag: int
    entries: list[HardwareScheduleEntry]
    raw_value: str

    def encode(self) -> str:
        parts = [str(self.header_flag)] + [e.encode() for e in self.entries]
        return f"[{','.join(parts)}]"

    def summary(self) -> str:
        if not self.entries:
            return "Empty"
        return "; ".join(e.format_human() for e in self.entries)

def parse_hardware_schedule(raw: str | None) -> ParsedHardwareSchedule:
    """Parse '[0,07000201,13000101,17000101]' from firmware 2.2.3_0027."""
    if not raw or not isinstance(raw, str):
        return ParsedHardwareSchedule(header_flag=0, entries=[], raw_value=str(raw or ""))

    cleaned = raw.strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]

    tokens = [t.strip().strip("'\"") for t in cleaned.split(",") if t.strip()]
    if not tokens:
        return ParsedHardwareSchedule(header_flag=0, entries=[], raw_value=raw)

    header_flag = 0
    start_idx = 0
    if len(tokens[0]) <= 2 and tokens[0].isdigit():
        header_flag = int(tokens[0])
        start_idx = 1

    entries: list[HardwareScheduleEntry] = []
    for tok in tokens[start_idx:]:
        m = ENTRY_RE.match(tok)
        if not m:
            continue
        hour, minute, portions, en = (
            int(m.group(1)),
            int(m.group(2)),
            int(m.group(3)),
            int(m.group(4)),
        )
        if 0 <= hour <= 23 and 0 <= minute <= 59 and 1 <= portions <= 20:
            entries.append(
                HardwareScheduleEntry(
                    hour=hour,
                    minute=minute,
                    portions=portions,
                    enabled=(en != 0),
                )
            )

    return ParsedHardwareSchedule(
        header_flag=header_flag, entries=entries, raw_value=raw
    )

def validate_schedule_entries(
    entries: list[HardwareScheduleEntry],
    max_entries: int = 35,
    max_portions_per_meal: int = 2,
) -> None:
    """Validate schedule entries before writing to non-volatile EEPROM."""
    if len(entries) > max_entries:
        raise FeederSafetyError(
            f"Schedule has {len(entries)} entries, exceeding hardware limit of {max_entries}."
        )
    seen_times: set[tuple[int, int]] = set()
    for entry in entries:
        if not (0 <= entry.hour <= 23 and 0 <= entry.minute <= 59):
            raise FeederSafetyError(f"Invalid schedule time: {entry.hour}:{entry.minute}")
        if entry.portions < 1 or entry.portions > max_portions_per_meal:
            raise FeederSafetyError(
                f"Schedule entry {entry.hour:02d}:{entry.minute:02d} requests {entry.portions} portions (max allowed={max_portions_per_meal})."
            )
        if (entry.hour, entry.minute) in seen_times:
            raise FeederSafetyError(
                f"Duplicate schedule time {entry.hour:02d}:{entry.minute:02d}."
            )
        seen_times.add((entry.hour, entry.minute))
