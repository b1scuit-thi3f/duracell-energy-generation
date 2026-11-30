# Duracell Energy Generation

Home Assistant custom integration for Duracell Energy monitoring systems.

When you add the integration, choose one connection:

## Duracell cloud

Sign in with your Duracell Energy account and pick the inverter. Home Assistant then polls the Duracell portal.

- Live inverter, battery, grid, and load sensors
- Real-time flow and availability data
- Daily, monthly, and yearly energy statistics
- Current inverter fault monitoring
- Schedule reading and updates
- Authenticated HTTP endpoints for stored chart data

## Local Modbus TCP

Connect to the inverter or its WiFi dongle on your LAN. This setup does not use a Duracell account.

- The same live and schedule sensors as the cloud path
- Extra PV, grid, and battery detail read from the inverter
- Schedule updates written to the same registers the cloud path uses

Daily and monthly chart sensors, income, year totals, and the stored-chart HTTP endpoints are part of the cloud setup.

## Cloud and local

Choose **Cloud and local** to use both on one entry. Enter the inverter address and the Duracell account, then pick the inverter.

Modbus supplies the live measurements, the extra PV and battery sensors, and the schedule read and write. The cloud supplies battery health, Wi-Fi strength, portal charts, income, and year totals.

Hybrid cloud is read-only by default, including entries created before this setting existed. A schedule change is written over Modbus and is not sent to the portal. To change the host, port, unit ID, connection, or that read-only setting, open the integration's menu and choose Reconfigure. If Modbus is down, the cloud entities still load and the Modbus sensors stay unavailable until the inverter answers.

Use one entry for an inverter. A second cloud or local entry for the same dongle will compete for its single Modbus connection.

## Local Modbus TCP setup

Enter the inverter or WiFi dongle address. The port is 502 and the unit ID is 1 unless you have changed them. To share the dongle with another Modbus client, run a Modbus TCP proxy and put that proxy in the proxy host and port fields. The integration then connects to the proxy instead of the dongle.

The dongle accepts one TCP connection. Each poll connects, reads the holding registers, and disconnects. The poll interval is 30 seconds. A second client that keeps its own socket open will make these reads fail until that socket closes.

Positive grid power is import. Positive battery power is discharge. The Duracell cloud can overwrite a schedule that was written over Modbus.

Register scales were checked on a Dura-i class dongle speaking protocol V4.19. Power registers, including grid power `0x1300` and house load `0x130A`, are 0.1 W. A 32-bit value is big-endian, high word first. `0x1000` is not a valid address on this dongle, so the PV block starts at `0x1001`.

## Installation

Install through HACS by adding
`b1scuit-thi3f/duracell-energy-generation` as a custom repository with category
**Integration**, or copy `custom_components/duracell_energy_generation` into
your Home Assistant `custom_components` directory.

Then restart Home Assistant and add **Duracell Energy Generation** from
Settings > Devices & services. The first step asks you to choose
**Duracell cloud**, **Local Modbus TCP**, or **Cloud and local**.

## Schedule control

The integration exposes the inverter's charge and discharge schedules as
diagnostic sensors and provides these services:

- `duracell_energy_generation.refresh_schedule` refreshes the current schedules.
- `duracell_energy_generation.set_schedule` updates a schedule's frequency,
  charge or discharge times, power, and battery state-of-charge limits.

For example:

```yaml
action: duracell_energy_generation.set_schedule
data:
  schedule: 1
  frequency: Everyday
  charge_start_time: "01:00:00"
  charge_end_time: "05:00:00"
  charge_power_w: 6000
  charge_end_soc_percent: 100
```

## Requirements

The integration installs `pycryptodomex` and `pymodbus` automatically from its manifest.

The integration requires Home Assistant 2026.9.1 or newer.

## Support

Report bugs and request features in the
[GitHub issue tracker](https://github.com/b1scuit-thi3f/duracell-energy-generation/issues).

## Disclaimer

This project is not affiliated with or endorsed by Duracell Energy.
