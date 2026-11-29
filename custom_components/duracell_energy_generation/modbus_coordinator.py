"""One Modbus poll shared by the local coordinators.

Separate coordinators would open separate TCP connections. The dongle
allows one. This hub reads every block on one connection, then publishes
slices that match the cloud coordinators' data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOCAL_SCAN_INTERVAL_SECONDS
from .modbus_client import DuracellModbusClient, DuracellModbusError
from .modbus_registers import (
    READ_BLOCKS,
    build_diagnostics,
    build_live,
    build_realtime,
    registers_to_shadow,
)
from .schedule import parse_device_shadow

_LOGGER = logging.getLogger(__name__)


class PassiveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator updated by the hub. A refresh request polls the hub."""

    hub: DuracellModbusHub | None = None

    def __init__(self, hass: HomeAssistant, name: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=name,
            update_interval=None,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        if self.hub is None:
            raise UpdateFailed("Modbus hub is not ready")
        await self.hub.async_request_refresh()
        return self.data or {}

    async def async_request_refresh(self) -> None:
        if self.hub is None:
            return
        await self.hub.async_request_refresh()


class DuracellModbusHub(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the inverter once and fan the result out to entity coordinators."""

    def __init__(self, hass: HomeAssistant, client: DuracellModbusClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=LOCAL_SCAN_INTERVAL_SECONDS),
        )
        self.client = client
        self.live = PassiveCoordinator(hass, "Duracell local live")
        self.schedule = PassiveCoordinator(hass, "Duracell local schedule")
        self.realtime = PassiveCoordinator(hass, "Duracell local realtime")
        self.diagnostics = PassiveCoordinator(hass, "Duracell local diagnostics")
        for coordinator in self._slices():
            coordinator.hub = self

    def _slices(self) -> tuple[PassiveCoordinator, ...]:
        return (self.live, self.schedule, self.realtime, self.diagnostics)

    def _publish(self, raw: dict[int, int]) -> dict[str, Any]:
        live = build_live(raw)
        schedule = parse_device_shadow(registers_to_shadow(raw))
        schedule["work_mode"] = live.get("work_mode")
        schedule["work_mode_code"] = live.get("work_mode_code")
        schedule["time_control_enabled"] = live.get("time_control_enabled")
        diagnostics = build_diagnostics(raw, live)
        diagnostics["inverter"]["DataTime"] = datetime.now().isoformat(timespec="seconds")
        realtime = build_realtime(live)
        realtime["timestamp"] = diagnostics["inverter"]["DataTime"]

        payload = {
            "live": live,
            "schedule": schedule,
            "diagnostics": diagnostics,
            "realtime": realtime,
            "raw": raw,
        }
        self.live.async_set_updated_data(live)
        self.schedule.async_set_updated_data(schedule)
        self.diagnostics.async_set_updated_data(diagnostics)
        self.realtime.async_set_updated_data(realtime)
        return payload

    def _fail(self, err: Exception) -> None:
        for coordinator in self._slices():
            coordinator.last_exception = err
            coordinator.last_update_success = False
            coordinator.async_update_listeners()

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            raw = await self.client.async_read_blocks(READ_BLOCKS)
        except DuracellModbusError as err:
            self._fail(err)
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            self._fail(err)
            raise UpdateFailed(str(err)) from err
        return self._publish(raw)
