"""Sensor: is de ochtend begonnen?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import RegelsEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Maak de sensor."""
    async_add_entities([OchtendActief(entry.runtime_data, "ochtend_actief")])


class OchtendActief(RegelsEntity, BinarySensorEntity):
    """Aan na het opstaan, uit zodra het alarm op thuis gaat."""

    _attr_icon = "mdi:weather-sunset-up"

    @property
    def is_on(self) -> bool:
        """Is er iemand opgestaan?"""
        return self.regels.ochtend
