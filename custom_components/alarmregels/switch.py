"""Schakelaar voor proefdraaien."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .entity import RegelsEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Maak de schakelaar."""
    async_add_entities([Proefdraaien(entry.runtime_data, "proefdraaien")])


class Proefdraaien(RegelsEntity, SwitchEntity):
    """Aan: alleen opschrijven wat er zou gebeuren. Uit: echt uitvoeren."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:test-tube"

    @property
    def is_on(self) -> bool:
        """Draait de integratie proef?"""
        return self.regels.proef

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Alleen nog opschrijven."""
        await self.regels.async_zet_proef(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Echt uitvoeren."""
        await self.regels.async_zet_proef(False)
