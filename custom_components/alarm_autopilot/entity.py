"""Basis voor de eigen entiteiten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .regels import Regels


class RegelsEntity(Entity):
    """Entiteit die meebeweegt met de regels."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, regels: Regels, sleutel: str) -> None:
        """Koppel aan het ene apparaat van deze integratie."""
        self.regels = regels
        self._attr_translation_key = sleutel
        self._attr_unique_id = f"{regels.entry.entry_id}_{sleutel}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, regels.entry.entry_id)},
            name="Alarm Autopilot",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Volg de regels."""
        self.async_on_remove(self.regels.async_luister(self.async_write_ha_state))
