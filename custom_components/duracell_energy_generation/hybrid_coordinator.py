"""Live coordinator that publishes Modbus data plus cloud health and Wi-Fi."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .coordinator import DuracellDataUpdateCoordinator
from .hybrid import merge_hybrid_live
from .modbus_coordinator import DuracellModbusHub

_LOGGER = logging.getLogger(__name__)


class DuracellHybridLiveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Merge each Modbus poll with the latest cloud health and Wi-Fi values."""

    def __init__(
        self,
        hass: HomeAssistant,
        hub: DuracellModbusHub,
        cloud: DuracellDataUpdateCoordinator,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="Duracell hybrid live",
            update_interval=None,
        )
        self.hub = hub
        self.cloud = cloud
        self._remove_local = None
        self._remove_cloud = None

    def _merged(self) -> dict[str, Any]:
        """Combine the latest snapshots. A missing Modbus poll is an empty dict."""

        live = getattr(self.hub, "live", None)
        local = getattr(live, "data", None)
        cloud = getattr(self.cloud, "data", None)
        return merge_hybrid_live(local, cloud)

    def merge(self) -> None:
        """Publish the current combination of the two sources."""

        self.async_set_updated_data(self._merged())

    def attach(self) -> None:
        """Refresh the merged snapshot whenever either source updates."""

        self.merge()
        self._remove_local = self.hub.live.async_add_listener(self.merge)
        self._remove_cloud = self.cloud.async_add_listener(self.merge)

    async def _async_update_data(self) -> dict[str, Any]:
        await self.hub.async_request_refresh()
        await self.cloud.async_request_refresh()
        return self._merged()

    async def async_shutdown(self) -> None:
        if self._remove_local is not None:
            self._remove_local()
            self._remove_local = None
        if self._remove_cloud is not None:
            self._remove_cloud()
            self._remove_cloud = None
        await super().async_shutdown()
