"""Combine a local Modbus snapshot with the few cloud-only fields."""

from __future__ import annotations

from typing import Any

# The portal provides these. The published Modbus map does not.
CLOUD_LIVE_FIELDS = ("SOH", "WifiStrength")


def modbus_snapshot_present(local: dict[str, Any] | None) -> bool:
    """Return whether a Modbus live poll has published any measurements."""

    return isinstance(local, dict) and bool(local)


def merge_hybrid_live(local: dict[str, Any] | None, cloud: dict[str, Any] | None) -> dict[str, Any]:
    """Prefer Modbus measurements and fill health and Wi-Fi from the cloud.

    A missing or empty Modbus snapshot contributes nothing. Cloud health and
    Wi-Fi are still copied, and no other cloud measurement is filled in.
    """

    merged = dict(local) if isinstance(local, dict) else {}
    cloud_data = cloud if isinstance(cloud, dict) else {}
    for key in CLOUD_LIVE_FIELDS:
        value = cloud_data.get(key)
        if value not in (None, ""):
            merged[key] = value
    return merged
