"""Alarmregels: vaste regels rond een bestaand alarmpaneel."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.start import async_at_started

from .const import PLATFORMS
from .regels import Regels

type AlarmregelsEntry = ConfigEntry[Regels]


async def async_setup_entry(hass: HomeAssistant, entry: AlarmregelsEntry) -> bool:
    """Start de regels zodra Home Assistant helemaal draait."""
    regels = Regels(hass, entry)
    await regels.async_laad()
    entry.runtime_data = regels
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _gestart(_hass: HomeAssistant) -> None:
        await regels.async_start()

    entry.async_on_unload(async_at_started(hass, _gestart))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AlarmregelsEntry) -> bool:
    """Stop de regels. Een lopende sirene gaat uit."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: AlarmregelsEntry) -> None:
    """Ruim de opgeslagen gegevens op."""
    await Regels(hass, entry).async_verwijder()
