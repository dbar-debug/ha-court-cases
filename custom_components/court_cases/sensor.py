"""Сенсори: загальна кількість справ, найближче засідання, по одному сенсору на кожну справу."""
from __future__ import annotations

from datetime import datetime

import homeassistant.util.dt as dt_util
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    known_cases: set[str] = set()

    def _add_new_case_sensors() -> None:
        new_entities = []
        for case in coordinator.data.get("cases", []):
            number = case.get("case_number")
            if not number or number in known_cases:
                continue
            known_cases.add(number)
            new_entities.append(CourtCaseSensor(coordinator, entry.entry_id, number))
        if new_entities:
            async_add_entities(new_entities)

    async_add_entities(
        [
            CourtCasesCountSensor(coordinator, entry.entry_id),
            CourtNextHearingSensor(coordinator, entry.entry_id),
            CourtUpcomingHearingsSensor(coordinator, entry.entry_id),
            CourtDebtorSensor(coordinator, entry.entry_id),
        ]
    )
    _add_new_case_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_case_sensors))


class CourtCasesCountSensor(CoordinatorEntity, SensorEntity):
    """Кількість справ, повернутих кабінетом."""

    _attr_has_entity_name = True
    _attr_name = "Активні справи"
    _attr_icon = "mdi:briefcase-outline"
    _attr_native_unit_of_measurement = "справ"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_cases_count"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("cases", []))

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "знімок_оновлено": self.coordinator.data.get("generated_at"),
            "справи": [
                {
                    "номер": c.get("case_number"),
                    "суд": c.get("court_name"),
                    "статус": c.get("status"),
                    "суддя": c.get("judge"),
                    "позивач": _member_by_role(c, "Позивач"),
                    "дата": c.get("date"),
                    "посилання": c.get("url"),
                }
                for c in self.coordinator.data.get("cases", [])
            ],
        }


def _member_by_role(case: dict, role: str) -> str | None:
    """Шукає учасника справи з точно такою роллю (не 'Представник позивача')."""
    for m in case.get("members", []):
        if m.get("role") == role:
            return m.get("name")
    return None


class CourtNextHearingSensor(CoordinatorEntity, SensorEntity):
    """Дата й час найближчого засідання серед усіх справ."""

    _attr_has_entity_name = True
    _attr_name = "Найближче засідання"
    _attr_icon = "mdi:calendar-clock"
    _attr_device_class = "timestamp"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_next_hearing"

    def _next(self) -> dict | None:
        now = dt_util.now()
        upcoming = []
        for h in self.coordinator.data.get("hearings", []):
            dt = _hearing_datetime(h)
            if dt is not None and dt >= now:
                upcoming.append((dt, h))
        upcoming.sort(key=lambda pair: pair[0])
        return upcoming[0][1] if upcoming else None

    @property
    def native_value(self) -> datetime | None:
        hearing = self._next()
        return _hearing_datetime(hearing) if hearing else None

    @property
    def extra_state_attributes(self) -> dict:
        hearing = self._next()
        if not hearing:
            return {}
        return {
            "справа": hearing.get("case_number"),
            "суд": hearing.get("court_name"),
            "судді": hearing.get("judges"),
            "зала": hearing.get("court_room"),
            "учасники": hearing.get("case_involved"),
        }


class CourtUpcomingHearingsSensor(CoordinatorEntity, SensorEntity):
    """Список найближчих засідань — для текстової агенди на дашборді
    (місячна сітка стандартної calendar-картки погано читається, коли
    засідання розкидані по різних справах)."""

    _attr_has_entity_name = True
    _attr_name = "Найближчі засідання"
    _attr_icon = "mdi:calendar-text"
    _attr_native_unit_of_measurement = "засідань"

    _MAX = 15

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_upcoming_hearings"

    def _upcoming(self) -> list[tuple[datetime, dict]]:
        now = dt_util.now()
        items = []
        for h in self.coordinator.data.get("hearings", []):
            dt = _hearing_datetime(h)
            if dt is not None and dt >= now:
                items.append((dt, h))
        items.sort(key=lambda pair: pair[0])
        return items[: self._MAX]

    @property
    def native_value(self) -> int:
        return len(self._upcoming())

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "засідання": [
                {
                    "дата": dt.strftime("%d.%m.%Y"),
                    "час": dt.strftime("%H:%M"),
                    "справа": h.get("case_number"),
                    "суд": h.get("court_name"),
                    "зала": h.get("court_room"),
                    "судді": h.get("judges"),
                    "опис": h.get("case_description"),
                }
                for dt, h in self._upcoming()
            ]
        }


class CourtDebtorSensor(CoordinatorEntity, SensorEntity):
    """Перевірка за Єдиним реєстром боржників / АСВП (виконавчі провадження).

    Опитується лише якщо в налаштуваннях інтеграції вказано ПІБ — бекенд
    шукає за імʼям у /debtors/search, це не прив'язано до конкретних справ.
    """

    _attr_has_entity_name = True
    _attr_name = "Виконавчі провадження"
    _attr_icon = "mdi:gavel"
    _attr_native_unit_of_measurement = "проваджень"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_debtor_records"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("debtors", []))

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "провадження": [
                {
                    "джерело": d.get("source"),
                    "номер_вп": d.get("vp_num"),
                    "стан": d.get("vp_state"),
                    "дата_відкриття": d.get("vp_begindate"),
                    "стягувач": d.get("creditor_name"),
                    "виконавець": d.get("executor") or d.get("org_name"),
                    "категорія": d.get("category"),
                }
                for d in self.coordinator.data.get("debtors", [])
            ]
        }


class CourtCaseSensor(CoordinatorEntity, SensorEntity):
    """Один сенсор на кожну справу зі списку /cabinet/cases."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:gavel"

    def __init__(self, coordinator, entry_id: str, case_number: str) -> None:
        super().__init__(coordinator)
        self._case_number = case_number
        self._attr_unique_id = f"{entry_id}_case_{case_number}"
        self._attr_name = f"Справа {case_number}"

    def _case(self) -> dict | None:
        for c in self.coordinator.data.get("cases", []):
            if c.get("case_number") == self._case_number:
                return c
        return None

    @property
    def available(self) -> bool:
        return super().available and self._case() is not None

    @property
    def native_value(self) -> str | None:
        case = self._case()
        return case.get("status") if case else None

    @property
    def extra_state_attributes(self) -> dict:
        case = self._case() or {}
        return {
            "суд": case.get("court_name"),
            "суддя": case.get("judge"),
            "дата": case.get("date"),
            "номер_провадження": case.get("proceeding_number"),
            "посилання": case.get("url"),
        }


def _hearing_datetime(hearing: dict | None) -> datetime | None:
    if not hearing:
        return None
    date_str = (hearing.get("date") or "").strip()
    if not date_str:
        return None
    time_str = (hearing.get("time") or "00:00").strip() or "00:00"
    try:
        naive = datetime.fromisoformat(f"{date_str}T{time_str}")
    except ValueError:
        return None
    return dt_util.as_local(naive)
