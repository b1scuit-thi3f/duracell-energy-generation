"""Whether a schedule update may write the Duracell cloud."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .const import CONF_CLOUD_READ_ONLY, CONNECTION_HYBRID, CONNECTION_LOCAL


def cloud_read_only_enabled(
    data: Mapping[str, Any] | None = None,
    options: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether hybrid mode must not write the Duracell cloud."""

    for source in (options, data):
        if source is not None and CONF_CLOUD_READ_ONLY in source:
            return bool(source[CONF_CLOUD_READ_ONLY])
    return True


def should_write_schedule_to_cloud(
    connection: str | None,
    data: Mapping[str, Any] | None = None,
    options: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether a schedule update may call the cloud."""

    if connection == CONNECTION_HYBRID:
        return not cloud_read_only_enabled(data, options)
    return connection != CONNECTION_LOCAL
