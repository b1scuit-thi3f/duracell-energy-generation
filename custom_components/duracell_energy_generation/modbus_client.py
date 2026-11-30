"""Short-lived Modbus TCP client for the inverter dongle.

The dongle usually accepts one TCP connection. Each call connects, does
its reads or writes, and closes before returning.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any

from pymodbus.client import AsyncModbusTcpClient

from .const import MODBUS_WRITE_RETRY_SECONDS

_LOGGER = logging.getLogger(__name__)


class DuracellModbusError(Exception):
    """Modbus connection or register error."""


def endpoint_from_config(data: dict[str, Any]) -> tuple[str, int]:
    """Return the host and port to open, preferring a proxy when set."""

    proxy_host = str(data.get("proxy_host") or "").strip()
    if proxy_host:
        port = data.get("proxy_port") or data.get("port") or 502
        return proxy_host, int(port)
    return str(data["host"]).strip(), int(data.get("port") or 502)


class DuracellModbusClient:
    """Async Modbus TCP client that does not hold the dongle open."""

    def __init__(
        self,
        host: str,
        port: int = 502,
        unit_id: int = 1,
        timeout: float = 5,
    ) -> None:
        self.host = host
        self.port = port
        self.unit_id = unit_id
        self.timeout = timeout

    def _unit_kwargs(self, method: Any) -> dict[str, int]:
        parameters = inspect.signature(method).parameters
        if "device_id" in parameters:
            return {"device_id": self.unit_id}
        if "slave" in parameters:
            return {"slave": self.unit_id}
        return {}

    async def _session(self) -> AsyncModbusTcpClient:
        client = AsyncModbusTcpClient(
            self.host,
            port=self.port,
            timeout=self.timeout,
        )
        if not await client.connect():
            raise DuracellModbusError(
                f"Could not connect to Modbus TCP {self.host}:{self.port}"
            )
        return client

    async def _close(self, client: AsyncModbusTcpClient) -> None:
        close = client.close()
        if inspect.isawaitable(close):
            await close

    async def async_read_blocks(
        self,
        blocks: tuple[tuple[int, int], ...] | list[tuple[int, int]],
    ) -> dict[int, int]:
        """Read holding-register blocks. A bad block is skipped."""

        last_error: Exception | None = None
        for attempt in (1, 2):
            try:
                registers = await self._read_once(blocks)
            except DuracellModbusError as err:
                last_error = err
                _LOGGER.debug(
                    "Modbus read attempt %s failed for %s:%s: %s",
                    attempt,
                    self.host,
                    self.port,
                    err,
                )
                continue
            if registers:
                return registers
            last_error = DuracellModbusError(
                f"No holding registers returned by {self.host}:{self.port}"
            )
        raise DuracellModbusError(str(last_error or "Modbus read failed"))

    async def _read_once(
        self,
        blocks: tuple[tuple[int, int], ...] | list[tuple[int, int]],
    ) -> dict[int, int]:
        client = await self._session()
        registers: dict[int, int] = {}
        try:
            for address, count in blocks:
                cursor = address
                remaining = count
                while remaining > 0:
                    size = min(remaining, 100)
                    try:
                        result = await client.read_holding_registers(
                            cursor,
                            count=size,
                            **self._unit_kwargs(client.read_holding_registers),
                        )
                    except Exception as err:
                        raise DuracellModbusError(
                            f"Read failed at 0x{cursor:04X}: {err}"
                        ) from err
                    if result.isError():
                        _LOGGER.warning(
                            "Skipping Modbus block 0x%04X (%s registers): %s",
                            cursor,
                            size,
                            result,
                        )
                        break
                    values = list(result.registers)
                    for offset, value in enumerate(values):
                        registers[cursor + offset] = int(value)
                    step = len(values) or size
                    remaining -= step
                    cursor += step
                    if len(values) < size:
                        break
        finally:
            await self._close(client)
        return registers

    async def async_write_registers(self, registers: dict[str, int]) -> None:
        """Write holding registers. Keys are hex addresses such as 2102."""

        if not registers:
            raise DuracellModbusError("No registers to write")

        for attempt in (1, 2):
            try:
                await self._write_once(registers)
                return
            except DuracellModbusError as err:
                _LOGGER.debug(
                    "Modbus write attempt %s failed for %s:%s: %s",
                    attempt,
                    self.host,
                    self.port,
                    err,
                )
                if attempt == 2:
                    raise
                await asyncio.sleep(MODBUS_WRITE_RETRY_SECONDS)

    async def _write_once(self, registers: dict[str, int]) -> None:
        client = await self._session()
        try:
            for key, value in registers.items():
                address = int(str(key), 16)
                payload = int(value) & 0xFFFF
                try:
                    result = await client.write_register(
                        address,
                        payload,
                        **self._unit_kwargs(client.write_register),
                    )
                except Exception as err:
                    raise DuracellModbusError(
                        f"Write failed for register {key}: {err}"
                    ) from err
                if result.isError():
                    raise DuracellModbusError(
                        f"Inverter rejected write to register {key}: {result}"
                    )
        finally:
            await self._close(client)
