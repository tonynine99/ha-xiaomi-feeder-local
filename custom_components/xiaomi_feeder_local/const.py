from __future__ import annotations

DOMAIN = "xiaomi_feeder_local"
NAME = "Xiaomi Smart Pet Food Feeder 2 (Local)"
VERSION = "0.3.0"

MODEL_IV2001 = "xiaomi.feeder.iv2001"
MIOT_URN_IV2001 = "urn:miot-spec-v2:device:pet-feeder:0000A06C:xiaomi-iv2001:2"

CONF_HOST = "host"
CONF_TOKEN = "token"
CONF_NAME = "name"

DEFAULT_NAME = "Xiaomi Smart Feeder 2"
DEFAULT_POLL_INTERVAL = 20
UDP_BATCH_SIZE = 8

SAFE_DEFAULT_PORTIONS = 1
MAX_COMMISSIONING_PORTIONS = 1
POWER_LOSS_UNSAFE_DEFAULT = 10
MIN_UPTIME_AFTER_REBOOT_SEC = 60
DEFAULT_GRAMS_PER_PORTION = 10.0
DEFAULT_DAILY_PORTION_LIMIT = 6
DEFAULT_DAILY_GRAM_LIMIT = 80
DEFAULT_HOPPER_CAPACITY_GRAMS = 1500
BOWL_OVERFLOW_GRAMS = 120

STORAGE_JOURNAL_FILE = "xiaomi_feeder_local_journal.json"
STORAGE_STATE_FILE = "xiaomi_feeder_local_state.json"

SIID_FEEDER = 2
SIID_PHYSICAL = 3
SIID_BATTERY = 4
SIID_CUSTOM = 5
SIID_DESICCANT = 6

# SIID 2 — Pet Feeder Properties
PROP_DEVICE_FAULT: tuple[int, int] = (2, 1)
PROP_FOOD_LEVEL: tuple[int, int] = (2, 6)
PROP_TARGET_PORTIONS: tuple[int, int] = (2, 7)
PROP_LAST_DISPENSED_MEASURE: tuple[int, int] = (2, 8)
PROP_FOOD_JAM: tuple[int, int] = (2, 10)
PROP_BOWL_ERROR: tuple[int, int] = (2, 11)
PROP_MEAL_REMINDER: tuple[int, int] = (2, 13)
PROP_FOOD_HEAP: tuple[int, int] = (2, 15)
PROP_LAST_FEEDING_TYPE: tuple[int, int] = (2, 16)
PROP_LAST_FEEDING_TIME: tuple[int, int] = (2, 17)
PROP_EATEN_FOOD: tuple[int, int] = (2, 18)
PROP_DAILY_BOWL_FOOD: tuple[int, int] = (2, 20)
PROP_DAILY_BOWL_TS: tuple[int, int] = (2, 21)
PROP_BOWL_WEIGHT: tuple[int, int] = (2, 22)
PROP_INTAKE_DIFF: tuple[int, int] = (2, 23)
PROP_LOW_INTAKE_TS: tuple[int, int] = (2, 24)
PROP_FOOD_MEASUREMENT_TS: tuple[int, int] = (2, 25)
PROP_DISPENSATION_ACTIVE: tuple[int, int] = (2, 26)
PROP_DEVICE_TIMEZONE: tuple[int, int] = (2, 27)
PROP_INTAKE_REPORT_TYPE: tuple[int, int] = (2, 28)
PROP_PLAN_PROGRESS: tuple[int, int] = (2, 29)
PROP_FOOD_LEVEL_STATUS: tuple[int, int] = (2, 31)
PROP_LOW_INTAKE_ACTIVE: tuple[int, int] = (2, 32)

# SIID 3 — Physical Controls
PROP_CHILD_LOCK: tuple[int, int] = (3, 1)
PROP_DND_MODE: tuple[int, int] = (3, 3)

# SIID 4 — Battery
PROP_BACKUP_BATTERY: tuple[int, int] = (4, 1)

# SIID 5 — Custom Feeder Service
PROP_HARDWARE_SCHEDULE: tuple[int, int] = (5, 1)
PROP_REFILL_REMINDER: tuple[int, int] = (5, 3)
PROP_PLAN_DISPLAY: tuple[int, int] = (5, 4)
PROP_INTAKE_THRESHOLD: tuple[int, int] = (5, 5)
PROP_LOW_INTAKE_ALERT: tuple[int, int] = (5, 6)
PROP_MAX_SCHEDULE_ENTRIES: tuple[int, int] = (5, 7)
PROP_SCHEDULE_ENABLED: tuple[int, int] = (5, 8)
PROP_CUSTOM_SERVICE_FAULT: tuple[int, int] = (5, 9)
PROP_REFILL_CYCLE: tuple[int, int] = (5, 10)
PROP_DISPENSE_PROGRESS: tuple[int, int] = (5, 11)
PROP_GRAIN_COMPENSATION: tuple[int, int] = (5, 12)
PROP_ANTI_STACKING: tuple[int, int] = (5, 14)
PROP_SCHEDULE_PROGRESS: tuple[int, int] = (5, 15)
PROP_REFILL_TRIGGER_HOUR: tuple[int, int] = (5, 16)
PROP_SCHEDULE_TIMEZONE: tuple[int, int] = (5, 17)
PROP_DISPLAY_MODE: tuple[int, int] = (5, 18)
PROP_DST_MODE: tuple[int, int] = (5, 19)

# SIID 6 — Desiccant
PROP_DESICCANT_REMAINING: tuple[int, int] = (6, 1)
PROP_DESICCANT_DAYS: tuple[int, int] = (6, 2)

# Actions
ACTION_PET_FOOD_OUT: tuple[int, int] = (2, 1)
ACTION_CALIBRATE_SCALE: tuple[int, int] = (2, 2)
ACTION_RESET_DESICCANT: tuple[int, int] = (6, 1)

# Confirmed unsupported properties on firmware 2.2.3_0027 (-4001)
KNOWN_UNSUPPORTED_PROPS: set[tuple[int, int]] = {
    (2, 8),
    (2, 16),
    (2, 17),
    (2, 21),
    (2, 24),
    (2, 25),
    (2, 27),
    (5, 9),
}

ALL_PROBE_PROPERTIES: list[tuple[int, int]] = [
    PROP_DEVICE_FAULT,
    PROP_FOOD_LEVEL,
    PROP_TARGET_PORTIONS,
    PROP_LAST_DISPENSED_MEASURE,
    PROP_FOOD_JAM,
    PROP_BOWL_ERROR,
    PROP_MEAL_REMINDER,
    PROP_FOOD_HEAP,
    PROP_LAST_FEEDING_TYPE,
    PROP_LAST_FEEDING_TIME,
    PROP_EATEN_FOOD,
    PROP_DAILY_BOWL_FOOD,
    PROP_DAILY_BOWL_TS,
    PROP_BOWL_WEIGHT,
    PROP_INTAKE_DIFF,
    PROP_LOW_INTAKE_TS,
    PROP_FOOD_MEASUREMENT_TS,
    PROP_DISPENSATION_ACTIVE,
    PROP_DEVICE_TIMEZONE,
    PROP_INTAKE_REPORT_TYPE,
    PROP_PLAN_PROGRESS,
    PROP_FOOD_LEVEL_STATUS,
    PROP_LOW_INTAKE_ACTIVE,
    PROP_CHILD_LOCK,
    PROP_DND_MODE,
    PROP_BACKUP_BATTERY,
    PROP_HARDWARE_SCHEDULE,
    PROP_REFILL_REMINDER,
    PROP_PLAN_DISPLAY,
    PROP_INTAKE_THRESHOLD,
    PROP_LOW_INTAKE_ALERT,
    PROP_MAX_SCHEDULE_ENTRIES,
    PROP_SCHEDULE_ENABLED,
    PROP_CUSTOM_SERVICE_FAULT,
    PROP_REFILL_CYCLE,
    PROP_DISPENSE_PROGRESS,
    PROP_GRAIN_COMPENSATION,
    PROP_ANTI_STACKING,
    PROP_SCHEDULE_PROGRESS,
    PROP_REFILL_TRIGGER_HOUR,
    PROP_SCHEDULE_TIMEZONE,
    PROP_DISPLAY_MODE,
    PROP_DST_MODE,
    PROP_DESICCANT_REMAINING,
    PROP_DESICCANT_DAYS,
]
