"""DataUpdateCoordinator: читає статичний знімок court-cases-app (/ha/snapshot.json).

Знімок пише export_ha_snapshot.py бекенду за розкладом (systemd-таймер,
не при кожному опитуванні з HA) — тож тут немає ні КЕП, ні вибагливого
токена-Bearer: лише звичайний GET статичного файлу, захищений ключем
у query (?key=...), бо IP-фільтрація на nginx непридатна (Windows
netsh portproxy підміняє джерело на свою внутрішню адресу для будь-
якого запиту — перевірено на практиці).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from aiohttp import ClientError, ClientResponseError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_REQUEST_TIMEOUT = 20
_SNAPSHOT_PATH = "/ha/snapshot.json"


class CourtCasesCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Тягне /ha/snapshot.json за один цикл оновлення."""

    def __init__(
        self,
        hass: HomeAssistant,
        base_url: str,
        snapshot_key: str,
        scan_interval_minutes: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval_minutes),
        )
        self._base_url = base_url.rstrip("/")
        self._snapshot_key = snapshot_key

    def _snapshot_url(self) -> str:
        url = f"{self._base_url}{_SNAPSHOT_PATH}"
        if self._snapshot_key:
            url += f"?key={self._snapshot_key}"
        return url

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        try:
            async with asyncio.timeout(_REQUEST_TIMEOUT):
                resp = await session.get(self._snapshot_url())
                resp.raise_for_status()
                snapshot = await resp.json(content_type=None)
        except ClientResponseError as err:
            if err.status == 403:
                raise UpdateFailed(
                    "Доступ заборонено (403) — перевірте токен знімку (nginx $ha_snapshot_key)"
                ) from err
            if err.status == 404:
                raise UpdateFailed(
                    "Знімок не знайдено (404) — чи запускався ha-snapshot.timer на сервері?"
                ) from err
            raise UpdateFailed(f"Бекенд повернув помилку: {err.status} {err.message}") from err
        except (ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Не вдалося звʼязатися з {self._base_url}: {err}") from err

        return {
            "cases": snapshot.get("cases", []),
            "hearings": snapshot.get("hearings", []),
            "debtors": snapshot.get("debtors", []),
            "generated_at": snapshot.get("generated_at"),
        }
