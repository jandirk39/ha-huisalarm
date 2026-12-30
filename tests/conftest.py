"""Gedeelde testonderdelen."""

import asyncio

import pytest

from custom_components.alarm_autopilot import regels as regels_module


@pytest.fixture(autouse=True)
def eigen_integraties(enable_custom_integrations):
    """Sta integraties uit custom_components toe."""


@pytest.fixture
def snel(monkeypatch):
    """Laat wachten in de alarmreeks duizend keer sneller gaan."""
    echt = asyncio.sleep
    gewacht = []

    async def _slaap(duur):
        gewacht.append(duur)
        await echt(duur / 1000)

    monkeypatch.setattr(regels_module, "slaap", _slaap)
    return gewacht


@pytest.fixture(name="mock_bluetooth_adapters", autouse=True, scope="session")
def geen_bluetooth():
    """De integratie gebruikt geen bluetooth; sla de nabootsing over."""
