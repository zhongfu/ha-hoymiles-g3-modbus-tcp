"""Tests for Number/Select entities forwarding writes to the coordinator."""

import asyncio
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "custom_components"))
_LIB = _ROOT.parent / "hoymiles-g3-modbus-tcp"
if _LIB.is_dir():
    sys.path.insert(0, str(_LIB))

from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.helpers.device_registry import DeviceInfo  # noqa: E402

from hoymiles_g3_modbus_tcp import WritesDisabledError  # noqa: E402

from custom_components.hoymiles_g3_modbus_tcp.mapper import ControlSpec  # noqa: E402
from custom_components.hoymiles_g3_modbus_tcp.number import (  # noqa: E402
    HoymilesConfigNumber,
)
from custom_components.hoymiles_g3_modbus_tcp.select import (  # noqa: E402
    HoymilesConfigSelect,
)

_DEVICE = DeviceInfo(identifiers={("d", "1")}, name="X")


class StubCoordinator:
    fast_failures = 0
    full_failures = 0

    def __init__(self, error=None):
        self.calls = []
        self.error = error

    async def async_write_setting(self, key, value):
        self.calls.append((key, value))
        if self.error is not None:
            raise self.error


def _spec(key, kind, options=None, writable=True):
    return ControlSpec(
        key=key,
        name="T",
        kind=kind,
        unit=None,
        precision=0,
        step=1.0,
        min_value=0.0,
        max_value=100.0,
        options=options,
        enabled_default=True,
        writable=writable,
    )


def _number(coordinator, spec):
    return HoymilesConfigNumber(coordinator, spec, _DEVICE, "u1")


def _select(coordinator, spec):
    return HoymilesConfigSelect(coordinator, spec, _DEVICE, "u2")


class TestControlWrites(unittest.TestCase):
    def test_number_forwards_value(self):
        coord = StubCoordinator()
        entity = _number(coord, _spec("max_soc", "number"))
        asyncio.run(entity.async_set_native_value(80))
        self.assertEqual(coord.calls, [("max_soc", 80)])

    def test_select_forwards_label(self):
        coord = StubCoordinator()
        entity = _select(
            coord, _spec("ems_mode", "select", options=("Self-use", "Grid charge"))
        )
        asyncio.run(entity.async_select_option("Grid charge"))
        self.assertEqual(coord.calls, [("ems_mode", "Grid charge")])

    def test_read_only_control_rejects_without_writing(self):
        coord = StubCoordinator()
        entity = _number(coord, _spec("pv_island_mode", "number", writable=False))
        with self.assertRaises(HomeAssistantError) as ctx:
            asyncio.run(entity.async_set_native_value(1))
        self.assertEqual(ctx.exception.translation_key, "not_writable")
        self.assertEqual(coord.calls, [])

    def test_writes_disabled_error_is_translated(self):
        coord = StubCoordinator(error=WritesDisabledError("off"))
        entity = _number(coord, _spec("max_soc", "number"))
        with self.assertRaises(HomeAssistantError) as ctx:
            asyncio.run(entity.async_set_native_value(80))
        self.assertEqual(ctx.exception.translation_key, "writes_disabled")

    def test_write_failure_is_translated(self):
        coord = StubCoordinator(error=RuntimeError("boom"))
        entity = _select(coord, _spec("ems_mode", "select", options=("Self-use",)))
        with self.assertRaises(HomeAssistantError) as ctx:
            asyncio.run(entity.async_select_option("Self-use"))
        self.assertEqual(ctx.exception.translation_key, "write_failed")
        self.assertEqual(
            ctx.exception.translation_placeholders["error"], "boom"
        )


if __name__ == "__main__":
    unittest.main()
