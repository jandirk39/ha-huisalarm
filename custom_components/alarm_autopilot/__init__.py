"""Alarm Autopilot: vaste regels rond een bestaand alarmpaneel."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.start import async_at_started

from . import const as c
from .const import PLATFORMS
from .regels import Regels

type AutopilotEntry = ConfigEntry[Regels]


async def async_migrate_entry(hass: HomeAssistant, entry: AutopilotEntry) -> bool:
    """Neem de lampkeuze van 0.3.0 over in de twee groepen."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        opties = dict(entry.options)
        gedrag = opties.pop(c.LAMP_GEDRAG, c.LAMP_KNIPPER)
        if gedrag != c.LAMP_KNIPPER:
            opties[c.AAN_GEDRAG] = gedrag
            for oud, nieuw in (
                (c.LAMPEN, c.AAN_LAMPEN),
                (c.LAMPLABELS, c.AAN_LABELS),
                (c.LAMP_KLEUR, c.AAN_KLEUR),
                (c.LAMP_HELDER, c.AAN_HELDER),
            ):
                if oud in opties:
                    opties[nieuw] = opties.pop(oud)
        hass.config_entries.async_update_entry(entry, options=opties, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AutopilotEntry) -> bool:
    """Start de regels zodra Home Assistant helemaal draait."""
    regels = Regels(hass, entry)
    await regels.async_laad()
    entry.runtime_data = regels
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _gestart(_hass: HomeAssistant) -> None:
        await regels.async_start()

    entry.async_on_unload(async_at_started(hass, _gestart))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AutopilotEntry) -> bool:
    """Stop de regels. Een lopende sirene gaat uit."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: AutopilotEntry) -> None:
    """Ruim de opgeslagen gegevens op."""
    await Regels(hass, entry).async_verwijder()
