"""Config flow: choose SMS (SNC) or GRIC (refreshToken) auth."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult

from .api import ZeekrAuthError, ZeekrCNClient
from .const import (
    AUTH_GRIC, AUTH_SMS, CONF_AUTH_METHOD, CONF_GRIC_ACCESS_TOKEN, CONF_GRIC_REFRESH_TOKEN,
    CONF_IP, CONF_JWT, CONF_MOBILE, CONF_MODEL, CONF_REGION_CODE, CONF_SDK, CONF_UTDID,
    CONF_VEHICLE_IDENTIFIER, DEFAULT_IP, DEFAULT_MODEL, DEFAULT_REGION, DEFAULT_SDK, DOMAIN,
)
from .gric import ZeekrGricClient, ZeekrGricError

_LOGGER = logging.getLogger(__name__)


class ZeekrConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Zeekr China config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._client: ZeekrCNClient | None = None
        self._mobile: str | None = None
        self._region: str = DEFAULT_REGION

    # ---- method picker ----
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return self.async_show_menu(step_id="user", menu_options=["sms", "gric"])

    # ---- SMS / SNC path ----
    async def async_step_sms(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._mobile = user_input[CONF_MOBILE].strip()
            self._region = user_input.get(CONF_REGION_CODE, DEFAULT_REGION).strip()
            await self.async_set_unique_id(f"sms-{self._region}-{self._mobile}")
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
        return self.async_show_form(step_id="sms", data_schema=schema, errors=errors)

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        assert self._client is not None
        if user_input is not None:
            try:
                user_info = await self.hass.async_add_executor_job(
                    self._client.login, user_input["sms_code"].strip())
            except ZeekrAuthError as err:
                errors["base"] = "expired" if err.code == "700002" else "invalid_code"
                _LOGGER.error("login failed: %s", err)
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
                _LOGGER.exception("login transport error")
            else:
                return self.async_create_entry(
                    title=f"Zeekr 7X {user_info.get('nickname') or self._mobile}",
                    data={
                        CONF_AUTH_METHOD: AUTH_SMS,
                        CONF_MOBILE: self._mobile, CONF_REGION_CODE: self._region,
                        CONF_UTDID: self._client.utdid, CONF_JWT: self._client.jwt_token,
                        CONF_MODEL: DEFAULT_MODEL, CONF_SDK: DEFAULT_SDK, CONF_IP: DEFAULT_IP,
                    },
                )
        return self.async_show_form(step_id="code",
                                    data_schema=vol.Schema({vol.Required("sms_code"): str}),
                                    errors=errors)

    # ---- GRIC path ----
    async def async_step_gric(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            refresh = user_input[CONF_GRIC_REFRESH_TOKEN].strip()
            ident = user_input.get(CONF_VEHICLE_IDENTIFIER, "").strip()
            client = ZeekrGricClient(refresh_token=refresh, vehicle_identifier=ident)
            try:
                await self.hass.async_add_executor_job(client.login)
            except ZeekrGricError as err:
                errors["base"] = "gric_token_rejected"
                _LOGGER.error("GRIC login failed: %s", err)
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"
                _LOGGER.exception("GRIC transport error")
            else:
                t = client.tokens()
                await self.async_set_unique_id(f"gric-{client.device_id}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Zeekr 7X (GRIC)",
                    data={
                        CONF_AUTH_METHOD: AUTH_GRIC,
                        CONF_GRIC_REFRESH_TOKEN: t["gric_refresh_token"],
                        CONF_GRIC_ACCESS_TOKEN: t["gric_access_token"],
                        CONF_VEHICLE_IDENTIFIER: ident,
                        CONF_UTDID: client.device_id,
                    },
                )
        schema = vol.Schema({
            vol.Required(CONF_GRIC_REFRESH_TOKEN): str,
            vol.Optional(CONF_VEHICLE_IDENTIFIER, default=""): str,
        })
        return self.async_show_form(step_id="gric", data_schema=schema, errors=errors)
