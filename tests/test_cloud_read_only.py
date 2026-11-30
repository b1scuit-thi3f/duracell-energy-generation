"""Hybrid schedule updates skip the Duracell cloud unless read-only is off."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_COMPONENT = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "duracell_energy_generation"
)
_PACKAGE = "duracell_cloud_read_only_under_test"


def _load(name: str):
    package = sys.modules.get(_PACKAGE)
    if package is None:
        package = types.ModuleType(_PACKAGE)
        package.__path__ = [str(_COMPONENT)]
        sys.modules[_PACKAGE] = package
    qualified = f"{_PACKAGE}.{name}"
    spec = importlib.util.spec_from_file_location(qualified, _COMPONENT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


const = _load("const")
policy = _load("cloud_read_only")


class CloudReadOnlyTests(unittest.TestCase):
    def test_hybrid_skips_cloud_schedule_write_by_default(self) -> None:
        self.assertFalse(
            policy.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, {})
        )
        self.assertFalse(
            policy.should_write_schedule_to_cloud(const.CONNECTION_HYBRID, None)
        )
        self.assertFalse(
            policy.should_write_schedule_to_cloud(
                const.CONNECTION_HYBRID,
                {const.CONF_CLOUD_READ_ONLY: True},
            )
        )
        self.assertTrue(
            policy.should_write_schedule_to_cloud(
                const.CONNECTION_HYBRID,
                {const.CONF_CLOUD_READ_ONLY: False},
            )
        )


if __name__ == "__main__":
    unittest.main()
