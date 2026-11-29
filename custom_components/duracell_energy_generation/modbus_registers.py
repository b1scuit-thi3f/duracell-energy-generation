"""Holding-register map for a Duracell / Senergy Dura-i inverter.

Scales were checked against a live Modbus TCP dongle (protocol V4.19,
model PD-DH1P-6K-G1). Voltage times current matches power only when the
power registers are taken as 0.1 W, including grid power at 0x1300 and
house load at 0x130A. Words of a 32-bit value are big-endian: the high
word is at the lower address.

0x1000 itself is an illegal address on the dongle, so the PV block starts
at 0x1001. PV voltage and current are 16-bit; the power that follows is
32-bit.
"""

from __future__ import annotations

from typing import Any

# (start address, count). Each count was read successfully from a dongle.
READ_BLOCKS: tuple[tuple[int, int], ...] = (
    (0x1001, 47),
    (0x1300, 96),
    (0x1A00, 32),
    (0x2000, 54),
    (0x2100, 32),
    (0x2140, 32),
    (0x2160, 32),
)

INVERTER_STATES = {
    0: "init",
    1: "standby",
    3: "on-grid",
    4: "off-grid",
    5: "fault",
    9: "shutdown",
}

WORK_MODES = {
    0: "self-use",
    1: "feed-in priority",
    2: "time-based control",
    3: "back-up",
    4: "battery discharge",
}


def _round(value: float, digits: int = 3) -> float:
    return round(value, digits)


def _u16(raw: dict[int, int], address: int, scale: float = 1.0) -> float | None:
    value = raw.get(address)
    if value is None:
        return None
    return _round(value * scale)


def _u32(raw: dict[int, int], address: int, scale: float = 1.0) -> float | None:
    high = raw.get(address)
    low = raw.get(address + 1)
    if high is None or low is None:
        return None
    return _round((((high & 0xFFFF) << 16) | (low & 0xFFFF)) * scale)


def _s32(raw: dict[int, int], address: int, scale: float = 1.0) -> float | None:
    high = raw.get(address)
    low = raw.get(address + 1)
    if high is None or low is None:
        return None
    value = ((high & 0xFFFF) << 16) | (low & 0xFFFF)
    if value & 0x80000000:
        value -= 0x100000000
    return _round(value * scale)


def _ascii(raw: dict[int, int], address: int, count: int) -> str | None:
    chars: list[str] = []
    for offset in range(count):
        value = raw.get(address + offset)
        if value is None:
            break
        chars.append(chr((value >> 8) & 0xFF))
        chars.append(chr(value & 0xFF))
    text = "".join(chars).replace("\x00", " ").strip()
    return text or None


def _label(table: dict[int, str], code: int | None) -> str | None:
    if code is None:
        return None
    return table.get(code, f"unknown ({code})")


def protocol_version(raw: dict[int, int]) -> str | None:
    """Return 0x0419 as V4.19."""

    value = raw.get(0x1A18)
    if value is None:
        return None
    # 0x0419 is V4.19. Both halves are hex digits, not a decimal byte.
    return f"V{value >> 8:X}.{value & 0xFF:02X}"


def identity_from_registers(raw: dict[int, int]) -> dict[str, Any]:
    """Model, serial, and protocol version."""

    return {
        "model": _ascii(raw, 0x1A00, 8),
        "serial": _ascii(raw, 0x1A10, 8),
        "protocol_version": protocol_version(raw),
        "protocol_code": raw.get(0x1A18),
    }


def registers_to_shadow(raw: dict[int, int]) -> dict[str, int]:
    """Map addresses to the hex keys used by the cloud schedule parser."""

    return {f"{address:04X}": value for address, value in raw.items()}


def _split_battery_power(battery_w: float | None) -> tuple[float | None, float | None]:
    """Cloud sensors split signed battery power into charge and discharge."""

    if battery_w is None:
        return None, None
    if battery_w < 0:
        return _round(abs(battery_w)), 0.0
    return 0.0, _round(battery_w)


def build_live(raw: dict[int, int]) -> dict[str, Any]:
    """Build the cloud sensor dict, plus local-only measurements."""

    identity = identity_from_registers(raw)
    pv1_power = _u32(raw, 0x1012, 0.1)
    pv2_power = _u32(raw, 0x1016, 0.1)
    if pv1_power is None and pv2_power is None:
        solar_power = None
    else:
        solar_power = _round((pv1_power or 0.0) + (pv2_power or 0.0))

    battery_w = _s32(raw, 0x2009, 0.1)
    charge_w, discharge_w = _split_battery_power(battery_w)
    inverter_state = raw.get(0x101D)
    work_mode = raw.get(0x2100)

    return {
        "modelName": identity["model"],
        "serial": identity["serial"],
        "protocol_version": identity["protocol_version"],
        "TotalDCpower": solar_power,
        "SOC": _u16(raw, 0x2000),
        "toPbat": charge_w,
        "fromPbat": discharge_w,
        "battery_power_w": battery_w,
        "volt": _u16(raw, 0x2006, 0.1),
        "cur": _s32(raw, 0x2007, 0.01),
        "BMS_temp": _u16(raw, 0x2001),
        "EToday": _u32(raw, 0x1027, 0.001),
        "ETotal": _u32(raw, 0x1021, 1.0),
        "ETTotal": _u32(raw, 0x1308, 0.01),
        "EFTotal": _u32(raw, 0x1306, 0.01),
        "loadCurrpac": _s32(raw, 0x130A, 0.1),
        "ELDay": _u32(raw, 0x1336, 0.01),
        "ELTotal": _u32(raw, 0x1310, 0.01),
        "gridVac": _u16(raw, 0x131A, 0.1),
        "gridCurrpac": _s32(raw, 0x1300, 0.1),
        "grid_current_a": _s32(raw, 0x131D, 0.01),
        "pv1_voltage": _u16(raw, 0x1010, 0.1),
        "pv1_current": _u16(raw, 0x1011, 0.01),
        "pv1_power": pv1_power,
        "pv2_voltage": _u16(raw, 0x1014, 0.1),
        "pv2_current": _u16(raw, 0x1015, 0.01),
        "pv2_power": pv2_power,
        "inverter_ac_power": _s32(raw, 0x1003, 0.1),
        "inverter_ac_voltage": _u16(raw, 0x1001, 0.1),
        "inverter_ac_current": _u16(raw, 0x1002, 0.01),
        "inverter_frequency": _u16(raw, 0x1005, 0.01),
        "inverter_temperature": _u16(raw, 0x101C),
        "inverter_state": _label(INVERTER_STATES, inverter_state),
        "inverter_state_code": inverter_state,
        "work_mode": _label(WORK_MODES, work_mode),
        "work_mode_code": work_mode,
        "time_control_enabled": raw.get(0x214C) == 1,
        "grid_import_today_kwh": _u32(raw, 0x1332, 0.01),
        "grid_export_today_kwh": _u32(raw, 0x1334, 0.01),
        "battery_charge_today_kwh": _u32(raw, 0x200B, 0.01),
        "battery_charge_total_kwh": _u32(raw, 0x200D, 0.01),
        "battery_discharge_today_kwh": _u32(raw, 0x200F, 0.01),
        "battery_discharge_total_kwh": _u32(raw, 0x2011, 0.01),
        "charge_current_limit_a": _u16(raw, 0x2033, 0.01),
        "discharge_current_limit_a": _u16(raw, 0x2035, 0.01),
    }


def build_diagnostics(raw: dict[int, int], live: dict[str, Any]) -> dict[str, Any]:
    """Shape local faults and identity like the cloud diagnostics coordinator."""

    faults = []
    for address in (0x101E, 0x2013):
        if address == 0x101E:
            value = _u32(raw, address, 1.0)
        else:
            value = _u16(raw, address, 1.0)
        if value:
            faults.append({"register": f"0x{address:04X}", "value": value})

    return {
        "errors": {
            "total_error_num": len(faults),
            "infoerror": faults,
        },
        "member": {},
        "inverter": {
            "GoodsID": live.get("serial"),
            "ModelName": live.get("modelName"),
            "Light": "online",
            "CurrPac": live.get("inverter_ac_power"),
            "EToday": live.get("EToday"),
            "ETotal": live.get("ETotal"),
        },
    }


def build_realtime(live: dict[str, Any]) -> dict[str, Any]:
    """Shape the online sensor from a successful local poll."""

    return {
        "online": "online",
        "Mode": live.get("work_mode"),
        "status": live.get("inverter_state"),
    }
