"""Cloud fields that fill gaps in a Modbus live snapshot."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "duracell_energy_generation"
        / "hybrid.py"
    )
    spec = importlib.util.spec_from_file_location("hybrid", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


hybrid = _load()


class HybridLiveTests(unittest.TestCase):
    def test_modbus_measurements_stay_and_cloud_fills_gaps(self) -> None:
        merged = hybrid.merge_hybrid_live(
            {"SOC": 16, "modelName": "PD-DH1P-6K-G1"},
            {"SOC": 10, "SOH": 95, "WifiStrength": 70, "TotalDCpower": 1},
        )
        self.assertEqual(merged["SOC"], 16)
        self.assertEqual(merged["SOH"], 95)
        self.assertEqual(merged["WifiStrength"], 70)
        self.assertNotIn("TotalDCpower", merged)

    def test_empty_cloud_fields_do_not_erase_a_previous_value(self) -> None:
        merged = hybrid.merge_hybrid_live(
            {"SOH": 95, "WifiStrength": 70},
            {"SOH": None, "WifiStrength": ""},
        )
        self.assertEqual(merged["SOH"], 95)
        self.assertEqual(merged["WifiStrength"], 70)

    def test_missing_modbus_snapshot_keeps_cloud_fields_only(self) -> None:
        for local in (None, {}, "down"):
            merged = hybrid.merge_hybrid_live(
                local,
                {"SOH": 95, "WifiStrength": 70, "SOC": 10, "TotalDCpower": 1},
            )
            self.assertEqual(merged, {"SOH": 95, "WifiStrength": 70})
            self.assertFalse(hybrid.modbus_snapshot_present(local if isinstance(local, dict) else None))

    def test_empty_cloud_snapshot_does_not_raise(self) -> None:
        self.assertEqual(hybrid.merge_hybrid_live(None, None), {})
        self.assertTrue(hybrid.modbus_snapshot_present({"SOC": 0}))


if __name__ == "__main__":
    unittest.main()
