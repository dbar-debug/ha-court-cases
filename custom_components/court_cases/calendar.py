"""Calendar-сутність: заплановані судові засідання."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
import homeassistant.util.dt as dt_util

from .const import DOMAIN

_HEARING_DURATION = timedelta(hours=1)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CourtHearingsCalendar(coordinator, entry.entry_id)])


class CourtHearingsCalendar(CoordinatorEntity, CalendarEntity):
    """Один календар на всі справи користувача."""

    _attr_has_entity_name = True
    _attr_name = "Судові засідання"
    _attr_icon = "mdi:gavel"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_hearings_calendar"

    @property
    def event(self) -> CalendarEvent | None:
        upcoming = self._events(from_dt=dt_util.now())
        return upcoming[0] if upcoming else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return self._events(from_dt=start_date, to_dt=end_date)

    def _events(self, from_dt: datetime, to_dt: datetime | None = None) -> list[CalendarEvent]:
        events: list[CalendarEvent] = []
        for hearing in self.coordinator.data.get("hearings", []):
            event = _hearing_to_event(hearing)
            if event is None:
                continue
            start = _aware_start(event)
            if start < from_dt:
                continue
            if to_dt is not None and start > to_dt:
                continue
            events.append(event)
        events.sort(key=_aware_start)
        return events


def _aware_start(event: CalendarEvent) -> datetime:
    """Повертає event.start як aware datetime у локальному часовому поясі
    (для подій на весь день event.start — звичайний date)."""
    if isinstance(event.start, datetime):
        return dt_util.as_local(event.start)
    return dt_util.start_of_local_day(datetime.combine(event.start, datetime.min.time()))


def _hearing_to_event(hearing: dict) -> CalendarEvent | None:
    date_str = (hearing.get("date") or "").strip()
    if not date_str:
        return None
    case_number = hearing.get("case_number") or "—"
    summary = f"Засідання: {case_number}"

    details = []
    if hearing.get("court_name"):
        details.append(hearing["court_name"])
    if hearing.get("judges"):
        details.append(f"Суддя(і): {hearing['judges']}")
    if hearing.get("case_description"):
        details.append(hearing["case_description"])
    if hearing.get("case_involved"):
        details.append(f"Учасники: {hearing['case_involved']}")
    description = "\n".join(details)
    location = hearing.get("court_room") or ""

    time_str = (hearing.get("time") or "").strip()
    try:
        day = date.fromisoformat(date_str)
    except ValueError:
        return None

    if time_str:
        try:
            hour, minute = (int(p) for p in time_str.split(":")[:2])
        except ValueError:
            time_str = ""
        else:
            start = dt_util.as_local(datetime(day.year, day.month, day.day, hour, minute))
            return CalendarEvent(
                start=start,
                end=start + _HEARING_DURATION,
                summary=summary,
                description=description,
                location=location,
            )

    # Немає точного часу — засідання на весь день.
    return CalendarEvent(
        start=day,
        end=day + timedelta(days=1),
        summary=summary,
        description=description,
        location=location,
    )
