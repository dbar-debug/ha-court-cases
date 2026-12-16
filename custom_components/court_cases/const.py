"""Константи інтеграції Court Cases."""

DOMAIN = "court_cases"

CONF_BASE_URL = "base_url"
CONF_SNAPSHOT_KEY = "snapshot_key"

DEFAULT_SCAN_INTERVAL_MINUTES = 15
MIN_SCAN_INTERVAL_MINUTES = 1

# Інтеграція лише читає статичний знімок (/ha/snapshot.json, nginx) — сам
# знімок оновлюється окремо, за розкладом бекенду (export_ha_snapshot.py +
# ha-snapshot.timer), тож тут немає причини опитувати рідко.
