"""DataUpdateCoordinator: опитує бекенд court-cases-app за справами й засіданнями."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from aiohttp import ClientError, ClientResponseError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_API_TOKEN, CONF_BASE_URL, CONF_FULL_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

_REQUEST_TIMEOUT = 60  # /cabinet/cases робить вхід через КЕП — перший запит повільний


class CourtCasesCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Тягне /cabinet/cases і /cabinet/hearings за один цикл оновлення."""

    def __init__(
        self,
        hass: HomeAssistant,
        base_url: str,
        api_token: str,
        full_name: str,
        scan_interval_minutes: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=scan_interval_minutes),
        )
        self._base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._full_name = full_name.strip()

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        try:
            async with asyncio.timeout(_REQUEST_TIMEOUT):
                cases = await self._get_json(session, "/cabinet/cases")
            async with asyncio.timeout(_REQUEST_TIMEOUT):
                hearings = await self._get_json(session, "/cabinet/hearings")
            debtors: list[dict[str, Any]] = []
            if self._full_name:
                async with asyncio.timeout(_REQUEST_TIMEOUT):
                    debtors_resp = await self._get_json(
                        session, "/debtors/search", params={"q": self._full_name}
                    )
                debtors = debtors_resp.get("debtors", [])
        except ClientResponseError as err:
            if err.status == 401:
                raise UpdateFailed("Невірний або відкликаний токен доступу (API_TOKEN)") from err
            raise UpdateFailed(f"Бекенд повернув помилку: {err.status} {err.message}") from err
        except (ClientError, TimeoutError) as err:
            raise UpdateFailed(f"Не вдалося звʼязатися з {self._base_url}: {err}") from err

        return {
            "cases": cases.get("cases", []),
            "hearings": hearings.get("hearings", []),
            "debtors": debtors,
        }

    async def _get_json(self, session, path: str, params: dict | None = None) -> dict[str, Any]:
        resp = await session.get(f"{self._base_url}{path}", headers=self._headers, params=params)
        resp.raise_for_status()
        return await resp.json()
