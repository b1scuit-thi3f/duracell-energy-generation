"""Combine a local Modbus snapshot with the few cloud-only fields."""

from __future__ import annotations

from typing import Any

# The portal provides these. The published Modbus map does not.
CLOUD_LIVE_FIELDS = ("SOH", "WifiStrength")


def merge_hybrid_live(local: dict[str, Any] | None, cloud: dict[str, Any] | None) -> dict[str, Any]:
    """Prefer Modbus measurements and fill health and Wi-Fi from the cloud."""

    merged = dict(local or {})
    cloud_data = cloud or {}
    for key in CLOUD_LIVE_FIELDS:
        value = cloud_data.get(key)
        if value not in (None, ""):
            merged[key] = value
    return merged
