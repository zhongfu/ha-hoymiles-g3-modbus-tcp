"""Number platform: configuration registers (settings domain).

Each entity is a Number under EntityCategory.CONFIG, so HA groups it in the
Configuration section of the Inverter device. Writes are rejected unless the
register is in the library's vetted writable set and "Enable writes" is on.
"""

from homeassistant.components.number import NumberEntity
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from hoymiles_g3_modbus_tcp import WritesDisabledError

from .const import DOMAIN, MANUFACTURER, NAME, UNAVAILABLE_AFTER_FAILURES
from .mapper import FAST_KEYS, build_control_specs

UNIT_MAP = {
    "%": PERCENTAGE,
    "W": UnitOfPower.WATT,
    "kWh": UnitOfEnergy.KILO_WATT_HOUR,
}


class HoymilesConfigNumber(NumberEntity):
    """A settings register exposed as a Number control."""

    def __init__(self, coordinator, spec, device_info, entry_unique_id):
        self.coordinator = coordinator
        self._spec = spec
        self._attr_unique_id = f"{entry_unique_id}_{spec.key}"
        self._attr_name = spec.name
        self._attr_device_info = device_info
        self._attr_entity_category = EntityCategory.CONFIG
        self._attr_native_unit_of_measurement = UNIT_MAP.get(spec.unit)
        self._attr_native_min_value = spec.min_value
        self._attr_native_max_value = spec.max_value
        self._attr_native_step = spec.step
        self._attr_suggested_display_precision = spec.precision
        self._attr_should_poll = False
        self._last_ts = None  # last actual register-read epoch this entity has shown
        self._full_only = spec.key not in FAST_KEYS
        self._last_available = self.available

    async def async_added_to_hass(self):
        self.async_on_remove(
            self.coordinator.async_add_listener(self._handle_coordinator_update)
        )
        self._handle_coordinator_update()

    def _handle_coordinator_update(self):
        ts = self.coordinator.inverter.last_updated(self._spec.key)
        if ts is not None and ts != self._last_ts:
            self._last_ts = ts
            self._attr_native_value = self.coordinator.data.get(self._spec.key)
            self.async_write_ha_state()
        elif self.available != self._last_available:
            self.async_write_ha_state()
        self._last_available = self.available

    async def async_set_native_value(self, value):
        if not self._spec.writable:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_writable",
                translation_placeholders={"name": self._attr_name},
            )
        try:
            await self.coordinator.async_write_setting(self._spec.key, value)
        except WritesDisabledError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="writes_disabled"
            ) from err
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"name": self._attr_name, "error": str(err)},
            ) from err

    @property
    def available(self) -> bool:
        if self._full_only:
            return self.coordinator.full_failures < UNAVAILABLE_AFTER_FAILURES
        return self.coordinator.fast_failures < UNAVAILABLE_AFTER_FAILURES


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    info = coordinator.inverter.device_info
    model = info.inverter_model or NAME
    device = DeviceInfo(
        identifiers={(DOMAIN, f"{entry.unique_id}_inverter")},
        name=f"{model} Inverter",
        manufacturer=MANUFACTURER,
        model=model,
    )
    specs = [s for s in build_control_specs() if s.kind == "number"]
    async_add_entities(
        HoymilesConfigNumber(coordinator, s, device, entry.unique_id) for s in specs
    )
