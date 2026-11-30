from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DOMAIN = "duracell_energy_generation"

CONF_MEMBER_ID = "member_id"
CONF_PASSWORD = "password"
CONF_MEMBER_AUTO_ID = "member_auto_id"

CONF_GOODS_ID = "goods_id"
CONF_INVERTER_NAME = "inverter_name"
CONF_INVERTER_AUTO_ID = "inverter_auto_id"

CONF_CONNECTION = "connection"
CONNECTION_CLOUD = "cloud"
CONNECTION_LOCAL = "local"
CONNECTION_HYBRID = "hybrid"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_UNIT_ID = "unit_id"
CONF_PROXY_HOST = "proxy_host"
CONF_PROXY_PORT = "proxy_port"

# Hybrid only. Missing from both entry data and options means read-only.
CONF_CLOUD_READ_ONLY = "cloud_read_only"

DEFAULT_SCAN_INTERVAL_SECONDS = 60
LOCAL_SCAN_INTERVAL_SECONDS = 30
DEFAULT_MODBUS_PORT = 502
DEFAULT_MODBUS_UNIT = 1
DEFAULT_MODBUS_TIMEOUT = 5

BASE_API_ROOT = (
    "https://monitoring.duracellenergy.com/dist/server/api/CodeIgniter/index.php"
)

INVERTER_API_PATH = "Senergytec/web/v2/Inverterapi"
IOT_API_PATH = "Aliyuniotapi/iot"

SIGN_ONE = "05469137076236813460585715952089"
SIGN_TWO = "5161557162012237"


def cloud_read_only_enabled(
    data: Mapping[str, Any] | None = None,
    options: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether hybrid mode must not write the Duracell cloud.

    Options override data when the key is present. A missing key means read-only.
    """

    for source in (options, data):
        if source is not None and CONF_CLOUD_READ_ONLY in source:
            return bool(source[CONF_CLOUD_READ_ONLY])
    return True


def should_write_schedule_to_cloud(
    connection: str | None,
    data: Mapping[str, Any] | None = None,
    options: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether a schedule update may call the cloud shadow API.

    Cloud-only entries always write the portal, because it is their only path.
    Local entries never do. Hybrid writes it only when cloud read-only is off.
    """

    if connection == CONNECTION_HYBRID:
        return not cloud_read_only_enabled(data, options)
    return connection != CONNECTION_LOCAL