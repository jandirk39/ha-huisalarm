"""Diagnose, zonder alarmcode."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data

from .const import CODE


async def async_get_config_entry_diagnostics(hass, entry) -> dict[str, Any]:
    """Geef de instellingen en de laatste acties."""
    regels = entry.runtime_data
    return {
        "basis": async_redact_data(dict(entry.data), {CODE}),
        "opties": dict(entry.options),
        "proef": regels.proef,
        "paneel": regels.paneel,
        "recent": list(regels.recent),
    }
