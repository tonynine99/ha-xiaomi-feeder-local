from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_HOST, CONF_NAME, CONF_TOKEN, DEFAULT_NAME, DOMAIN
from .protocol import (
    FeederAuthenticationError,
    FeederConnectionError,
    XiaomiFeederLocalProtocol,
)

_LOGGER = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"^[0-9a-fA-F]{32}$")


class XiaomiFeederLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle LAN-only setup for Xiaomi Smart Pet Food Feeder 2 (IP + 32-char token)."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return XiaomiFeederLocalOptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip().lower()
            name = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip() or DEFAULT_NAME

            if not TOKEN_RE.match(token):
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                client = XiaomiFeederLocalProtocol(host=host, token=token)
                try:
                    info = await self.hass.async_add_executor_job(client.probe_info_sync)
                except FeederAuthenticationError:
                    errors["base"] = "invalid_auth"
                except FeederConnectionError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected error probing feeder at %s", host)
                    errors["base"] = "unknown"
                else:
                    unique_id = (info.mac_address or f"{host}_{token[:8]}").lower()
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()

                    return self.async_create_entry(
                        title=name,
                        data={
                            CONF_HOST: host,
                            CONF_TOKEN: token,
                            CONF_NAME: name,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_TOKEN): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class XiaomiFeederLocalOptionsFlow(OptionsFlow):
    """Allow updating feeder LAN IP, token, or display name."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self._entry.data, **self._entry.options}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip().lower()
            name = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip() or DEFAULT_NAME

            if not TOKEN_RE.match(token):
                errors[CONF_TOKEN] = "invalid_token_format"
            else:
                client = XiaomiFeederLocalProtocol(host=host, token=token)
                try:
                    await self.hass.async_add_executor_job(client.probe_info_sync)
                except FeederAuthenticationError:
                    errors["base"] = "invalid_auth"
                except FeederConnectionError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    errors["base"] = "unknown"
                else:
                    return self.async_create_entry(
                        title="",
                        data={
                            CONF_HOST: host,
                            CONF_TOKEN: token,
                            CONF_NAME: name,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
                vol.Required(CONF_TOKEN, default=current.get(CONF_TOKEN, "")): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(CONF_NAME, default=current.get(CONF_NAME, DEFAULT_NAME)): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
