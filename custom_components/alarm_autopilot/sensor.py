"""Sensor met de laatste actie."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory

from .entity import RegelsEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Maak de sensor."""
    async_add_entities([LaatsteActie(entry.runtime_data, "laatste_actie")])


class LaatsteActie(RegelsEntity, SensorEntity):
    """Laat zien wat de regels deden, of in de proef zouden doen."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:history"
    _unrecorded_attributes = frozenset({"recent"})

    @property
    def native_value(self) -> str:
        """De laatste actie."""
        return self.regels.laatste

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """De laatste 25 acties, nieuwste eerst."""
        return {"recent": list(self.regels.recent)}
