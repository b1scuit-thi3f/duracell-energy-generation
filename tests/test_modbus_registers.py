"""Scale checks for the local Modbus map.

The fixture is a trimmed snapshot from a live Dura-i dongle. Grid power,
voltage, and current are kept together so voltage times current can confirm
the 0.1 W scale.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load(name: str):
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "duracell_energy_generation"
        / f"{name}.py"
    )
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


registers = _load("modbus_registers")
schedule = _load("schedule")


def _pack_ascii(text: str, count: int) -> dict[int, int]:
    padded = text.encode("ascii")[: count * 2].ljust(count * 2, b"\x00")
    packed: dict[int, int] = {}
    for index in range(count):
        packed[index] = (padded[index * 2] << 8) | padded[index * 2 + 1]
    return packed


class ModbusRegisterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = {
            0x1001: 2486,
            0x1002: 480,
            0x1003: 0,
            0x1004: 10570,
            0x1005: 4991,
            0x1010: 1427,
            0x1011: 47,
            0x1012: 0,
            0x1013: 671,
            0x1014: 4099,
            0x1015: 242,
            0x1016: 0,
            0x1017: 9768,
            0x101C: 35,
            0x101D: 3,
            0x1021: 0,
            0x1022: 10444,
            0x1027: 0,
            0x1028: 3210,
            0x1300: 0,
            0x1301: 6710,
            0x1306: 15,
            0x1307: 27058,
            0x1308: 5,
            0x1309: 25342,
            0x130A: 0,
            0x130B: 17110,
            0x1310: 23,
            0x1311: 9883,
            0x131A: 2447,
            0x131D: 0,
            0x131E: 274,
            0x1332: 0,
            0x1333: 2459,
            0x1334: 0,
            0x1335: 91,
            0x1336: 0,
            0x1337: 2612,
            0x1A18: 0x0419,
            0x2000: 12,
            0x2001: 0,
            0x2006: 513,
            0x2007: 0,
            0x2008: 0,
            0x2009: 0,
            0x200A: 0,
            0x200B: 0,
            0x200C: 135,
            0x200D: 12,
            0x200E: 1521,
            0x200F: 0,
            0x2010: 13,
            0x2011: 10,
            0x2012: 45244,
            0x2013: 4,
            0x2033: 10000,
            0x2035: 21000,
            0x2100: 0,
            0x214C: 1,
            0x2169: 6000,
            0x216A: 100,
        }
        self.raw.update({0x1A00 + offset: value for offset, value in _pack_ascii("PD-DH1P-6K-G1", 8).items()})
        self.raw.update({0x1A10 + offset: value for offset, value in _pack_ascii("2442-20590803PH", 8).items()})

    def test_identity_and_protocol(self) -> None:
        identity = registers.identity_from_registers(self.raw)
        self.assertEqual(identity["model"], "PD-DH1P-6K-G1")
        self.assertEqual(identity["serial"], "2442-20590803PH")
        self.assertEqual(identity["protocol_version"], "V4.19")
        self.assertEqual(registers.protocol_version({0x1A18: 0x1234}), "V12.34")

    def test_power_scale_matches_voltage_times_current(self) -> None:
        live = registers.build_live(self.raw)
        self.assertEqual(live["gridVac"], 244.7)
        self.assertEqual(live["gridCurrpac"], 671.0)
        self.assertEqual(live["grid_current_a"], 2.74)
        expected_w = round(244.7 * 2.74, 1)
        self.assertAlmostEqual(live["gridCurrpac"], expected_w, delta=1.0)
        self.assertEqual(live["loadCurrpac"], 1711.0)
        self.assertEqual(live["pv1_power"], 67.1)
        self.assertEqual(live["pv2_power"], 976.8)
        self.assertEqual(live["TotalDCpower"], 1043.9)
        self.assertEqual(live["inverter_ac_power"], 1057.0)
        self.assertEqual(live["SOC"], 12.0)
        self.assertEqual(live["volt"], 51.3)
        self.assertEqual(live["inverter_state"], "on-grid")
        self.assertEqual(live["work_mode"], "self-use")
        self.assertTrue(live["time_control_enabled"])
        self.assertEqual(live["EToday"], 3.21)
        self.assertEqual(live["ETotal"], 10444.0)
        self.assertEqual(live["EFTotal"], 10100.98)
        self.assertEqual(live["grid_import_today_kwh"], 24.59)
        self.assertEqual(live["battery_charge_today_kwh"], 1.35)
        self.assertEqual(live["charge_current_limit_a"], 100.0)

    def test_battery_charge_is_negative_power(self) -> None:
        raw = dict(self.raw)
        raw[0x2009] = 0xFFFF
        raw[0x200A] = 0xFC18  # -1000 -> -100.0 W at 0.1 W
        live = registers.build_live(raw)
        self.assertEqual(live["battery_power_w"], -100.0)
        self.assertEqual(live["toPbat"], 100.0)
        self.assertEqual(live["fromPbat"], 0.0)

    def test_shadow_keys_match_the_cloud_parser(self) -> None:
        shadow = registers.registers_to_shadow(self.raw)
        self.assertEqual(shadow["1A18"], 0x0419)
        self.assertEqual(shadow["2169"], 6000)
        self.assertEqual(shadow["2000"], 12)
        self.assertNotIn("0x2169", shadow)

    def test_schedule_parser_reads_local_shadow(self) -> None:
        parsed = schedule.parse_device_shadow(registers.registers_to_shadow(self.raw))
        slot = parsed["schedules"][0]
        self.assertEqual(slot["charge"]["power_w"], 6000)
        self.assertEqual(slot["charge"]["end_soc_percent"], 100)
        self.assertEqual(parsed["mode_register"], 0x0419)

    def test_missing_register_is_unknown(self) -> None:
        live = registers.build_live({})
        self.assertIsNone(live["SOC"])
        self.assertIsNone(live["TotalDCpower"])
        self.assertIsNone(live["gridCurrpac"])


if __name__ == "__main__":
    unittest.main()
