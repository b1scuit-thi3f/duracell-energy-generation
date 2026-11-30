"""Whether a schedule update is allowed to write the Duracell cloud."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load():
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "duracell_energy_generation"
        / "const.py"
    )
    spec = importlib.util.spec_from_file_location("duracell_const", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


const = _load()


class CloudReadOnlyTests(unittest.TestCase):
    def test_missing_key_is_read_only_in_hybrid(self) -> None:
        self.assertTrue(const.cloud_read_only_enabled({}))
        self.assertTrue(const.cloud_read_only_enabled(None, None))
        self.assertFalse(
            const.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, {})
        )
        self.assertFalse(
            const.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, None)
        )

    def test_hybrid_writes_cloud_only_when_read_only_is_off(self) -> None:
        data = {const.CONF_CLOUD_READ_ONLY: False}
        self.assertFalse(const.cloud_read_only_enabled(data))
        self.assertTrue(
            const.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, data)
        )
        locked = {const.CONF_CLOUD_READ_ONLY: True}
        self.assertFalse(
            const.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, locked)
        )

    def test_options_override_entry_data(self) -> None:
        data = {const.CONF_CLOUD_READ_ONLY: True}
        options = {const.CONF_CLOUD_READ_ONLY: False}
        self.assertTrue(
            const.should_write_schedule_to_cloud(
                const.CONNECTION_HYBRID, data, options
            )
        )

    def test_cloud_only_still_writes_and_local_never_does(self) -> None:
        locked = {const.CONF_CLOUD_READ_ONLY: True}
        self.assertTrue(
            const.should_write_schedule_to_cloud(const.CONNECTION_CLOUD, locked)
        )
        self.assertTrue(const.should_write_schedule_to_cloud(const.CONNECTION_CLOUD, {}))
        self.assertFalse(
            const.should_write_schedule_to_cloud(
                const.CONNECTION_LOCAL, {const.CONF_CLOUD_READ_ONLY: False}
            )
        )


if __name__ == "__main__":
    unittest.main()
