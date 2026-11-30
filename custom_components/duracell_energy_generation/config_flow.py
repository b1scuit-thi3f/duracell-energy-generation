from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .api import DuracellApiClient, DuracellApiError, DuracellAuthError
from .const import (
    CONF_CLOUD_READ_ONLY,
    CONF_CONNECTION,
    CONF_GOODS_ID,
    CONF_HOST,
    CONF_INVERTER_AUTO_ID,
    CONF_INVERTER_NAME,
    CONF_MEMBER_AUTO_ID,
    CONF_MEMBER_ID,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PROXY_HOST,
    CONF_PROXY_PORT,
    CONF_UNIT_ID,
    CONNECTION_CLOUD,
    CONNECTION_HYBRID,
    CONNECTION_LOCAL,
    DEFAULT_MODBUS_PORT,
    DEFAULT_MODBUS_UNIT,
    DOMAIN,
    cloud_read_only_enabled,
)
from .modbus_client import DuracellModbusClient, DuracellModbusError, endpoint_from_config
from .modbus_registers import READ_BLOCKS, identity_from_registers

_LOGGER = logging.getLogger(__name__)

_RECONFIGURE_CONNECTIONS = (CONNECTION_LOCAL, CONNECTION_HYBRID, CONNECTION_CLOUD)


async def _async_probe_modbus(data: dict[str, Any]) -> dict[int, int]:
    """Read the inverter the way the local and hybrid steps do.

    Raises DuracellModbusError when the dongle or proxy does not answer.
    """

    target_host, target_port = endpoint_from_config(data)
    client = DuracellModbusClient(
        host=target_host,
        port=target_port,
        unit_id=int(data[CONF_UNIT_ID]),
    )
    try:
        return await client.async_read_blocks(READ_BLOCKS)
    except DuracellModbusError as err:
        _LOGGER.warning(
            "Could not read Modbus TCP %s:%s: %s",
            target_host,
            target_port,
            err,
        )
        raise


class DuracellConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Duracell Energy Generation."""

    VERSION = 1

    def __init__(self) -> None:
        self._member_id: str | None = None
        self._password: str | None = None
        self._member_auto_id: str | None = None
        self._groups: list[dict[str, Any]] = []
        self._connection = CONNECTION_CLOUD
        self._modbus_data: dict[str, Any] = {}

    async def async_step_user(self, user_input=None):
        """Choose cloud or local Modbus."""

        return self.async_show_menu(
            step_id="user",
            menu_options=["cloud", "local", "hybrid"],
        )

    async def async_step_cloud(self, user_input=None):
        """Handle Duracell account login."""

        errors: dict[str, str] = {}

        if user_input is not None:
            member_id = user_input[CONF_MEMBER_ID]
            password = user_input[CONF_PASSWORD]

            session = async_get_clientsession(self.hass)
            api = DuracellApiClient(
                session=session,
                member_id=member_id,
                password=password,
            )

            try:
                login_data = await api.async_login()
                groups = await api.async_get_group_list()
            except DuracellAuthError:
                errors["base"] = "invalid_auth"
            except DuracellApiError:
                errors["base"] = "cannot_connect"
                _LOGGER.exception("Unable to connect to Duracell API")
            except Exception:
                errors["base"] = "unknown"
                _LOGGER.exception("Unexpected error setting up Duracell integration")
            else:
                if not groups:
                    errors["base"] = "no_inverters"
                else:
                    self._member_id = member_id
                    self._password = password
                    self._member_auto_id = str(login_data["MemberAutoID"])
                    self._connection = CONNECTION_CLOUD
                    self._groups = groups

                    return await self.async_step_inverter()

        schema = vol.Schema(
            {
                vol.Required(CONF_MEMBER_ID): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )

        return self.async_show_form(
            step_id="cloud",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_local(self, user_input=None):
        """Connect to the inverter, or to a Modbus TCP proxy, on the LAN."""

        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            unit_id = int(user_input[CONF_UNIT_ID])
            proxy_host = str(user_input.get(CONF_PROXY_HOST) or "").strip()
            proxy_port = user_input.get(CONF_PROXY_PORT)

            if not host:
                errors[CONF_HOST] = "invalid_host"
            elif not 1 <= port <= 65535 or (
                proxy_port is not None and not 1 <= int(proxy_port) <= 65535
            ):
                errors["base"] = "invalid_port"
            elif not 0 <= unit_id <= 247:
                errors["base"] = "invalid_unit"
            else:
                entry_data = {
                    CONF_CONNECTION: CONNECTION_LOCAL,
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_UNIT_ID: unit_id,
                    CONF_PROXY_HOST: proxy_host,
                    CONF_PROXY_PORT: int(proxy_port) if proxy_port else port,
                }
                try:
                    raw = await _async_probe_modbus(entry_data)
                except DuracellModbusError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    errors["base"] = "unknown"
                    _LOGGER.exception("Unexpected Modbus setup error")
                else:
                    identity = identity_from_registers(raw)
                    serial = identity.get("serial") or f"modbus-{host}"
                    model = identity.get("model")
                    await self.async_set_unique_id(str(serial))
                    self._abort_if_unique_id_configured()
                    title = (
                        user_input.get(CONF_INVERTER_NAME)
                        or model
                        or f"Duracell {host}"
                    )
                    return self.async_create_entry(
                        title=title,
                        data={
                            **entry_data,
                            CONF_GOODS_ID: serial,
                            CONF_INVERTER_NAME: title,
                            "model": model,
                            "protocol_version": identity.get("protocol_version"),
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_MODBUS_PORT): int,
                vol.Required(CONF_UNIT_ID, default=DEFAULT_MODBUS_UNIT): int,
                vol.Optional(CONF_PROXY_HOST): str,
                vol.Optional(CONF_PROXY_PORT): int,
                vol.Optional(CONF_INVERTER_NAME): str,
            }
        )

        return self.async_show_form(
            step_id="local",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_hybrid(self, user_input=None):
        """Collect the inverter address and the Duracell account."""

        errors: dict[str, str] = {}

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            unit_id = int(user_input[CONF_UNIT_ID])
            proxy_host = str(user_input.get(CONF_PROXY_HOST) or "").strip()
            proxy_port = user_input.get(CONF_PROXY_PORT)
            member_id = user_input[CONF_MEMBER_ID]
            password = user_input[CONF_PASSWORD]

            if not host:
                errors[CONF_HOST] = "invalid_host"
            elif not 1 <= port <= 65535 or (
                proxy_port is not None and not 1 <= int(proxy_port) <= 65535
            ):
                errors["base"] = "invalid_port"
            elif not 0 <= unit_id <= 247:
                errors["base"] = "invalid_unit"
            else:
                modbus_data = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_UNIT_ID: unit_id,
                    CONF_PROXY_HOST: proxy_host,
                    CONF_PROXY_PORT: int(proxy_port) if proxy_port else port,
                }
                try:
                    raw = await _async_probe_modbus(modbus_data)
                except DuracellModbusError:
                    errors["base"] = "cannot_connect"
                except Exception:
                    errors["base"] = "unknown"
                    _LOGGER.exception("Unexpected Modbus setup error")
                else:
                    identity = identity_from_registers(raw)
                    session = async_get_clientsession(self.hass)
                    api = DuracellApiClient(
                        session=session,
                        member_id=member_id,
                        password=password,
                    )
                    try:
                        login_data = await api.async_login()
                        groups = await api.async_get_group_list()
                    except DuracellAuthError:
                        errors["base"] = "invalid_auth"
                    except DuracellApiError:
                        errors["base"] = "cannot_connect"
                        _LOGGER.exception("Unable to connect to Duracell API")
                    except Exception:
                        errors["base"] = "unknown"
                        _LOGGER.exception("Unexpected error setting up Duracell integration")
                    else:
                        if not groups:
                            errors["base"] = "no_inverters"
                        else:
                            self._connection = CONNECTION_HYBRID
                            self._modbus_data = {
                                **modbus_data,
                                "model": identity.get("model"),
                                "protocol_version": identity.get("protocol_version"),
                                "serial": identity.get("serial"),
                            }
                            self._member_id = member_id
                            self._password = password
                            self._member_auto_id = str(login_data["MemberAutoID"])
                            self._groups = groups
                            return await self.async_step_inverter()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_MODBUS_PORT): int,
                vol.Required(CONF_UNIT_ID, default=DEFAULT_MODBUS_UNIT): int,
                vol.Optional(CONF_PROXY_HOST): str,
                vol.Optional(CONF_PROXY_PORT): int,
                vol.Required(CONF_MEMBER_ID): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )

        return self.async_show_form(
            step_id="hybrid",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_inverter(self, user_input=None):
        """Select inverter and optional friendly name."""

        errors: dict[str, str] = {}

        inverter_options: dict[str, str] = {}

        for group in self._groups:
            goods_id = str(group.get("GoodsTypeName") or "")
            if not goods_id:
                continue

            label_parts = [goods_id]

            curr_pac = group.get("CurrPac")
            last_update = group.get("LastUpdate")

            if curr_pac is not None:
                label_parts.append(f"{curr_pac} W")

            if last_update:
                label_parts.append(f"updated {last_update}")

            inverter_options[goods_id] = " - ".join(label_parts)

        if not inverter_options:
            return self.async_abort(reason="no_inverters")

        schema = vol.Schema(
            {
                vol.Required(CONF_GOODS_ID): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": value, "label": label}
                            for value, label in inverter_options.items()
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_INVERTER_NAME): selector.TextSelector(),
            }
        )

        if user_input is not None:
            goods_id = user_input[CONF_GOODS_ID]
            friendly_name = user_input.get(CONF_INVERTER_NAME)

            selected_group = next(
                (
                    group
                    for group in self._groups
                    if str(group.get("GoodsTypeName")) == goods_id
                ),
                None,
            )

            if selected_group is None:
                errors["base"] = "invalid_inverter"
            else:
                inverter_auto_id = str(selected_group.get("AutoID") or "")

                await self.async_set_unique_id(goods_id)
                self._abort_if_unique_id_configured()

                title = friendly_name or f"Duracell Inverter {goods_id}"

                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_CONNECTION: self._connection,
                        CONF_MEMBER_ID: self._member_id,
                        CONF_PASSWORD: self._password,
                        CONF_MEMBER_AUTO_ID: self._member_auto_id,
                        CONF_GOODS_ID: goods_id,
                        CONF_INVERTER_AUTO_ID: inverter_auto_id,
                        CONF_INVERTER_NAME: title,
                        **self._modbus_data,
                    },
                )

        return self.async_show_form(
            step_id="inverter",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input=None):
        """Change the address, connection mode, and hybrid cloud read-only flag."""

        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        current_connection = entry.data.get(CONF_CONNECTION, CONNECTION_CLOUD)
        if current_connection not in _RECONFIGURE_CONNECTIONS:
            current_connection = CONNECTION_HYBRID

        suggested = {
            CONF_HOST: entry.data.get(CONF_HOST, ""),
            CONF_PORT: entry.data.get(CONF_PORT, DEFAULT_MODBUS_PORT),
            CONF_UNIT_ID: entry.data.get(CONF_UNIT_ID, DEFAULT_MODBUS_UNIT),
            CONF_CONNECTION: current_connection,
            CONF_CLOUD_READ_ONLY: cloud_read_only_enabled(entry.data, entry.options),
        }

        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            unit_id = int(user_input[CONF_UNIT_ID])
            connection = user_input[CONF_CONNECTION]
            cloud_read_only = bool(user_input[CONF_CLOUD_READ_ONLY])
            suggested = {
                CONF_HOST: host,
                CONF_PORT: port,
                CONF_UNIT_ID: unit_id,
                CONF_CONNECTION: connection,
                CONF_CLOUD_READ_ONLY: cloud_read_only,
            }

            if connection in (CONNECTION_LOCAL, CONNECTION_HYBRID) and not host:
                errors[CONF_HOST] = "invalid_host"
            elif not 1 <= port <= 65535:
                errors["base"] = "invalid_port"
            elif not 0 <= unit_id <= 247:
                errors["base"] = "invalid_unit"
            elif connection not in _RECONFIGURE_CONNECTIONS:
                errors["base"] = "unknown"
            else:
                if connection in (CONNECTION_LOCAL, CONNECTION_HYBRID):
                    probe = {
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_UNIT_ID: unit_id,
                        CONF_PROXY_HOST: entry.data.get(CONF_PROXY_HOST, ""),
                        CONF_PROXY_PORT: entry.data.get(CONF_PROXY_PORT),
                    }
                    try:
                        await _async_probe_modbus(probe)
                    except DuracellModbusError:
                        errors["base"] = "cannot_connect"
                    except Exception:
                        errors["base"] = "unknown"
                        _LOGGER.exception("Unexpected Modbus setup error")
                if not errors:
                    return self.async_update_reload_and_abort(
                        entry,
                        data_updates={
                            CONF_HOST: host,
                            CONF_PORT: port,
                            CONF_UNIT_ID: unit_id,
                            CONF_CONNECTION: connection,
                            CONF_CLOUD_READ_ONLY: cloud_read_only,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=suggested[CONF_HOST]): str,
                vol.Required(CONF_PORT, default=suggested[CONF_PORT]): int,
                vol.Required(CONF_UNIT_ID, default=suggested[CONF_UNIT_ID]): int,
                vol.Required(
                    CONF_CONNECTION, default=suggested[CONF_CONNECTION]
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": CONNECTION_LOCAL, "label": "Local Modbus TCP"},
                            {"value": CONNECTION_HYBRID, "label": "Cloud and local"},
                            {"value": CONNECTION_CLOUD, "label": "Duracell cloud"},
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_CLOUD_READ_ONLY, default=suggested[CONF_CLOUD_READ_ONLY]
                ): bool,
            }
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )
