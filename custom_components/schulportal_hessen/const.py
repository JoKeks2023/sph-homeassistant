"""Constants for the Schulportal Hessen integration."""

from datetime import timedelta

DOMAIN = "schulportal_hessen"

CONF_SCHOOL_ID = "school_id"
CONF_SCHOOL_NAME = "school_name"
CONF_QUERY = "query"
CONF_SCHOOL = "school"

# Coordinator runs often; each category has its own time-to-live so the portal
# is not asked for data that rarely changes.
UPDATE_INTERVAL = timedelta(minutes=30)
TTL_SUBSTITUTIONS = timedelta(minutes=25)
TTL_HOMEWORK = timedelta(hours=1)
TTL_CALENDAR = timedelta(hours=6)
TTL_TIMETABLE = timedelta(hours=12)
TTL_APPLETS = timedelta(hours=6)

# Applet names (lower case, substring match) as listed by the portal.
APPLET_SUBSTITUTIONS = "vertretungsplan"
APPLET_TIMETABLE = "stundenplan"
APPLET_CALENDAR = "kalender"
APPLET_HOMEWORK = "mein unterricht"

EVENT_NEW_HOMEWORK = f"{DOMAIN}_new_homework"
EVENT_NEW_SUBSTITUTION = f"{DOMAIN}_new_substitution"
EVENT_NEW_CANCELLATION = f"{DOMAIN}_new_cancellation"
EVENT_ROOM_CHANGED = f"{DOMAIN}_room_changed"
EVENT_TEACHER_CHANGED = f"{DOMAIN}_teacher_changed"
EVENT_HOMEWORK_CHANGED = f"{DOMAIN}_homework_changed"

MAX_ATTRIBUTE_ITEMS = 25

# Substitution kinds ("Art") that mean the lesson does not take place
# (lower case, exact match). Extend if the portal uses further wording.
CANCELLATION_KINDS = frozenset(
    {"entfall", "freisetzung", "unterrichtsfrei", "entfällt", "fällt aus"}
)

CONF_FIRST_HOURS = "first_hours"
DEFAULT_FIRST_HOURS = 2
CONF_EXTRA_FREE_DAYS = "extra_free_days"

# Repair: the timetable is practically never legitimately empty, so an empty
# result on this many consecutive fetches suggests the portal markup changed.
# (Substitutions/homework are often legitimately empty and are not checked.)
EMPTY_TIMETABLE_THRESHOLD = 2
ISSUE_TRACKER_URL = "https://github.com/JoKeks2023/sph-homeassistant/issues"
