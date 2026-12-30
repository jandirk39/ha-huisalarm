"""Test de regels in een losse Home Assistant met verzonnen entiteiten."""

import asyncio
from datetime import timedelta
import json
from pathlib import Path

import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_fire_time_changed,
)

from homeassistant.components.light import (
    LIGHT_TURN_OFF_SCHEMA,
    LIGHT_TURN_ON_SCHEMA,
)
from homeassistant.components.telegram_bot import services as tg
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er, issue_registry as ir, label_registry as lr
from homeassistant.setup import async_setup_component

DOMEIN = "alarm_autopilot"
# De echte controles van Home Assistant op de gegevens van een actie.
SCHEMAS = {
    ("light", "turn_on"): cv.make_entity_service_schema(LIGHT_TURN_ON_SCHEMA),
    ("light", "turn_off"): cv.make_entity_service_schema(LIGHT_TURN_OFF_SCHEMA),
    ("light", "toggle"): cv.make_entity_service_schema(LIGHT_TURN_ON_SCHEMA),
}
PANEEL = "alarm_control_panel.test"
CODE = "geheim-xyz"
OPTIES = {
    "niemand_thuis": "switch.weg",
    "op_sensor": "binary_sensor.overloop",
    "op_bevestiging": ["binary_sensor.gang", "binary_sensor.badkamer"],
    "op_waarde_1": "sensor.vocht",
    "op_grens_1": 3,
    "sirenes": ["switch.sirene"],
    "volumes": ["select.volume"],
    "lampen": ["light.a"],
    "ontvangers": ["notify.een", "notify.twee"],
    "knop_lamp": "light.bed",
    "knop_lampen_uit": ["light.beneden"],
    "knop_sloten": ["lock.open", "lock.dicht"],
}


class Huis:
    """Namaakhuis dat alle acties opschrijft."""

    def __init__(self, hass):
        self.hass = hass
        self.acties = []
        self.stuk = set()
        hass.data["namaakhuis"] = self
        hass.config.language = "nl"
        # Alleen Telegram-ontvangers staan zo in het register.
        for naam in ("een", "twee"):
            er.async_get(hass).async_get_or_create(
                "notify", "telegram_bot", naam, suggested_object_id=naam
            )
        self.paneel_doet_het = True
        for d, a in (
            ("alarm_control_panel", "alarm_disarm"),
            ("alarm_control_panel", "alarm_arm_home"),
            ("alarm_control_panel", "alarm_arm_away"),
            ("switch", "turn_on"),
            ("switch", "turn_off"),
            ("light", "turn_on"),
            ("light", "turn_off"),
            ("light", "toggle"),
            ("select", "select_option"),
            ("lock", "lock"),
        ):
            hass.services.async_register(d, a, self._actie, schema=SCHEMAS.get((d, a)))
        for a, schema in (
            ("edit_message", tg.SERVICE_SCHEMA_EDIT_MESSAGE),
            ("answer_callback_query", tg.SERVICE_SCHEMA_ANSWER_CALLBACK_QUERY),
        ):
            hass.services.async_register("telegram_bot", a, self._actie, schema=schema)
        hass.services.async_register(
            "telegram_bot",
            "send_message",
            self._bericht,
            schema=tg.SERVICE_SCHEMA_SEND_MESSAGE,
            supports_response=SupportsResponse.OPTIONAL,
        )
        self.zet(PANEEL, "disarmed")
        self.zet("switch.weg", "off")
        for e in ("overloop", "gang", "badkamer", "toilet"):
            self.zet(f"binary_sensor.{e}", "off")
        for e, s in (
            ("sensor.vocht", "1"),
            ("switch.sirene", "off"),
            ("select.volume", "low"),
            ("light.a", "off"),
            ("light.bed", "off"),
            ("light.beneden", "on"),
            ("notify.een", "unknown"),
            ("notify.twee", "unknown"),
            ("lock.open", "unlocked"),
            ("lock.dicht", "locked"),
        ):
            self.zet(e, s)

    def zet(self, entiteit, stand):
        self.hass.states.async_set(entiteit, stand)

    async def _actie(self, call):
        naam = f"{call.domain}.{call.service}"
        self.acties.append((naam, dict(call.data)))
        if naam in self.stuk:
            raise HomeAssistantError(f"stuk {call.data}")
        if call.domain == "alarm_control_panel" and self.paneel_doet_het:
            self.zet(
                PANEEL,
                {
                    "alarm_disarm": "disarmed",
                    "alarm_arm_home": "armed_home",
                    "alarm_arm_away": "armed_away",
                }[call.service],
            )

    async def _bericht(self, call):
        self.acties.append(("telegram_bot.send_message", dict(call.data)))
        ontvanger = call.data["entity_id"][0]
        if ontvanger in self.stuk:
            raise HomeAssistantError("stuk")
        return {"chats": [{"chat_id": 5, "message_id": 7, "entity_id": ontvanger}]}

    def van(self, naam):
        return [d for n, d in self.acties if n == naam]


async def _start(hass, proef=False, **extra):
    entry = MockConfigEntry(
        domain=DOMEIN,
        data={"paneel": PANEEL, "code": CODE},
        options={**OPTIES, **extra},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Onze eigen schakelaar laadt het echte switch-onderdeel; zet de namaak terug.
    for actie in ("turn_on", "turn_off"):
        hass.services.async_register("switch", actie, hass.data["namaakhuis"]._actie)
    if not proef:
        await entry.runtime_data.async_zet_proef(False)
    return entry


@pytest.fixture
def huis(hass):
    return Huis(hass)


async def _rust(hass, tijd=0.05):
    await hass.async_block_till_done()
    await asyncio.sleep(tijd)
    await hass.async_block_till_done()


async def _verder(hass, freezer, seconden):
    freezer.tick(timedelta(seconds=seconden))
    async_fire_time_changed(hass)
    # De klok staat hier stil, dus niet echt wachten.
    for _ in range(5):
        await hass.async_block_till_done()
        await asyncio.sleep(0)


async def _ochtend(hass, freezer, huis, klok, **extra):
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to("2026-01-15 00:00:00+01:00")
    for e in ("overloop", "gang", "badkamer", "toilet"):
        hass.states.async_remove(f"binary_sensor.{e}")
        huis.zet(f"binary_sensor.{e}", "off")
    huis.zet(PANEEL, "armed_home")
    entry = await _start(hass, **extra)
    freezer.move_to(f"2026-01-15 {klok}+01:00")
    huis.acties.clear()
    return entry


SLIM = {"op_toilet": ["binary_sensor.toilet"]}

# ---------- alarm ----------


async def test_alarm_verloop(hass, huis, snel):
    huis.zet(PANEEL, "armed_away")
    await _start(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass, 0.25)
    volumes = [d["option"] for d in huis.van("select.select_option")]
    assert volumes == ["max", "low"]
    assert len(huis.van("switch.turn_on")) == 6
    assert tuple(huis.van("light.turn_on")[0]["rgb_color"]) == (255, 0, 0)
    assert len(huis.van("telegram_bot.send_message")) == 2
    assert max(snel) > 1000

    huis.acties.clear()
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    namen = [n for n, _ in huis.acties]
    assert "switch.turn_off" in namen
    # De lamp was voor het alarm uit en is dat nu weer.
    assert [n for n in namen if n.startswith("light.")][-1] == "light.turn_off"
    assert len(huis.van("telegram_bot.edit_message")) == 2
    huis.acties.clear()
    await _rust(hass, 0.1)
    assert not huis.van("switch.turn_on")


async def test_alarm_blijft_zacht_herhalen(hass, huis, snel):
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, herhaal_na=1)
    huis.zet(PANEEL, "triggered")
    await _rust(hass, 0.45)
    assert [d["option"] for d in huis.van("select.select_option")] == [
        "max",
        "low",
        "low",
    ]
    assert len(huis.van("switch.turn_on")) > 8
    huis.acties.clear()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert huis.van("switch.turn_off")
    huis.acties.clear()
    await _rust(hass, 0.1)
    assert not huis.acties


async def test_sirene_gaat_ook_af_als_telegram_stuk_is(hass, huis, snel):
    huis.stuk |= {"notify.een", "notify.twee"}
    huis.zet(PANEEL, "armed_away")
    await _start(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    assert huis.van("switch.turn_on")


async def test_sirene_entiteiten(hass, huis, snel):
    """Sirenes mogen ook echte siren-entiteiten zijn, naast schakelaars."""
    for actie in ("turn_on", "turn_off"):
        hass.services.async_register("siren", actie, huis._actie)
    huis.zet("siren.hal", "off")
    huis.zet(PANEEL, "armed_away")
    await _start(hass, sirenes=["switch.sirene", "siren.hal"])
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    assert huis.van("siren.turn_on")[0]["entity_id"] == ["siren.hal"]
    assert huis.van("switch.turn_on")[0]["entity_id"] == ["switch.sirene"]
    huis.acties.clear()
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    assert huis.van("siren.turn_off") and huis.van("switch.turn_off")


async def _lampen(hass, huis):
    """Vier lampen in verschillende standen, waarvan twee in een groep."""
    kleur = {"color_mode": "hs", "brightness": 120, "hs_color": (30.0, 80.0)}
    warm = {"color_mode": "color_temp", "brightness": 50, "color_temp_kelvin": 2700}
    hass.states.async_set("light.a", "on", kleur)
    hass.states.async_set("light.b", "off")
    hass.states.async_set("light.c", "on", warm)
    hass.states.async_set("light.d", "on", {"color_mode": "onoff"})
    hass.states.async_set("light.groep", "on", {"entity_id": {"light.b", "light.c"}})
    return {"lampen": ["light.a", "light.groep", "light.d"]}


TERUG = {
    "light.a": {"brightness": 120, "hs_color": (30.0, 80.0)},
    "light.c": {"brightness": 50, "color_temp_kelvin": 2700},
    "light.d": {},
}


@pytest.mark.parametrize("gedrag", ["knipperen", "vast", "alleen_aan"])
async def test_lampen_gedrag_en_terug(hass, huis, snel, gedrag):
    """Ook de instellingen van 0.3.0, die eerst worden overgezet."""
    extra = await _lampen(hass, huis)
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, **extra, lamp_gedrag=gedrag, lamp_kleur=[0, 0, 255])
    assert "lamp_gedrag" not in entry.options
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    aan = huis.van("light.turn_on")
    assert aan[0]["entity_id"] == (
        extra["lampen"]
        if gedrag == "knipperen"
        else ["light.a", "light.b", "light.c", "light.d"]
    )
    if gedrag == "alleen_aan":
        assert "rgb_color" not in aan[0]
    else:
        assert tuple(aan[0]["rgb_color"]) == (0, 0, 255)
    assert (len(aan) > 3) == (gedrag == "knipperen")
    # De lampen melden nu de alarmkleur; dat mag de bewaarde stand niet raken.
    hass.states.async_set("light.a", "off")
    huis.zet(PANEEL, "unavailable")
    await _rust(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    huis.acties.clear()
    huis.zet(PANEEL, "disarmed")
    await hass.async_block_till_done()
    huis.acties = [a for a in huis.acties if a[0].startswith("light.")]
    await asyncio.sleep(0.001)
    await _rust(hass)
    laatste = {}
    for naam, data in huis.acties:
        if naam.startswith("light."):
            for lamp in data["entity_id"]:
                laatste[lamp] = (naam, data)
    assert laatste["light.b"][0] == "light.turn_off"
    for lamp, licht in TERUG.items():
        naam, data = laatste[lamp]
        assert naam == "light.turn_on"
        assert {k: v for k, v in data.items() if k not in ("entity_id", "transition")} == licht
    assert entry.runtime_data._lampen_voor == {}


async def test_twee_lampgroepen(hass, huis, snel):
    """Een groep knippert, de andere gaat aan. Dubbel gekozen lampen knipperen."""
    await _lampen(hass, huis)
    hass.states.async_set("light.e", "off")
    huis.zet(PANEEL, "armed_away")
    leden = hass.states.get("light.groep").attributes["entity_id"]
    entry = await _start(
        hass, lampen=["light.groep"], aan_lampen=["light.a", "light.d", "light.e", *leden]
    )
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    los = sorted({"light.a", "light.d", "light.e"} - set(leden))
    aan = huis.van("light.turn_on")
    vast = [d for d in aan if d["entity_id"] == los]
    knipper = [d for d in aan if d["entity_id"] == ["light.groep"]]
    assert len(vast) == 1 and "rgb_color" not in vast[0]
    assert len(knipper) > 2 and tuple(knipper[0]["rgb_color"]) == (255, 0, 0)
    assert len(vast) + len(knipper) == len(aan)
    assert all(d["entity_id"] == ["light.groep"] for d in huis.van("light.turn_off"))
    assert set(entry.runtime_data._lampen_voor) == {*los, *leden}
    huis.acties.clear()
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    uit = {lamp for d in huis.van("light.turn_off") for lamp in d["entity_id"]}
    assert "light.e" in uit
    assert entry.runtime_data._lampen_voor == {}


async def test_labels_van_beide_groepen(hass, huis, snel):
    """Een label met alle lampen naast een label met alleen de kleurlampen."""
    for label in ("alle", "kleur"):
        lr.async_get(hass).async_create(label)
    lampen = er.async_get(hass)
    for naam, labels in (("x", {"alle", "kleur"}), ("y", {"alle"})):
        lamp = lampen.async_get_or_create(
            "light", "test", naam, suggested_object_id=naam
        )
        lampen.async_update_entity(lamp.entity_id, labels=labels)
        hass.states.async_set(lamp.entity_id, "off")
    huis.zet(PANEEL, "armed_away")
    await _start(
        hass,
        lampen=[],
        lamplabels=["kleur"],
        aan_labels=["alle"],
        aan_gedrag="vast",
        aan_kleur=[0, 255, 0],
    )
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    vast = [d for d in huis.van("light.turn_on") if "entity_id" in d]
    assert [d["entity_id"] for d in vast] == [["light.y"]]
    assert tuple(vast[0]["rgb_color"]) == (0, 255, 0)
    assert len([d for d in huis.van("light.turn_on") if "label_id" in d]) > 2


async def test_overzetten_houdt_keuzes(hass, huis, snel):
    """Bijwerken van 0.3.0 laat alle andere keuzes staan."""
    oud = {**OPTIES, "lampen": [], "lamplabels": ["kleur"], "lamp_helder": 80}
    entry = await _start(hass, **oud, lamp_gedrag="knipperen")
    assert dict(entry.options) == oud
    assert entry.minor_version == 2


async def test_lampen_terug_na_herstart(hass, huis, snel, hass_storage):
    extra = await _lampen(hass, huis)
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, **extra)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    # Dit staat al op schijf voordat er iets misgaat.
    bewaard = json.loads(
        json.dumps(hass_storage[f"{DOMEIN}.{entry.entry_id}"]["data"])
    )
    assert bewaard["lampen_voor"]["light.b"] == {"aan": False}
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass_storage[f"{DOMEIN}.{entry.entry_id}"]["data"] = bewaard
    for lamp in "abcd":
        hass.states.async_set(f"light.{lamp}", "on", {"color_mode": "rgb"})
    huis.zet(PANEEL, "disarmed")
    huis.acties.clear()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _rust(hass)
    aan = {d["entity_id"][0]: d for d in huis.van("light.turn_on")}
    assert set(aan) == set(TERUG)
    assert aan["light.c"]["color_temp_kelvin"] == 2700
    assert huis.van("light.turn_off")[0]["entity_id"] == ["light.b"]
    assert entry.runtime_data._lampen_voor == {}


async def test_nieuw_alarm_tijdens_terugzetten(hass, huis, snel):
    """De stand van voor het eerste alarm blijft gelden."""
    extra = await _lampen(hass, huis)
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, **extra)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    voor = dict(entry.runtime_data._lampen_voor)
    assert set(voor) == {"light.a", "light.b", "light.c", "light.d"}
    huis.zet(PANEEL, "disarmed")
    huis.zet("light.a", "off")
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    assert entry.runtime_data._lampen_voor == voor


async def test_een_ontvanger_stuk(hass, huis, snel):
    huis.stuk.add("notify.een")
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    assert [b["entity_id"] for b in entry.runtime_data._berichten] == ["notify.twee"]


async def test_telegram_ja_en_nee(hass, huis, snel):
    huis.zet(PANEEL, "armed_away")
    await _start(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    hass.bus.async_fire("telegram_callback", {"id": "1", "data": "/iets_anders"})
    await _rust(hass)
    assert hass.states.get(PANEEL).state == "triggered"
    hass.bus.async_fire(
        "telegram_callback",
        {"id": "1", "data": "/alarm_autopilot_ja", "bot": {"config_entry_id": "b"}},
    )
    await _rust(hass)
    assert hass.states.get(PANEEL).state == "disarmed"
    assert huis.van("alarm_control_panel.alarm_disarm")[0]["code"] == CODE
    assert huis.van("telegram_bot.answer_callback_query")[0]["config_entry_id"] == "b"
    assert huis.van("telegram_bot.edit_message")[0]["message"] == "✅ Het alarm is uitgezet."


async def test_telegram_nee(hass, huis, snel):
    huis.zet(PANEEL, "armed_away")
    await _start(hass)
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    hass.bus.async_fire("telegram_callback", {"id": "1", "data": "/alarm_autopilot_nee"})
    await _rust(hass)
    assert hass.states.get(PANEEL).state == "triggered"
    assert len(huis.van("telegram_bot.edit_message")) == 2


async def test_code_lekt_nooit(hass, huis, snel, caplog):
    huis.stuk.add("alarm_control_panel.alarm_disarm")
    huis.zet(PANEEL, "armed_away")
    huis.zet("switch.weg", "on")
    entry = await _start(hass)
    huis.zet("switch.weg", "off")
    await _rust(hass)
    assert "niet gelukt" in " ".join(r["wat"] for r in entry.runtime_data.recent)
    eigen = [r.getMessage() for r in caplog.records if DOMEIN in r.name]
    assert CODE not in " ".join(eigen) + str(list(entry.runtime_data.recent))
    from custom_components.alarm_autopilot.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    assert CODE not in str(await async_get_config_entry_diagnostics(hass, entry))


# ---------- aanwezigheid ----------


async def test_aanwezigheid(hass, huis, snel):
    await _start(hass)
    huis.zet("switch.weg", "on")
    await _rust(hass)
    assert hass.states.get(PANEEL).state == "armed_away"
    huis.zet("switch.weg", "unavailable")
    huis.zet("switch.weg", "on")
    await _rust(hass)
    assert len(huis.van("alarm_control_panel.alarm_arm_away")) == 1
    huis.zet("switch.weg", "off")
    await _rust(hass)
    assert hass.states.get(PANEEL).state == "disarmed"
    # Twee ontvangers, een keer aan en een keer uit.
    assert len(huis.van("telegram_bot.send_message")) == 4


PERSONEN = {"niemand_thuis": None, "personen": ["person.a", "person.b"]}


async def test_personen(hass, huis, snel, freezer):
    huis.zet("person.a", "home")
    huis.zet("person.b", "home")
    await _start(hass, **PERSONEN)
    stand = lambda: hass.states.get(PANEEL).state  # noqa: E731
    huis.zet("person.a", "not_home")
    await _verder(hass, freezer, 600)
    assert stand() == "disarmed"  # er is er nog een thuis
    huis.zet("person.b", "Werk")
    await _verder(hass, freezer, 200)
    assert stand() == "disarmed"
    huis.zet("person.b", "home")  # korte GPS-sprong
    await _verder(hass, freezer, 600)
    assert stand() == "disarmed"
    huis.zet("person.b", "Werk")
    await _verder(hass, freezer, 200)
    huis.zet("person.b", "Winkel")  # andere zone, zelfde afwezigheid
    await _verder(hass, freezer, 101)
    assert stand() == "armed_away"
    huis.zet("person.a", "unavailable")
    await _verder(hass, freezer, 600)
    assert stand() == "armed_away"
    huis.zet("person.b", "home")
    await _verder(hass, freezer, 0)
    assert stand() == "disarmed"


@pytest.mark.parametrize("onbekend", ["unknown", "unavailable", None])
async def test_onbekende_persoon_is_niet_weg(hass, huis, snel, freezer, onbekend):
    huis.zet("person.a", "home")
    huis.zet("person.b", "home")
    await _start(hass, **PERSONEN)
    huis.zet("person.a", "not_home")
    huis.zet("person.b", "not_home")
    await _verder(hass, freezer, 100)
    # Valt de locatie weg tijdens het wachten, dan begint het opnieuw.
    if onbekend:
        huis.zet("person.b", onbekend)
    else:
        hass.states.async_remove("person.b")
    await _verder(hass, freezer, 3600)
    assert hass.states.get(PANEEL).state == "disarmed"
    huis.zet("person.b", "not_home")
    await _verder(hass, freezer, 301)
    assert hass.states.get(PANEEL).state == "armed_away"


async def test_personen_na_herstart(hass, huis, snel, freezer):
    """Vertrokken tijdens een herstart: alsnog aan, maar pas na de wachttijd."""
    huis.zet("person.a", "home")
    huis.zet("person.b", "home")
    entry = await _start(hass, **PERSONEN)
    await _verder(hass, freezer, 2)  # opslaan
    assert await hass.config_entries.async_unload(entry.entry_id)
    huis.zet("person.a", "unknown")
    huis.zet("person.b", "unknown")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _verder(hass, freezer, 600)
    assert hass.states.get(PANEEL).state == "disarmed"
    huis.zet("person.a", "not_home")
    huis.zet("person.b", "not_home")
    await _verder(hass, freezer, 200)
    assert hass.states.get(PANEEL).state == "disarmed"
    await _verder(hass, freezer, 101)
    assert hass.states.get(PANEEL).state == "armed_away"


async def test_opstaan_met_personen(hass, huis, snel, freezer):
    huis.zet("person.a", "home")
    huis.zet("person.b", "not_home")
    await _ochtend(hass, freezer, huis, "05:00:00", **PERSONEN)
    huis.zet("person.a", "not_home")  # GPS-sprong in bed
    await _verder(hass, freezer, 10)
    huis.zet("binary_sensor.overloop", "on")
    huis.zet("binary_sensor.badkamer", "on")
    await _verder(hass, freezer, 0)
    assert hass.states.get(PANEEL).state == "disarmed"


# ---------- opstaan ----------


@pytest.mark.parametrize("extra", [{}, SLIM])
@pytest.mark.parametrize("teken", ["binary_sensor.badkamer", "sensor.vocht"])
async def test_opstaan_met_tweede_teken(hass, huis, snel, freezer, teken, extra):
    entry = await _ochtend(hass, freezer, huis, "05:10:00", **extra)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 60)
    assert hass.states.get(PANEEL).state == "armed_home"
    huis.zet(teken, "5" if teken.startswith("sensor") else "on")
    await _verder(hass, freezer, 0)
    assert hass.states.get(PANEEL).state == "disarmed"
    assert entry.runtime_data.ochtend
    huis.zet(PANEEL, "armed_home")
    await _verder(hass, freezer, 0)
    assert not entry.runtime_data.ochtend


async def test_opstaan_te_laat_of_te_vroeg(hass, huis, snel, freezer):
    await _ochtend(hass, freezer, huis, "04:50:00")
    huis.zet("binary_sensor.overloop", "on")
    huis.zet("binary_sensor.badkamer", "on")
    await _verder(hass, freezer, 0)
    assert hass.states.get(PANEEL).state == "armed_home"
    freezer.move_to("2026-01-15 05:00:00+01:00")
    huis.zet("binary_sensor.overloop", "off")
    huis.zet("binary_sensor.badkamer", "off")
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 601)
    huis.zet("binary_sensor.badkamer", "on")
    await _verder(hass, freezer, 0)
    assert hass.states.get(PANEEL).state == "armed_home"


async def test_slim_zonder_tweede_teken(hass, huis, snel, freezer):
    """Met de toiletsensor is beweging op de overloop genoeg."""
    await _ochtend(hass, freezer, huis, "06:20:00", **SLIM)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 10)
    assert hass.states.get(PANEEL).state == "armed_home"
    await _verder(hass, freezer, 3)
    assert hass.states.get(PANEEL).state == "disarmed"


async def test_zonder_slim_is_tweede_teken_nodig(hass, huis, snel, freezer):
    await _ochtend(hass, freezer, huis, "06:20:00")
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 20)
    assert hass.states.get(PANEEL).state == "armed_home"


async def test_toiletbezoek_en_terug(hass, huis, snel, freezer):
    """Heen, toilet, terug. Later echt opstaan."""
    await _ochtend(hass, freezer, huis, "06:45:00", **SLIM)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 5)
    huis.zet("binary_sensor.toilet", "on")
    await _verder(hass, freezer, 30)
    huis.zet("binary_sensor.overloop", "off")
    await _verder(hass, freezer, 60)
    huis.zet("binary_sensor.toilet", "off")
    await _verder(hass, freezer, 5)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 30)
    huis.zet("binary_sensor.overloop", "off")
    await _verder(hass, freezer, 30)
    assert hass.states.get(PANEEL).state == "armed_home"
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 13)
    assert hass.states.get(PANEEL).state == "disarmed"


@pytest.mark.parametrize("wat", ["vroeg", "beneden", "kapot"])
async def test_slim_blijft_voorzichtig(hass, huis, snel, freezer, wat):
    klok = "05:30:00" if wat == "vroeg" else "06:30:00"
    await _ochtend(hass, freezer, huis, klok, **SLIM)
    if wat == "beneden":
        huis.zet("binary_sensor.gang", "on")
        huis.zet("binary_sensor.gang", "off")
    if wat == "kapot":
        huis.zet("binary_sensor.toilet", "unavailable")
    await _verder(hass, freezer, 20)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 60)
    assert hass.states.get(PANEEL).state == "armed_home"


async def test_eigen_tijden_uit_het_menu(hass, huis, snel, freezer):
    """Tijden die in het menu zijn gekozen, gelden echt."""
    entry = await _ochtend(hass, freezer, huis, "05:00:00", **SLIM)
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    vorm = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "opstaan"}
    )
    klaar = await hass.config_entries.options.async_configure(
        vorm["flow_id"],
        {
            "op_sensor": "binary_sensor.overloop",
            "op_bevestiging": ["binary_sensor.badkamer"],
            "op_vanaf": "07:00:00",
            "op_tot": "09:00:00",
        },
    )
    assert klaar["type"] == "create_entry"
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    vorm = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "opstaan_toilet"}
    )
    await hass.config_entries.options.async_configure(
        vorm["flow_id"],
        {"op_toilet": ["binary_sensor.toilet"], "op_slim_vanaf": "08:00:00"},
    )
    await hass.async_block_till_done()

    await entry.runtime_data.async_zet_proef(False)

    async def _loop(klok, tweede):
        """Loop over de overloop, met of zonder tweede teken."""
        huis.zet(PANEEL, "armed_home")
        for e in ("overloop", "badkamer", "toilet"):
            huis.zet(f"binary_sensor.{e}", "off")
        freezer.move_to(f"2026-01-15 {klok}+01:00")
        await _verder(hass, freezer, 0)
        huis.zet("binary_sensor.overloop", "on")
        if tweede:
            huis.zet("binary_sensor.badkamer", "on")
        await _verder(hass, freezer, 15)
        return hass.states.get(PANEEL).state

    assert await _loop("06:30:00", True) == "armed_home"  # voor Vanaf
    assert await _loop("07:15:00", False) == "armed_home"  # nog niet slim
    assert await _loop("07:40:00", True) == "disarmed"
    assert await _loop("08:30:00", False) == "disarmed"  # slim
    assert await _loop("09:30:00", True) == "armed_home"  # na Tot


async def test_opstaan_niet_als_alarm_afgaat(hass, huis, snel, freezer):
    await _ochtend(hass, freezer, huis, "06:30:00", **SLIM)
    huis.zet("binary_sensor.overloop", "on")
    await _verder(hass, freezer, 0)
    huis.zet(PANEEL, "triggered")
    await _verder(hass, freezer, 15)
    huis.zet("binary_sensor.badkamer", "on")
    await _verder(hass, freezer, 0)
    assert hass.states.get(PANEEL).state == "triggered"


# ---------- schakelaar ----------


@pytest.fixture
async def knop(hass, mqtt_mock):
    for druk in ("single", "double", "hold"):
        async_fire_mqtt_message(
            hass,
            f"homeassistant/device_automation/0x1/action_{druk}/config",
            json.dumps(
                {
                    "automation_type": "trigger",
                    "type": "action",
                    "subtype": druk,
                    "payload": druk,
                    "topic": "z/knop/action",
                    "device": {"identifiers": ["0x1"], "name": "Knop"},
                }
            ),
        )
    await hass.async_block_till_done()
    return next(
        d.id
        for d in dr.async_get(hass).devices
        if ("mqtt", "0x1") in d.identifiers
    )


@pytest.mark.parametrize("expected_lingering_timers", [True])  # timer van mqtt zelf
async def test_schakelaar(hass, huis, snel, knop):
    await _start(hass, knoppen=[knop])

    async def druk(wat):
        huis.acties.clear()
        async_fire_mqtt_message(hass, "z/knop/action", wat)
        await _rust(hass)

    await druk("single")
    assert huis.van("light.toggle")[0]["color_temp_kelvin"] == 4000
    await druk("double")
    assert huis.van("light.turn_on")[0]["brightness_pct"] == 10
    await druk("hold")
    assert hass.states.get(PANEEL).state == "armed_home"
    assert huis.van("light.turn_on")[0]["color_name"] == "green"
    assert huis.van("lock.lock") == [{"entity_id": ["lock.open"]}] or huis.van(
        "lock.lock"
    ) == [{"entity_id": "lock.open"}]
    assert {"entity_id": ["light.beneden"]} in huis.van("light.turn_off")
    await druk("hold")
    assert hass.states.get(PANEEL).state == "disarmed"
    assert huis.van("light.turn_on")[0]["color_name"] == "red"
    huis.paneel_doet_het = False
    await druk("hold")
    assert huis.van("light.turn_on")[0]["color_name"] == "orange"


# ---------- proef, meldingen en opslag ----------


async def test_proef_doet_niets(hass, huis, snel):
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, proef=True)
    assert hass.states.get("switch.alarm_autopilot_proefdraaien") or [
        s for s in hass.states.async_all("switch") if s.entity_id.startswith("switch.alarm_autopilot")
    ]
    huis.zet(PANEEL, "triggered")
    await _rust(hass, 0.1)
    huis.zet("switch.weg", "on")
    hass.bus.async_fire("telegram_callback", {"id": "1", "data": "/alarm_autopilot_ja"})
    await _rust(hass)
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    assert huis.acties == []
    assert any("Sirenes 3 keer" in r["wat"] for r in entry.runtime_data.recent)
    assert ir.async_get(hass).async_get_issue(DOMEIN, "proef")
    await entry.runtime_data.async_zet_proef(False)
    assert not ir.async_get(hass).async_get_issue(DOMEIN, "proef")


async def test_melding_als_entiteit_ontbreekt(hass, huis):
    await _start(hass, op_sensor="binary_sensor.bestaat_niet")
    melding = ir.async_get(hass).async_get_issue(DOMEIN, "ontbreekt")
    assert "bestaat_niet" in melding.translation_placeholders["entiteiten"]


async def test_herladen_en_verwijderen(hass, huis):
    entry = await _start(hass)
    await _rust(hass)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert huis.van("alarm_control_panel.alarm_disarm") == []
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_met_echt_alarmpaneel(hass, snel):
    """Het paneel 'manual' van Home Assistant controleert de code echt."""
    assert await async_setup_component(
        hass,
        "alarm_control_panel",
        {
            "alarm_control_panel": {
                "platform": "manual",
                "name": "echt",
                "code": CODE,
                "arming_time": 0,
                "delay_time": 0,
            }
        },
    )
    await hass.async_block_till_done()
    paneel = "alarm_control_panel.echt"
    hass.states.async_set("switch.weg", "off")
    for code, verwacht in ((CODE, "disarmed"), ("fout", "armed_away")):
        entry = MockConfigEntry(
            domain=DOMEIN,
            data={"paneel": paneel, "code": code},
            options={"niemand_thuis": "switch.weg"},
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await entry.runtime_data.async_zet_proef(False)
        if code != CODE:
            await hass.services.async_call(
                "alarm_control_panel",
                "alarm_arm_away",
                {"entity_id": paneel, "code": CODE},
                blocking=True,
            )
        hass.states.async_set("switch.weg", "on")
        await _rust(hass)
        assert hass.states.get(paneel).state == "armed_away"
        hass.states.async_set("switch.weg", "off")
        await _rust(hass)
        assert hass.states.get(paneel).state == verwacht
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()


# ---------- menu ----------


async def test_eerste_keer_en_later_wijzigen(hass, huis):
    fout = await hass.config_entries.flow.async_init(DOMEIN, context={"source": "user"})
    assert fout["type"] == "form"
    stap = await hass.config_entries.flow.async_configure(
        fout["flow_id"], {"paneel": PANEEL, "code": CODE}
    )
    assert stap["step_id"] == "aanwezigheid"
    stap = await hass.config_entries.flow.async_configure(
        stap["flow_id"], {"personen": ["person.a"], "niemand_thuis": "switch.weg"}
    )
    assert stap["errors"] == {"niemand_thuis": "kies_een"}
    stap = await hass.config_entries.flow.async_configure(stap["flow_id"], {})
    assert stap["step_id"] == "opstaan"
    # Zonder tweede teken mag niet.
    stap = await hass.config_entries.flow.async_configure(
        stap["flow_id"], {"op_sensor": "binary_sensor.overloop"}
    )
    assert stap["errors"] == {"op_bevestiging": "geen_bevestiging"}
    stap = await hass.config_entries.flow.async_configure(
        stap["flow_id"],
        {
            "op_sensor": "binary_sensor.overloop",
            "op_bevestiging": ["binary_sensor.badkamer"],
        },
    )
    for naam in (
        "opstaan_toilet",
        "opstaan_meting",
        "sirenes",
        "lampen",
        "lampen_aan",
        "berichten",
        "teksten",
        "schakelaar",
    ):
        assert stap["step_id"] == naam
        stap = await hass.config_entries.flow.async_configure(stap["flow_id"], {})
    assert stap["type"] == "create_entry"
    entry = stap["result"]
    await hass.async_block_till_done()
    assert entry.data == {
        "paneel": PANEEL,
        "code": CODE,
        "nacht": "armed_home",
    }

    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu["type"] == "menu"
    vorm = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "basis"}
    )
    klaar = await hass.config_entries.options.async_configure(
        vorm["flow_id"], {"paneel": PANEEL}
    )
    assert klaar["type"] == "create_entry"
    assert entry.data["code"] == CODE

    menu = await hass.config_entries.options.async_init(entry.entry_id)
    vorm = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "opstaan"}
    )
    await hass.config_entries.options.async_configure(
        vorm["flow_id"], {"op_wachttijd": 5}
    )
    await hass.async_block_till_done()
    assert entry.options["op_wachttijd"] == 5
    assert "op_sensor" not in entry.options
    assert entry.runtime_data.optie["op_wachttijd"] == 5


def test_vertalingen_compleet():
    from custom_components.alarm_autopilot.config_flow import ONDERDELEN

    map_ = Path(__file__).parents[1] / "custom_components/alarm_autopilot/translations"
    for taal in ("nl", "en"):
        tekst = json.loads((map_ / f"{taal}.json").read_text())
        for deel, velden in ONDERDELEN.items():
            for soort in ("config", "options"):
                assert set(tekst[soort]["step"][deel]["data"]) == set(velden)


async def test_eigen_teksten(hass, huis, snel):
    huis.zet("binary_sensor.voordeur", "on")
    hass.states.async_set("binary_sensor.deur", "on", {"friendly_name": "Deur_1 *hal*"})
    huis.zet(PANEEL, "armed_away")
    await _start(
        hass,
        titel="Thuis",
        tekst_af="Let op! [sensor] om [tijd] [onzin]",
        tekst_vraag="Stoppen?",
        tekst_ja="Stop",
        tekst_nee="Laat maar",
        tekst_uitgezet="Klaar",
    )
    hass.states.async_set(
        PANEEL, "triggered", {"open_sensors": {"binary_sensor.deur": "open"}}
    )
    await _rust(hass)
    bericht = huis.van("telegram_bot.send_message")[0]
    assert bericht["title"] == "Thuis"
    assert bericht["message"].startswith("Let op! Deur_1 *hal* om ")
    assert bericht["message"].endswith(" [onzin]\n\nStoppen?")
    assert bericht["parse_mode"] == "plain_text"
    assert "Stop" in str(bericht["inline_keyboard"])
    assert "Laat maar" in str(bericht["inline_keyboard"])
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    assert huis.van("telegram_bot.edit_message")[0]["message"] == "Klaar"


async def test_geweigerde_tekst_wordt_standaardtekst(hass, huis, snel):
    gewoon = huis._bericht

    async def _streng(call):
        if "FOUT" in call.data["message"]:
            raise HomeAssistantError("geweigerd")
        return await gewoon(call)

    hass.services.async_register(
        "telegram_bot",
        "send_message",
        _streng,
        schema=tg.SERVICE_SCHEMA_SEND_MESSAGE,
        supports_response=SupportsResponse.OPTIONAL,
    )
    huis.zet(PANEEL, "armed_away")
    await _start(hass, tekst_af="FOUT")
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    berichten = huis.van("telegram_bot.send_message")
    assert len(berichten) == 2
    assert all(b["message"].startswith("🚨 Het alarm is afgegaan om") for b in berichten)
    assert "inline_keyboard" in berichten[0]


async def test_wie_kwam_er_thuis(hass, huis, snel, freezer):
    huis.zet("person.a", "not_home")
    hass.states.async_set("person.b", "not_home", {"friendly_name": "Sam"})
    huis.zet(PANEEL, "armed_away")
    await _start(hass, **PERSONEN)
    hass.states.async_set("person.b", "home", {"friendly_name": "Sam"})
    await _verder(hass, freezer, 0)
    assert "Thuisgekomen: Sam" in huis.van("telegram_bot.send_message")[0]["message"]
    huis.zet(PANEEL, "armed_home")
    await _verder(hass, freezer, 0)
    assert "(Thuis)" in huis.van("telegram_bot.send_message")[-1]["message"]
    huis.zet(PANEEL, "disarmed")
    await _verder(hass, freezer, 0)
    assert "Thuisgekomen" not in huis.van("telegram_bot.send_message")[-1]["message"]


def test_invulwoorden():
    from custom_components.alarm_autopilot.teksten import vul_in

    assert vul_in("a [TIME] {x} [", {"tijd": "12:00"}, "?") == "a 12:00 {x} ["
    assert vul_in("om [tijd]\nvia [sensor]", {"tijd": "1"}, "?") == "om 1"
    assert vul_in("via [sensor]", {}, "onbekend") == "via onbekend"


async def test_nachtstand(hass, huis, snel, freezer):
    """Wie een aparte nachtstand gebruikt, krijgt die ook."""
    entry = await _ochtend(hass, freezer, huis, "05:30:00")
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "nacht": "armed_night"}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    regels = entry.runtime_data
    await regels.async_zet_proef(False)
    for stand, na in (("armed_home", "armed_home"), ("armed_night", "disarmed")):
        huis.zet(PANEEL, stand)
        for e in ("overloop", "badkamer"):
            huis.zet(f"binary_sensor.{e}", "off")
        await _verder(hass, freezer, 0)
        huis.zet("binary_sensor.overloop", "on")
        huis.zet("binary_sensor.badkamer", "on")
        await _verder(hass, freezer, 0)
        assert hass.states.get(PANEEL).state == na


async def test_knop_gebruikt_nachtstand(hass, huis, snel):
    hass.services.async_register("alarm_control_panel", "alarm_arm_night", huis._actie)
    entry = await _start(hass)
    entry.runtime_data.nacht = "armed_night"
    huis.paneel_doet_het = False
    await entry.runtime_data._knop("hold", "disarmed")
    assert huis.van("alarm_control_panel.alarm_arm_night")
    assert not huis.van("alarm_control_panel.alarm_arm_home")


async def test_menu_met_teksten(hass, huis):
    """Alleen wat echt is aangepast, wordt bewaard."""
    entry = await _start(hass)
    for invoer, verwacht in (
        ({"titel": "Alarm", "tekst_ja": " Ja ", "tekst_nee": "Nope"}, {"tekst_nee": "Nope"}),
        ({"tekst_nee": ""}, {}),
    ):
        menu = await hass.config_entries.options.async_init(entry.entry_id)
        vorm = await hass.config_entries.options.async_configure(
            menu["flow_id"], {"next_step_id": "teksten"}
        )
        velden = {str(k): k.description for k in vorm["data_schema"].schema}
        assert velden["tekst_ja"]["suggested_value"] == "Ja"
        await hass.config_entries.options.async_configure(vorm["flow_id"], invoer)
        await hass.async_block_till_done()
        over = {k: v for k, v in entry.options.items() if k.startswith(("te", "ti"))}
        assert over == verwacht
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    vorm = await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "opstaan_meting"}
    )
    fout = await hass.config_entries.options.async_configure(
        vorm["flow_id"], {"op_waarde_1": "sensor.vocht"}
    )
    assert fout["errors"] == {"op_grens_1": "geen_grens"}


def test_engelse_vertaling_compleet():
    """Elke tekst voor de gebruiker in regels.py heeft een Engelse versie."""
    import ast

    from custom_components.alarm_autopilot import regels, teksten

    bron = Path(__file__).parents[1] / "custom_components/alarm_autopilot/regels.py"
    boom = ast.parse(bron.read_text())
    gevonden = set(regels.STANDEN.values())
    for node in ast.walk(boom):
        if not isinstance(node, ast.Call):
            continue
        naam = getattr(node.func, "attr", "")
        if naam in ("_t", "_log", "_uitschakelen", "_paneel_actie", "_lamp", "_doe", "_toon"):
            for arg in [*node.args, *(k.value for k in node.keywords)]:
                delen = [arg.body, arg.orelse] if isinstance(arg, ast.IfExp) else [arg]
                gevonden |= {
                    d.value
                    for d in delen
                    if isinstance(d, ast.Constant)
                    and isinstance(d.value, str)
                    and (" " in d.value or naam in ("_t", "_log"))
                }
        elif getattr(node.func, "id", "") == "_toon":
            gevonden |= {a.value for a in node.args if isinstance(a, ast.Constant)}
    assert gevonden == set(teksten.ENGELS)


# ---------- buiten Telegram, andere taal, andere knoppen ----------


async def test_gewone_ontvanger_en_engels(hass, huis, snel):
    hass.services.async_register("notify", "send_message", huis._actie)
    hass.config.language = "en"
    huis.zet("notify.telefoon", "unknown")
    huis.zet(PANEEL, "armed_away")
    entry = await _start(hass, ontvangers=["notify.een", "notify.telefoon"])
    huis.zet(PANEEL, "triggered")
    await _rust(hass)
    (telegram,) = huis.van("telegram_bot.send_message")
    assert telegram["entity_id"] == ["notify.een"]
    assert "Do you want to disarm" in telegram["message"]
    (telefoon,) = huis.van("notify.send_message")
    assert telefoon["entity_id"] == ["notify.telefoon"]
    assert telefoon["message"].startswith("🚨 The alarm went off at ")
    assert "Sensor" not in telefoon["message"]  # onbekend, dus weggelaten
    assert "inline_keyboard" not in telefoon
    assert any(r["wat"] == "Lights are flashing" for r in entry.runtime_data.recent)
    huis.zet(PANEEL, "disarmed")
    await _rust(hass)
    assert "disarmed at " in huis.van("notify.send_message")[-1]["message"]


HUE = ["initial_press", "repeat", "short_release", "long_press", "long_release"]
STANDAARD_KNOP = ["single_press", "multi_press", "long_press_start", "long_press_end"]


@pytest.mark.parametrize("soorten", [HUE, STANDAARD_KNOP])
async def test_knop_van_ander_merk(hass, huis, snel, soorten):
    teller = iter(range(10, 60))

    async def druk(soort, **extra):
        huis.acties.clear()
        hass.states.async_set(
            "event.knop",
            f"2026-01-15T10:00:{next(teller)}.000+00:00",
            {"event_types": soorten, "event_type": soort, **extra},
        )
        await _rust(hass)

    hass.states.async_set("event.knop", "unavailable")
    await _start(hass, knop_events=["event.knop"])
    enkel, lang = (
        ("short_release", "long_press")
        if soorten is HUE
        else ("single_press", "long_press_start")
    )
    await druk(enkel)  # terug na een storing: geen druk
    assert huis.acties == []
    await druk(enkel)
    assert len(huis.van("light.toggle")) == 1
    for niets in ("initial_press", "long_release", "long_press_end"):
        await druk(niets)
        assert huis.acties == []
    if soorten is STANDAARD_KNOP:
        await druk("multi_press", press_count=3)
        assert huis.acties == []
        await druk("multi_press", press_count=2)
        assert huis.van("light.turn_on")[0]["brightness_pct"] == 10
    await druk(lang)
    assert hass.states.get(PANEEL).state == "armed_home"
    await druk(lang)
    assert hass.states.get(PANEEL).state == "disarmed"
