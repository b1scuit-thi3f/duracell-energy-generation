from __future__ import annotations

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
MODBUS_WRITE_RETRY_SECONDS = 2
MODBUS_POST_WRITE_DELAY_SECONDS = 1.5

BASE_API_ROOT = (
    "https://monitoring.duracellenergy.com/dist/server/api/CodeIgniter/index.php"
)

INVERTER_API_PATH = "Senergytec/web/v2/Inverterapi"
IOT_API_PATH = "Aliyuniotapi/iot"

SIGN_ONE = "05469137076236813460585715952089"
SIGN_TWO = "5161557162012237"
