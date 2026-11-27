"""Config flow: phone number -> SMS code -> JWT. Two steps."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult

from .api import ZeekrAuthError, ZeekrCNClient
from .const import (
    CONF_IP, CONF_JWT, CONF_MOBILE, CONF_MODEL, CONF_REGION_CODE, CONF_SDK, CONF_UTDID,
    DEFAULT_IP, DEFAULT_MODEL, DEFAULT_REGION, DEFAULT_SDK, DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class ZeekrConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the Zeekr China config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._client: ZeekrCNClient | None = None
        self._mobile: str | None = None
        self._region: str = DEFAULT_REGION

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 1 — ask for phone number and send the SMS."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._mobile = user_input[CONF_MOBILE].strip()
            self._region = user_input.get(CONF_REGION_CODE, DEFAULT_REGION).strip()
            await self.async_set_unique_id(f"{self._region}-{self._mobile}")
            self._abort_if_unique_id_configured()
            self._client = ZeekrCNClient(
                mobile=self._mobile, region_code=self._region,
                model=DEFAULT_MODEL, android_sdk=DEFAULT_SDK, ip=DEFAULT_IP,
            )
            try:
                await self.hass.async_add_executor_job(self._client.send_sms)
            except ZeekrAuthError as err:
                errors["base"] = "send_sms_failed"
                _LOGGER.error("send_sms failed: %s", err)
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
                _LOGGER.exception("send_sms transport error")
            else:
                return await self.async_step_code()

        schema = vol.Schema({
            vol.Required(CONF_MOBILE): str,
            vol.Required(CONF_REGION_CODE, default=DEFAULT_REGION): str,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 2 — enter the SMS code and log in."""
        errors: dict[str, str] = {}
        assert self._client is not None
        if user_input is not None:
            code = user_input["sms_code"].strip()
            try:
                user_info = await self.hass.async_add_executor_job(self._client.login, code)
            except ZeekrAuthError as err:
                errors["base"] = "expired" if err.code == "700002" else "invalid_code"
                _LOGGER.error("login failed: %s", err)
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
                _LOGGER.exception("login transport error")
            else:
                title = user_info.get("nickname") or self._mobile
                return self.async_create_entry(
                    title=f"Zeekr {title}",
                    data={
                        CONF_MOBILE: self._mobile, CONF_REGION_CODE: self._region,
                        CONF_UTDID: self._client.utdid, CONF_JWT: self._client.jwt_token,
                        CONF_MODEL: DEFAULT_MODEL, CONF_SDK: DEFAULT_SDK, CONF_IP: DEFAULT_IP,
                    },
                )
        schema = vol.Schema({vol.Required("sms_code"): str})
        return self.async_show_form(step_id="code", data_schema=schema, errors=errors)
