from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DuracellApiClient
from .const import (
    CONF_CLOUD_READ_ONLY,
    CONF_CONNECTION,
    CONF_GOODS_ID,
    CONF_MEMBER_AUTO_ID,
    CONF_MEMBER_ID,
    CONF_PASSWORD,
    CONF_UNIT_ID,
    CONNECTION_CLOUD,
    CONNECTION_HYBRID,
    CONNECTION_LOCAL,
    DEFAULT_MODBUS_UNIT,
    DOMAIN,
    cloud_read_only_enabled,
)
from .modbus_client import DuracellModbusClient, endpoint_from_config
from .modbus_coordinator import DuracellModbusHub
from .coordinator import DuracellDataUpdateCoordinator
from .diagnostics_coordinator import DuracellDiagnosticsCoordinator
from .history_coordinator import DuracellHistoryCoordinator
from .hybrid_coordinator import DuracellHybridLiveCoordinator
from .http import async_register_http_views
from .monthly_coordinator import DuracellMonthlyCoordinator
from .store import DuracellDataStore
from .services import async_setup_services
from .schedule_coordinator import DuracellScheduleCoordinator
from .realtime_coordinator import DuracellRealtimeCoordinator
from .yearly_coordinator import DuracellYearlyCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Duracell Energy Generation from a config entry."""

    connection = entry.data.get(CONF_CONNECTION, CONNECTION_CLOUD)
    if connection == CONNECTION_LOCAL:
        return await _async_setup_local_entry(hass, entry)
    if connection == CONNECTION_HYBRID:
        return await _async_setup_hybrid_entry(hass, entry)
    return await _async_setup_cloud_entry(hass, entry)


async def _async_setup_local_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up an inverter that is read over Modbus TCP."""

    host, port = endpoint_from_config(entry.data)
    client = DuracellModbusClient(
        host=host,
        port=port,
        unit_id=int(entry.data.get(CONF_UNIT_ID, DEFAULT_MODBUS_UNIT)),
    )
    hub = DuracellModbusHub(hass, client)
    await hub.async_config_entry_first_refresh()
    # HA only keeps scheduling a coordinator while it has listeners. Sensors
    # subscribe to the passive slices, so hold one listener for the hub itself.
    entry.async_on_unload(hub.async_add_listener(lambda: None))

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "connection": CONNECTION_LOCAL,
        "modbus": client,
        "hub": hub,
        "live": hub.live,
        "schedule": hub.schedule,
        "diagnostics": hub.diagnostics,
        "realtime": hub.realtime,
        "history": None,
        "monthly": None,
        "yearly": None,
    }

    await async_register_http_views(hass)
    await async_setup_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _build_cloud_runtime(hass: HomeAssistant, entry: ConfigEntry):
    """Create the cloud client, store, and coordinators."""

    session = async_get_clientsession(hass)
    api = DuracellApiClient(
        session=session,
        member_id=entry.data[CONF_MEMBER_ID],
        password=entry.data[CONF_PASSWORD],
        goods_id=entry.data[CONF_GOODS_ID],
        member_auto_id=entry.data[CONF_MEMBER_AUTO_ID],
    )
    store = DuracellDataStore(hass, entry.entry_id)
    return {
        "api": api,
        "store": store,
        "cloud_live": DuracellDataUpdateCoordinator(hass, api),
        "history": DuracellHistoryCoordinator(hass, api, store),
        "monthly": DuracellMonthlyCoordinator(hass, api, store),
        "schedule": DuracellScheduleCoordinator(hass, api),
        "diagnostics": DuracellDiagnosticsCoordinator(hass, api),
        "realtime": DuracellRealtimeCoordinator(hass, api),
        "yearly": DuracellYearlyCoordinator(hass, api),
    }


async def _async_setup_hybrid_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Read the inverter over Modbus and fill the remaining data from the cloud."""

    cloud = _build_cloud_runtime(hass, entry)
    host, port = endpoint_from_config(entry.data)
    client = DuracellModbusClient(
        host=host,
        port=port,
        unit_id=int(entry.data.get(CONF_UNIT_ID, DEFAULT_MODBUS_UNIT)),
    )
    hub = DuracellModbusHub(hass, client)
    hybrid_live = DuracellHybridLiveCoordinator(hass, hub, cloud["cloud_live"])

    # Do not use async_config_entry_first_refresh here. A down dongle would
    # raise ConfigEntryNotReady and block the cloud entities. async_refresh
    # records the failure and the 30 s interval keeps retrying.
    await hub.async_refresh()
    # HA only keeps scheduling a coordinator while it has listeners. Hybrid
    # sensors subscribe to hybrid_live, so hold one listener for the hub itself.
    entry.async_on_unload(hub.async_add_listener(lambda: None))
    await cloud["cloud_live"].async_config_entry_first_refresh()
    await cloud["history"].async_config_entry_first_refresh()
    await cloud["monthly"].async_config_entry_first_refresh()
    await cloud["diagnostics"].async_config_entry_first_refresh()
    await cloud["realtime"].async_config_entry_first_refresh()
    await cloud["yearly"].async_config_entry_first_refresh()
    hybrid_live.attach()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "connection": CONNECTION_HYBRID,
        CONF_CLOUD_READ_ONLY: cloud_read_only_enabled(entry.data, entry.options),
        "api": cloud["api"],
        "store": cloud["store"],
        "modbus": client,
        "hub": hub,
        "hybrid_live": hybrid_live,
        "live": hybrid_live,
        "history": cloud["history"],
        "monthly": cloud["monthly"],
        "schedule": hub.schedule,
        "diagnostics": cloud["diagnostics"],
        "realtime": cloud["realtime"],
        "yearly": cloud["yearly"],
    }

    await async_register_http_views(hass)
    await async_setup_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_setup_cloud_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up an inverter that is read from the Duracell cloud."""

    cloud = _build_cloud_runtime(hass, entry)
    await cloud["cloud_live"].async_config_entry_first_refresh()
    await cloud["history"].async_config_entry_first_refresh()
    await cloud["monthly"].async_config_entry_first_refresh()
    await cloud["schedule"].async_config_entry_first_refresh()
    await cloud["diagnostics"].async_config_entry_first_refresh()
    await cloud["realtime"].async_config_entry_first_refresh()
    await cloud["yearly"].async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "connection": CONNECTION_CLOUD,
        "api": cloud["api"],
        "store": cloud["store"],
        "live": cloud["cloud_live"],
        "history": cloud["history"],
        "monthly": cloud["monthly"],
        "schedule": cloud["schedule"],
        "diagnostics": cloud["diagnostics"],
        "realtime": cloud["realtime"],
        "yearly": cloud["yearly"],
    }

    await async_register_http_views(hass)
    await async_setup_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload Duracell Energy Generation config entry."""

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        entry_data = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None) or {}
        hybrid_live = entry_data.get("hybrid_live")
        if hybrid_live is not None:
            await hybrid_live.async_shutdown()
        hub = entry_data.get("hub")
        if hub is not None:
            await hub.async_shutdown()

    return unload_ok