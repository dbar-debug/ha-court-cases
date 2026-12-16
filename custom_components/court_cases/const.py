"""Константи інтеграції Court Cases."""

DOMAIN = "court_cases"

CONF_BASE_URL = "base_url"
CONF_API_TOKEN = "api_token"
CONF_FULL_NAME = "full_name"

DEFAULT_SCAN_INTERVAL_MINUTES = 60
MIN_SCAN_INTERVAL_MINUTES = 15

# /cabinet/cases виконує повний вхід через КЕП (Playwright) — тож не варто
# опитувати частіше, ніж раз на 15+ хвилин.
