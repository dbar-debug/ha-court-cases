"""Налаштування інтеграції через UI (Config Flow)."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol
from aiohttp import ClientError, ClientResponseError

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig

from .const import (
    CONF_API_TOKEN,
    CONF_BASE_URL,
    CONF_FULL_NAME,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MIN_SCAN_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BASE_URL): str,
        vol.Required(CONF_API_TOKEN): str,
        vol.Optional(CONF_FULL_NAME, default=""): str,
    }
)


async def _validate(hass, base_url: str, api_token: str) -> None:
    """Перевіряє адресу й токен одним легким запитом до відкритих даних.

    /hearings/by-name не чіпає КЕП (легкий), але все одно захищений
    API_TOKEN — підходить для швидкої перевірки з'єднання.
    """
    session = async_get_clientsession(hass)
    url = f"{base_url.rstrip('/')}/hearings/by-name"
    headers = {"Authorization": f"Bearer {api_token}"}
    async with asyncio.timeout(20):
        resp = await session.get(url, headers=headers, params={"name": "Перевірка звʼязку"})
        resp.raise_for_status()


class CourtCasesConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow для Court Cases."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = user_input[CONF_BASE_URL].strip()
            api_token = user_input[CONF_API_TOKEN].strip()

            await self.async_set_unique_id(base_url)
            self._abort_if_unique_id_configured()

            try:
                await _validate(self.hass, base_url, api_token)
            except ClientResponseError as err:
                errors["base"] = "invalid_auth" if err.status == 401 else "cannot_connect"
            except (ClientError, TimeoutError, asyncio.TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=base_url,
                    data={CONF_BASE_URL: base_url, CONF_API_TOKEN: api_token},
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "CourtCasesOptionsFlow":
        return CourtCasesOptionsFlow(config_entry)


class CourtCasesOptionsFlow(config_entries.OptionsFlow):
    """Дозволяє змінити інтервал опитування після налаштування."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = self._config_entry.options.get(
            "scan_interval_minutes", DEFAULT_SCAN_INTERVAL_MINUTES
        )
        schema = vol.Schema(
            {
                vol.Required("scan_interval_minutes", default=current): NumberSelector(
                    NumberSelectorConfig(min=MIN_SCAN_INTERVAL_MINUTES, max=1440, step=5)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
