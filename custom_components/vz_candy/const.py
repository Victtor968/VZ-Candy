"""Constants for the CBDO485TWME/1-S only."""

DOMAIN = "vz_candy"
PLATFORMS = ["sensor", "binary_sensor", "select", "number", "button", "switch"]
DATA_KEY_COORDINATOR = "coordinator"
DATA_KEY_STATS_COORDINATOR = "stats_coordinator"
DATA_KEY_CLIENT = "client"
DATA_KEY_WRITE_PENDING = "write_pending"
DATA_KEY_STATS_REFRESH_UNSUB = "stats_refresh_unsub"
DATA_KEY_WASH_ERROR_UNSUB = "wash_error_unsub"
CONF_KEY_USE_ENCRYPTION = "use_encryption"
CONF_KEY_MODE = "mode"
MODE_READ_ONLY = "read_only"
MODE_FULL_CONTROL = "full_control"
CONF_KEY_PROGRAMS = "simply_fi_programs"
CONF_KEY_DOWNLOADABLE_PROGRAMS = "simply_fi_downloadable_programs"
CONF_KEY_DEVICE_MODEL = "device_model"
CONF_KEY_PROGRAM_LANGUAGE = "program_language"
CONF_KEY_BRAND = "brand"
UNIQUE_ID_WASHER_DRYER = "{0}-washer_dryer"
UNIQUE_ID_WASH_PROGRAM = "{0}-wash_program"
UNIQUE_ID_WASH_CYCLE_STATUS = "{0}-wash_cycle_status"
UNIQUE_ID_WASH_REMAINING_TIME = "{0}-wash_remaining_time"
UNIQUE_ID_WASH_TEMPERATURE = "{0}-wash_temperature"
UNIQUE_ID_WASH_SPIN_SPEED = "{0}-wash_spin_speed"
UNIQUE_ID_WASH_FILL_PERCENT = "{0}-wash_fill_percent"
UNIQUE_ID_WASH_ERROR = "{0}-wash_error"
UNIQUE_ID_WASH_DELAY = "{0}-wash_delay"
UNIQUE_ID_WASH_NTC_WATER = "{0}-wash_ntc_water"
UNIQUE_ID_WASH_NTC_DRUM = "{0}-wash_ntc_drum"
UNIQUE_ID_WASH_MOTOR_FREQ = "{0}-wash_motor_freq"
UNIQUE_ID_WASH_TOTAL_CYCLES = "{0}-wash_total_cycles"
UNIQUE_ID_WASH_DRY_TOTAL_CYCLES = "{0}-wash_dry_total_cycles"
UNIQUE_ID_WASH_SOIL_LEVEL = "{0}-wash_soil_level"
UNIQUE_ID_WASH_REMOTE_CONTROL = "{0}-wash_remote_control"
SOIL_LABELS: dict[int, str] = {1: "low", 2: "normal", 3: "high"}
SOIL_LABELS_REVERSE: dict[str, int] = {v: k for k, v in SOIL_LABELS.items()}
STEAM_DURATION_OFFSETS: dict[str, int] = {"C": 37, "S": 29, "R": 35}
WASH_OPTION_DURATION_DELTAS_STANDARD: dict[str, int] = {
    "wash_option_prewash": 20,
    "wash_option_extra_dose": 20,
    "wash_option_rinse_1": 10,
    "wash_option_rinse_2": 20,
    "wash_option_rinse_3": 30,
}
WASH_OPTION_DURATION_DELTAS_REDUCED: dict[str, int] = {
    "wash_option_prewash": 15,
    "wash_option_extra_dose": 15,
    "wash_option_rinse_1": 6,
    "wash_option_rinse_2": 12,
    "wash_option_rinse_3": 18,
}
UNIQUE_ID_WASH_ESTIMATED_DURATION = "{0}-wash_estimated_duration"
UNIQUE_ID_WASH_SCHEDULED_START = "{0}-wash_scheduled_start"
UNIQUE_ID_WASH_SCHEDULED_FINISH = "{0}-wash_scheduled_finish"
UNIQUE_ID_WASH_LIQUID_DETERGENT = "{0}-wash_liquid_detergent"
UNIQUE_ID_WASH_POWDER_DETERGENT = "{0}-wash_powder_detergent"
UNIQUE_ID_WASH_CYCLE_CAPACITY = "{0}-wash_cycle_capacity"
UNIQUE_ID_WASH_DRY_TARGET = "{0}-wash_dry_target"
PROGRAM_TYPE_WASHING = "washing"
PROGRAM_TYPE_DRYING = "drying"
PROGRAM_TYPE_WASH_AND_DRY = "wash_and_dry"
PROGRAM_TYPES: list[str] = [
    PROGRAM_TYPE_WASHING,
    PROGRAM_TYPE_DRYING,
    PROGRAM_TYPE_WASH_AND_DRY,
]
DRY_TARGET_NO_DRY = "no_dry"
DRY_TARGET_EXTRA_DRY = "extra_dry"
DRY_TARGET_IRON_DRY = "iron_dry"
DRY_TARGET_CUPBOARD_DRY = "cupboard_dry"
DRY_TARGET_120_MIN = "120_minutes"
DRY_TARGET_90_MIN = "90_minutes"
DRY_TARGET_60_MIN = "60_minutes"
DRY_TARGET_30_MIN = "30_minutes"
DRY_TARGET_WOOL_DRY = "wool_dry"
DRY_TARGET_COOLDOWN = "cooldown"
DRY_TARGET_OPTIONS_FULL: list[str] = [
    DRY_TARGET_NO_DRY,
    DRY_TARGET_EXTRA_DRY,
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_IRON_DRY,
    DRY_TARGET_120_MIN,
    DRY_TARGET_90_MIN,
    DRY_TARGET_60_MIN,
    DRY_TARGET_30_MIN,
]
DRY_TARGET_OPTIONS_ONLY_DRY: list[str] = [
    DRY_TARGET_EXTRA_DRY,
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_IRON_DRY,
    DRY_TARGET_120_MIN,
    DRY_TARGET_90_MIN,
    DRY_TARGET_60_MIN,
    DRY_TARGET_30_MIN,
]
DUALTECH_DRY_TARGET_TO_VALUE: dict[str, int] = {
    DRY_TARGET_NO_DRY: 0,
    DRY_TARGET_EXTRA_DRY: 1,
    DRY_TARGET_CUPBOARD_DRY: 2,
    DRY_TARGET_IRON_DRY: 3,
    DRY_TARGET_120_MIN: 5,
    DRY_TARGET_90_MIN: 6,
    DRY_TARGET_60_MIN: 7,
    DRY_TARGET_30_MIN: 8,
    DRY_TARGET_WOOL_DRY: 9,
}
DUALTECH_VALUE_TO_DRY_TARGET: dict[int, str] = {
    0: DRY_TARGET_NO_DRY,
    1: DRY_TARGET_EXTRA_DRY,
    2: DRY_TARGET_CUPBOARD_DRY,
    3: DRY_TARGET_IRON_DRY,
    4: DRY_TARGET_COOLDOWN,
    5: DRY_TARGET_120_MIN,
    6: DRY_TARGET_90_MIN,
    7: DRY_TARGET_60_MIN,
    8: DRY_TARGET_30_MIN,
    9: DRY_TARGET_WOOL_DRY,
}
FLANGIA_PROGRAMS_TO_HIDE: frozenset[str] = frozenset(
    {"MAINTENANCE", "SMART_FI_PLUS", "ONE_FI_EXTRA", "TUMBLING"}
)
# Initial whole-cycle RemTime readings on the CBDO, excluding start delay.
# These are estimates for Special 49, not standalone drying durations.
SPECIAL_49_COMBINED_MINUTES: dict[str, int] = {
    DRY_TARGET_IRON_DRY: 129,
    DRY_TARGET_CUPBOARD_DRY: 199,
    DRY_TARGET_EXTRA_DRY: 219,
}
DRY_TARGET_DURATIONS: dict[str, int] = {
    DRY_TARGET_NO_DRY: 0,
    DRY_TARGET_IRON_DRY: 90,
    DRY_TARGET_CUPBOARD_DRY: 120,
    DRY_TARGET_EXTRA_DRY: 150,
    DRY_TARGET_120_MIN: 120,
    DRY_TARGET_90_MIN: 90,
    DRY_TARGET_60_MIN: 60,
    DRY_TARGET_30_MIN: 30,
}
CONF_KEY_IS_WASHING_MACHINE = "is_washing_machine"
CONF_KEY_IS_WASHER_DRYER = "is_washer_dryer"
CONF_KEY_IS_TUMBLE_DRYER = "is_tumble_dryer"
CONF_KEY_IS_DISHWASHER = "is_dishwasher"
CONF_KEY_INTERFACE_TYPE = "interface_type"
NOTIF_ID_WASH_ERROR = "vz_candy_{0}_wash_error"
UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT = "{0}-wash_program_type_select"
UNIQUE_ID_WASH_PROGRAM_SELECT = "{0}-wash_program_select"
UNIQUE_ID_WASH_PROGRAM_DESCRIPTION = "{0}-wash_program_description"
UNIQUE_ID_WASH_TEMP_SELECT = "{0}-wash_temp_select"
UNIQUE_ID_WASH_SPIN_SELECT = "{0}-wash_spin_select"
UNIQUE_ID_WASH_SOIL_SELECT = "{0}-wash_soil_select"
UNIQUE_ID_WASH_DRY_SELECT = "{0}-wash_dry_select"
UNIQUE_ID_WASH_DELAY_NUMBER = "{0}-wash_delay_number"
UNIQUE_ID_WASH_START_BUTTON = "{0}-wash_start_button"
UNIQUE_ID_WASH_STOP_BUTTON = "{0}-wash_stop_button"
UNIQUE_ID_WASH_STEAM_SWITCH = "{0}-wash_steam_switch"
UNIQUE_ID_WASH_NFC_SWITCH = "{0}-wash_nfc_switch"
UNIQUE_ID_WASH_OPTION_PREWASH = "{0}-wash_option_prewash"
UNIQUE_ID_WASH_OPTION_HYGIENE = "{0}-wash_option_hygiene"
UNIQUE_ID_WASH_OPTION_GOODNIGHT = "{0}-wash_option_goodnight"
UNIQUE_ID_WASH_OPTION_RINSE_1 = "{0}-wash_option_rinse_1"
WASH_OPTIONS: list[tuple[int, str, str, str]] = [
    (1, "wash_option_prewash", "wash_option_prewash", "Prewash"),
    (2, "wash_option_hygiene", "wash_option_hygiene", "Hygiene"),
    (4, "wash_option_anticrease", "wash_option_anticrease", "Anti-crease"),
    (8, "wash_option_goodnight", "wash_option_goodnight", "Good Night"),
    (16, "wash_option_rinse_1", "wash_option_rinse_1", "Extra rinse +1"),
    (32, "wash_option_rinse_2", "wash_option_rinse_2", "Extra rinse +2"),
    (64, "wash_option_rinse_3", "wash_option_rinse_3", "Extra rinse +3"),
    (128, "wash_option_acquaplus", "wash_option_acquaplus", "AquaPlus"),
]
DEVICE_NAME_WASHER_DRYER = "VZ Candy CBDO485TWME/1-S"
SUGGESTED_AREA_BATHROOM = "Bathroom"
