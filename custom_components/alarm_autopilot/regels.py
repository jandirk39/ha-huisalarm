"""De regels zelf."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from datetime import datetime, time, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.target import (
    TargetSelection,
    async_extract_referenced_entity_ids,
)
from homeassistant.helpers.trigger import (
    async_initialize_triggers,
    async_validate_trigger_config,
)
from homeassistant.util import dt as dt_util

from .const import (
    AAN_GEDRAG,
    AAN_HELDER,
    AAN_KLEUR,
    AAN_LABELS,
    AAN_LAMPEN,
    CODE,
    DOMAIN,
    ENTITEIT_OPTIES,
    HERHAAL_NA,
    KEER_HARD,
    KEER_ZACHT,
    KNIPPER,
    KNOP_DIM,
    KNOP_EVENTS,
    KNOP_HELDER,
    KNOP_JA,
    KNOP_KELVIN,
    KNOP_LAMP,
    KNOP_LAMPEN_UIT,
    KNOP_NEE,
    KNOP_SLOTEN,
    KNOPPEN,
    LAMP_HELDER,
    LAMP_KLEUR,
    LAMP_VAST,
    LAMPEN,
    LAMPLABELS,
    MELD_OPSTAAN,
    MELD_STATUS,
    NACHT,
    NACHTSTANDEN,
    NIEMAND_THUIS,
    ONTVANGERS,
    OP_BEVESTIGING,
    OP_GRENS_1,
    OP_GRENS_2,
    OP_SENSOR,
    OP_SLIM_VANAF,
    OP_TOILET,
    OP_TOILET_WACHT,
    OP_TOT,
    OP_VANAF,
    OP_WAARDE_1,
    OP_WAARDE_2,
    OP_WACHTTIJD,
    PANEEL,
    PERSONEN,
    SIRENE_AAN,
    SIRENE_UIT,
    SIRENES,
    STANDAARD,
    TEKST_AAN,
    TEKST_AF,
    TEKST_BLIJFT,
    TEKST_JA,
    TEKST_NEE,
    TEKST_OPSTAAN,
    TEKST_UIT,
    TEKST_UITGEZET,
    TEKST_VRAAG,
    TITEL,
    VOLUME_HARD,
    VOLUME_ZACHT,
    VOLUMES,
    VRAAG_UITZETTEN,
    WEG_NA,
)
from .teksten import standaard, vertaal, vul_in

_LOGGER = logging.getLogger(__name__)

ONGELDIG = (None, STATE_UNAVAILABLE, STATE_UNKNOWN)
AF = "triggered"
UIT = "disarmed"
THUIS = "armed_home"
STANDEN = {
    UIT: "Uit",
    THUIS: "Thuis",
    "armed_away": "Weg",
    "armed_night": "Nacht",
    "armed_vacation": "Vakantie",
    "armed_custom_bypass": "Aangepast",
}

# Apart, zodat de tests de tijd kunnen versnellen.
slaap = asyncio.sleep

# Namen die merken aan een druk op de knop geven, beste eerst.
KNOP_NAMEN = {
    "single": (
        "single_press",
        "single",
        "single_push",
        "multi_press_1",
        "short_release",
        "press",
    ),
    "double": (
        "double_press",
        "double",
        "double_push",
        "multi_press_2",
        "multi_press",
    ),
    "hold": ("long_press_start", "long_press", "hold", "long", "long_push"),
}

# Terugkomen van het toilet telt niet als opstaan.
TOILET_NA = timedelta(seconds=30)
# Was er net al beweging elders, dan geldt alleen de gewone bevestiging.
ELDERS_STIL = timedelta(minutes=5)


def _geldig(state: State | None) -> str | None:
    """Geef de toestand, of None als die er niet (goed) is."""
    if state is None or state.state in ONGELDIG:
        return None
    return state.state


def _getal(state: State | None) -> float | None:
    """Geef de toestand als getal."""
    try:
        return float(_geldig(state))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _lampstand(state: State) -> dict[str, Any]:
    """Geef wat nodig is om een brandende lamp zo weer aan te zetten."""
    a = state.attributes
    licht: dict[str, Any] = {}
    modus = a.get("color_mode")
    if modus == "white":
        licht["white"] = a.get("brightness")
    elif a.get("brightness") is not None:
        licht["brightness"] = a["brightness"]
    sleutel = "color_temp_kelvin" if modus == "color_temp" else f"{modus}_color"
    if a.get(sleutel) is not None:
        waarde = a[sleutel]
        licht[sleutel] = list(waarde) if isinstance(waarde, (list, tuple)) else waarde
    if str(a.get("effect") or "off").lower() not in ("off", "none"):
        licht["effect"] = a["effect"]
    return {"aan": True, "licht": {k: v for k, v in licht.items() if v is not None}}


def in_tijdvak(nu: time, vanaf: time, tot: time) -> bool:
    """Is het nu tussen vanaf en tot? Mag over middernacht heen."""
    if vanaf <= tot:
        return vanaf <= nu < tot
    return nu >= vanaf or nu < tot


class Regels:
    """Houdt het alarmpaneel in de gaten en voert de regels uit."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Lees de instellingen."""
        self.hass = hass
        self.entry = entry
        self.optie: dict[str, Any] = {**STANDAARD, **entry.options}
        self.paneel_id: str = entry.data[PANEEL]
        self.nacht: str = entry.data.get(NACHT, THUIS)

        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )
        self.proef = True
        self.ochtend = False
        self._afwezig: str | None = None
        self._berichten: list[dict[str, Any]] = []

        self.paneel: str | None = None
        self._paneel_vorig: str | None = None
        self._paneel_sinds = 0.0

        self.laatste = self._t("Nog niets gedaan")
        self.recent: deque[dict[str, str]] = deque(maxlen=25)

        self._gestart = False
        self._los: list[Callable[[], None]] = []
        self._los_weg: Callable[[], None] | None = None
        self._los_opstaan: list[Callable[[], None]] = []
        self._los_slim: list[Callable[[], None]] = []
        self._luisteraars: list[Callable[[], None]] = []
        self._taken: set[asyncio.Task[Any]] = set()
        self._alarm_taak: asyncio.Task[Any] | None = None
        self._alarm_echt = False
        self._lampen_voor: dict[str, dict[str, Any]] = {}
        self._knop_bezig = False
        self._thuiskomer: str | None = None

    def _t(self, tekst: str, /, **waarden: object) -> str:
        """Nederlands of Engels, volgens de taal van Home Assistant."""
        return vertaal(self.hass.config.language, tekst, **waarden)

    # ---------- opslag en entiteiten ----------

    async def async_laad(self) -> None:
        """Haal op wat een herstart moet overleven."""
        data = await self._store.async_load() or {}
        self.proef = data.get("proef", True)
        self.ochtend = data.get("ochtend", False)
        self._afwezig = data.get("afwezig")
        self._berichten = data.get("berichten", [])
        self._lampen_voor = data.get("lampen_voor", {})

    async def async_verwijder(self) -> None:
        """Verwijder de opslag en de meldingen."""
        await self._store.async_remove()
        for issue in ("proef", "ontbreekt"):
            ir.async_delete_issue(self.hass, DOMAIN, issue)

    @callback
    def _bewaar(self) -> None:
        self._store.async_delay_save(self._data, 1)

    def _data(self) -> dict[str, Any]:
        return {
            "proef": self.proef,
            "ochtend": self.ochtend,
            "afwezig": self._afwezig,
            "berichten": self._berichten,
            "lampen_voor": self._lampen_voor,
        }

    @callback
    def async_luister(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Laat een entiteit weten dat er iets veranderd is."""
        self._luisteraars.append(cb)
        return lambda: self._luisteraars.remove(cb)

    @callback
    def _ververs(self) -> None:
        for cb in list(self._luisteraars):
            cb()

    @callback
    def _log(self, tekst: str, /, **waarden: object) -> None:
        """Leg vast wat er gebeurt, zichtbaar in de sensor."""
        tekst = self._t(tekst, **waarden)
        if self.proef:
            tekst = self._t("[proef] {tekst}", tekst=tekst)
        _LOGGER.info("%s", tekst)
        self.laatste = tekst[:255]
        self.recent.appendleft(
            {"tijd": dt_util.now().strftime("%Y-%m-%d %H:%M:%S"), "wat": tekst}
        )
        self._ververs()

    async def async_zet_proef(self, aan: bool) -> None:
        """Zet proefdraaien aan of uit."""
        if aan == self.proef:
            return
        if self._alarm_taak:
            # Eerst netjes stoppen in de stand waarin het alarm begon.
            await self._stop_alarm(None)
        self.proef = aan
        self._bewaar()
        self._meld_proef()
        self._log("Proefdraaien aangezet" if aan else "Regels zijn nu echt actief")

    @callback
    def _meld_proef(self) -> None:
        if not self.proef:
            ir.async_delete_issue(self.hass, DOMAIN, "proef")
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "proef",
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="proef",
        )

    @callback
    def _meld_ontbrekend(self) -> None:
        """Waarschuw als een gekozen entiteit of apparaat niet meer bestaat."""
        gekozen = [self.paneel_id]
        for sleutel in ENTITEIT_OPTIES:
            waarde = self.optie.get(sleutel) or []
            gekozen += [waarde] if isinstance(waarde, str) else waarde
        register = er.async_get(self.hass)
        weg = [
            e
            for e in dict.fromkeys(gekozen)
            if self.hass.states.get(e) is None and register.async_get(e) is None
        ]
        apparaten = dr.async_get(self.hass)
        weg += [
            self._t("apparaat {id}", id=d)
            for d in self.optie.get(KNOPPEN) or []
            if apparaten.async_get(d) is None
        ]
        if not weg:
            ir.async_delete_issue(self.hass, DOMAIN, "ontbreekt")
            return
        _LOGGER.warning("Gekozen onderdelen bestaan niet: %s", ", ".join(weg))
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "ontbreekt",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="ontbreekt",
            translation_placeholders={"entiteiten": ", ".join(weg)},
        )

    # ---------- starten en stoppen ----------

    async def async_start(self) -> None:
        """Ga luisteren."""
        self._gestart = True
        self.paneel = _geldig(self.hass.states.get(self.paneel_id))
        if self._lampen_voor and self.paneel not in (None, AF):
            # Het alarm is tijdens een herstart geëindigd.
            self._taak(self._stop_alarm(self.paneel), "lampen terug")
        self._los.append(
            async_track_state_change_event(
                self.hass, [self.paneel_id], self._paneel_gewijzigd
            )
        )
        if personen := self.optie.get(PERSONEN):
            self._los.append(
                async_track_state_change_event(
                    self.hass, personen, self._personen_gewijzigd
                )
            )
            self._verwerk_personen()
        elif afwezig := self.optie.get(NIEMAND_THUIS):
            self._los.append(
                async_track_state_change_event(
                    self.hass, [afwezig], self._afwezig_gewijzigd
                )
            )
            self._verwerk_afwezig(_geldig(self.hass.states.get(afwezig)))
        if sensor := self.optie.get(OP_SENSOR):
            self._los.append(
                async_track_state_change_event(
                    self.hass, [sensor], self._opstaan_beweging
                )
            )
        if self.optie.get(ONTVANGERS):
            self._los.append(
                self.hass.bus.async_listen("telegram_callback", self._telegram_knop)
            )
        await self._koppel_knoppen()
        if knoppen := self.optie.get(KNOP_EVENTS):
            self._los.append(
                async_track_state_change_event(self.hass, knoppen, self._knop_event)
            )
        self._los.append(
            self.hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED, self._register_gewijzigd
            )
        )
        self._meld_ontbrekend()
        self._meld_proef()

    async def async_stop(self) -> None:
        """Stop met luisteren en laat geen sirene aan staan."""
        for los in self._los:
            los()
        self._los.clear()
        self._stop_weg()
        self._stop_opstaan()
        await self._stop_alarm(None)
        for taak in list(self._taken):
            taak.cancel()
        self._taken.clear()

    @callback
    def _register_gewijzigd(self, event: Event) -> None:
        if event.data["action"] in ("remove", "update"):
            self._meld_ontbrekend()

    @callback
    def _taak(self, coro: Any, naam: str) -> asyncio.Task[Any]:
        taak = self.hass.async_create_background_task(coro, f"{DOMAIN} {naam}")
        self._taken.add(taak)
        taak.add_done_callback(self._taken.discard)
        return taak

    # ---------- acties uitvoeren ----------

    async def _doe(
        self,
        domein: str,
        actie: str,
        data: dict[str, Any],
        oms: str | None = None,
        antwoord: bool = False,
    ) -> tuple[bool, Any]:
        """Voer een actie uit. Een fout stopt nooit de rest van de regel."""
        if oms:
            self._log(oms)
        if self.proef:
            return True, None
        try:
            resultaat = await self.hass.services.async_call(
                domein, actie, data, blocking=True, return_response=antwoord
            )
        except Exception as fout:  # noqa: BLE001
            # Nooit de data loggen: daar kan de alarmcode in staan.
            _LOGGER.warning("%s.%s mislukt: %s", domein, actie, type(fout).__name__)
            self._log("Mislukt: {actie}", actie=f"{domein}.{actie}")
            return False, None
        return True, resultaat

    async def _paneel_actie(self, actie: str, oms: str) -> None:
        data = {"entity_id": self.paneel_id}
        if code := self.entry.data.get(CODE):
            data["code"] = code
        await self._doe("alarm_control_panel", actie, data, oms)

    async def _wacht_op_paneel(self, klaar: Callable[[str | None], bool]) -> bool:
        """Controleer of het paneel echt is omgegaan (hooguit 2 seconden)."""
        if self.proef:
            return True
        for _ in range(8):
            if klaar(_geldig(self.hass.states.get(self.paneel_id))):
                return True
            await slaap(0.25)
        return False

    async def _uitschakelen(self, oms: str) -> bool:
        await self._paneel_actie("alarm_disarm", oms)
        gelukt = await self._wacht_op_paneel(lambda s: s == UIT)
        if not gelukt:
            self._log("Uitschakelen is niet gelukt. Klopt de alarmcode?")
        return gelukt

    def _is_telegram(self, ontvanger: str) -> bool:
        entry = er.async_get(self.hass).async_get(ontvanger)
        return entry is not None and entry.platform == "telegram_bot"

    def _tekst(self, sleutel: str, eigen: bool = True, **waarden: str | None) -> str:
        """Geef een berichttekst: die uit het menu, of anders de standaardtekst."""
        gewoon = standaard(self.hass.config.language, sleutel)
        tekst = str(self.optie.get(sleutel) or "").strip() if eigen else ""
        return vul_in(tekst or gewoon, waarden, self._t("onbekend"))[:3000]

    async def _doe_tekst(
        self, domein: str, actie: str, maak: Callable[[bool], dict[str, Any]]
    ) -> Any:
        """Stuur een bericht. Wordt een eigen tekst geweigerd, dan de standaardtekst."""
        antwoord = actie == "send_message" and domein == "telegram_bot"
        eigen, gewoon = maak(True), maak(False)
        gelukt, resultaat = await self._doe(domein, actie, eigen, antwoord=antwoord)
        if not gelukt and eigen != gewoon:
            gelukt, resultaat = await self._doe(
                domein, actie, gewoon, antwoord=antwoord
            )
            if gelukt:
                self._log("Eigen tekst geweigerd, standaardtekst gestuurd")
        return resultaat

    async def _stuur(
        self, sleutel: str, vraag: bool = False, **waarden: str | None
    ) -> list[dict]:
        """Stuur een bericht per ontvanger, zodat één fout de ander niet raakt.

        Alleen Telegram kent knoppen; de rest krijgt het bericht zonder vraag.
        """
        self._log(
            "Bericht: {tekst}",
            tekst=self._tekst(sleutel, **waarden).replace("\n", " "),
        )

        async def _een(ontvanger: str) -> list[dict]:
            telegram = self._is_telegram(ontvanger)

            def _maak(eigen: bool) -> dict[str, Any]:
                data: dict[str, Any] = {
                    "entity_id": [ontvanger],
                    "title": self._tekst(TITEL, eigen)[:100],
                    "message": self._tekst(sleutel, eigen, **waarden),
                }
                if not telegram:
                    return data
                # Zonder opmaak, anders weigert Telegram tekst met een los _ of *.
                data["parse_mode"] = "plain_text"
                if vraag:
                    data["message"] += "\n\n" + self._tekst(TEKST_VRAAG, eigen)
                    ja, nee = (
                        self._tekst(k, eigen).replace("\n", " ")[:40]
                        for k in (TEKST_JA, TEKST_NEE)
                    )
                    data["inline_keyboard"] = [[[ja, KNOP_JA], [nee, KNOP_NEE]]]
                return data

            antwoord = await self._doe_tekst(
                "telegram_bot" if telegram else "notify", "send_message", _maak
            )
            return list((antwoord or {}).get("chats", []))

        delen = await asyncio.gather(
            *(_een(o) for o in self.optie.get(ONTVANGERS) or [])
        )
        return [bericht for deel in delen for bericht in deel]

    # ---------- alarmpaneel ----------

    @callback
    def _paneel_gewijzigd(self, event: Event) -> None:
        oud, nieuw = event.data["old_state"], event.data["new_state"]
        oud_ruw = oud.state if oud else None
        nu = _geldig(nieuw)
        if nu is None:
            if self._alarm_taak:
                self._log("Alarmpaneel is niet bereikbaar, alarm gestopt")
                self._taak(self._stop_alarm(None), "stop")
            return
        if nu == oud_ruw:
            return
        vorig = self.paneel
        self.paneel = nu
        if nu != vorig:
            self._paneel_vorig = vorig
            self._paneel_sinds = self.hass.loop.time()

        if nu != self.nacht:
            self._stop_opstaan()

        if nu == AF:
            if oud_ruw is not None:
                self._start_alarm()
        elif vorig == AF or self._alarm_taak or self._lampen_voor:
            self._taak(self._stop_alarm(nu), "stop")

        if vorig is None or nu == vorig:
            return
        if nu == self.nacht:
            self._zet_ochtend(False)
        if nu == UIT:
            self._taak(self._sluit_vraag(), "vraag sluiten")
        if nu in STANDEN and self._mag_melden(MELD_STATUS):
            persoon, self._thuiskomer = self._thuiskomer, None
            self._taak(
                self._stuur(
                    TEKST_UIT if nu == UIT else TEKST_AAN,
                    tijd=dt_util.as_local(nieuw.last_changed).strftime("%H:%M"),
                    stand=self._t(STANDEN[nu]),
                    persoon=persoon if nu == UIT else None,
                ),
                "status",
            )

    def _mag_melden(self, sleutel: str) -> bool:
        return bool(self.optie.get(ONTVANGERS)) and bool(self.optie[sleutel])

    @callback
    def _zet_ochtend(self, aan: bool) -> None:
        if self.ochtend != aan:
            self.ochtend = aan
            self._bewaar()
            self._log("Ochtend actief aan" if aan else "Ochtend actief uit")

    # ---------- alarm gaat af ----------

    @callback
    def _start_alarm(self) -> None:
        if self._alarm_taak:
            self._alarm_taak.cancel()
        self._log("Alarm gaat af")
        self._alarm_echt = not self.proef
        if self._alarm_echt and not self._lampen_voor:
            # Een keer, voor de eerste knippering; niet opnieuw bij een herhaling.
            self._lampen_voor = self._lees_lampen()
        self._alarm_taak = self._taak(self._alarm(), "alarm")
        if self._mag_melden(VRAAG_UITZETTEN):
            self._taak(self._stel_vraag(), "vraag")

    async def _alarm(self) -> None:
        """Sirenes en lampen lopen los van elkaar en van Telegram."""
        await asyncio.gather(self._sirenes(), self._lampen_alarm())

    async def _volume(self, stand: str) -> None:
        if volumes := self.optie.get(VOLUMES):
            await self._doe(
                "select", "select_option", {"entity_id": volumes, "option": stand}
            )

    async def _sirene(self, actie: str) -> None:
        """Bedien de sirenes, per soort entiteit (siren of switch)."""
        per_domein: dict[str, list[str]] = {}
        for sirene in self.optie.get(SIRENES) or []:
            per_domein.setdefault(sirene.split(".")[0], []).append(sirene)
        await asyncio.gather(
            *(self._doe(d, actie, {"entity_id": e}) for d, e in per_domein.items())
        )

    async def _sirene_keer(self) -> None:
        await self._sirene("turn_on")
        await slaap(self.optie[SIRENE_AAN])
        await self._sirene("turn_off")
        await slaap(self.optie[SIRENE_UIT])

    async def _sirenes(self) -> None:
        if not self.optie.get(SIRENES):
            return
        opnieuw = self.hass.loop.time() + self.optie[HERHAAL_NA] * 60
        for stand, keer in (
            (self.optie[VOLUME_HARD], int(self.optie[KEER_HARD])),
            (self.optie[VOLUME_ZACHT], int(self.optie[KEER_ZACHT])),
        ):
            if not keer:
                continue
            self._log("Sirenes {keer} keer op volume {stand}", keer=keer, stand=stand)
            await self._volume(stand)
            for _ in range(keer):
                await self._sirene_keer()
        await slaap(max(0, opnieuw - self.hass.loop.time()))
        self._log("Alarm staat nog aan, sirenes blijven zacht herhalen")
        await self._volume(self.optie[VOLUME_ZACHT])
        while True:
            await self._sirene_keer()

    def _lampdoel(self, lampen: str, labels: str) -> dict[str, Any]:
        doel = {}
        if self.optie.get(lampen):
            doel["entity_id"] = self.optie[lampen]
        if self.optie.get(labels):
            doel["label_id"] = self.optie[labels]
        return doel

    @callback
    def _losse_lampen(self, doel: dict[str, Any]) -> set[str]:
        """Geef elke lamp van een keuze. Van een groep elk lid apart."""
        if not doel:
            return set()
        gekozen = async_extract_referenced_entity_ids(self.hass, TargetSelection(doel))
        wachtrij = list(gekozen.referenced | gekozen.indirectly_referenced)
        gezien: set[str] = set()
        los: set[str] = set()
        while wachtrij:
            lamp = wachtrij.pop()
            if lamp in gezien or not lamp.startswith("light."):
                continue
            gezien.add(lamp)
            if (state := self.hass.states.get(lamp)) is None:
                continue
            leden = state.attributes.get("entity_id")
            if isinstance(leden, (list, tuple, set, frozenset)) and leden:
                wachtrij.extend(leden)
            else:
                los.add(lamp)
        return los

    @callback
    def _lees_lampen(self) -> dict[str, dict[str, Any]]:
        """Leg vast hoe elke lamp er nu bij staat."""
        voor: dict[str, dict[str, Any]] = {}
        for lamp in self._losse_lampen(
            self._lampdoel(LAMPEN, LAMPLABELS)
        ) | self._losse_lampen(self._lampdoel(AAN_LAMPEN, AAN_LABELS)):
            state = self.hass.states.get(lamp)
            # Onbereikbaar: de stand is onbekend, dus straks uit.
            voor[lamp] = _lampstand(state) if state.state == "on" else {"aan": False}
        return voor

    async def _lampen_alarm(self) -> None:
        """Laat lampen knipperen en andere aan gaan zolang het alarm afgaat."""
        if self._lampen_voor:
            # Eerst bewaren, zodat ook een herstart de lampen kan terugzetten.
            try:
                await self._store.async_save(self._data())
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Stand van de lampen kon niet worden bewaard")
        await asyncio.gather(self._lampen_aan(), self._lampen_knipperen())

    async def _lampen_aan(self) -> None:
        """Zet de tweede groep aan. Wat al knippert, doet hier niet mee."""
        lampen = self._losse_lampen(
            self._lampdoel(AAN_LAMPEN, AAN_LABELS)
        ) - self._losse_lampen(self._lampdoel(LAMPEN, LAMPLABELS))
        if not lampen:
            return
        aan = {
            "entity_id": sorted(lampen),
            "brightness_pct": self.optie[AAN_HELDER],
            "transition": 0,
        }
        if self.optie[AAN_GEDRAG] == LAMP_VAST:
            aan["rgb_color"] = list(self.optie[AAN_KLEUR])
        await self._doe("light", "turn_on", aan, "Lampen gaan aan")

    async def _lampen_knipperen(self) -> None:
        if not (doel := self._lampdoel(LAMPEN, LAMPLABELS)):
            return
        aan = {
            **doel,
            "brightness_pct": self.optie[LAMP_HELDER],
            "rgb_color": list(self.optie[LAMP_KLEUR]),
            "transition": 0,
        }
        self._log("Lampen knipperen")
        while True:
            await self._doe("light", "turn_on", aan)
            await slaap(self.optie[KNIPPER])
            await self._doe("light", "turn_off", {**doel, "transition": 0})
            await slaap(self.optie[KNIPPER])

    async def _zet_lampen(self, lampen: dict[str, dict[str, Any]]) -> None:
        """Zet elke lamp zoals vastgelegd. Een fout bij een lamp raakt de rest niet."""
        uit = [lamp for lamp, stand in lampen.items() if not stand["aan"]]
        taken = [
            self._doe(
                "light", "turn_on", {"entity_id": lamp, "transition": 0, **stand["licht"]}
            )
            for lamp, stand in lampen.items()
            if stand["aan"]
        ]
        if uit:
            taken.append(
                self._doe("light", "turn_off", {"entity_id": uit, "transition": 0})
            )
        await asyncio.gather(*taken)

    async def _herstel_lampen(self, klaar: bool) -> None:
        """Zet de lampen terug naar hoe ze voor het alarm waren."""
        if not (voor := self._lampen_voor):
            return
        # Laat de laatste knippering eerst aankomen bij de lampen.
        await slaap(0.3)
        if self._alarm_taak:
            return
        self._log("Lampen terug naar hoe ze voor het alarm waren")
        await self._zet_lampen(voor)
        await slaap(2)
        if self._alarm_taak:
            # Het alarm gaat alweer af: de oude stand blijft gelden.
            return
        mis = {
            lamp: stand
            for lamp, stand in voor.items()
            if _geldig(self.hass.states.get(lamp)) == ("off" if stand["aan"] else "on")
        }
        if mis:
            await self._zet_lampen(mis)
        if klaar and not self._alarm_taak:
            self._lampen_voor = {}
            self._bewaar()

    async def _stop_alarm(self, stand: str | None) -> None:
        """Stop sirenes en lampen. Zonder stand is het alarm mogelijk niet voorbij."""
        taak, self._alarm_taak = self._alarm_taak, None
        if taak:
            taak.cancel()
            self._log("Sirenes en lampen stoppen")
            if self._alarm_echt and self.optie.get(SIRENES):
                await self._sirene("turn_off")
        await self._herstel_lampen(klaar=stand is not None)

    # ---------- uitzetten via Telegram ----------

    async def _open_sensoren(self) -> str | None:
        """Noem de sensoren die het alarm lieten afgaan, als het paneel dat meldt."""
        for poging in range(5):
            state = self.hass.states.get(self.paneel_id)
            # Alarmo meldt ze in open_sensors, soms net na het afgaan.
            if state is None or "open_sensors" not in state.attributes:
                return None
            if sensoren := state.attributes["open_sensors"]:
                if isinstance(sensoren, str):
                    sensoren = [sensoren]
                namen = [
                    s.name if (s := self.hass.states.get(str(e))) else str(e)
                    for e in sensoren
                ]
                return ", ".join(namen)
            if poging < 4:
                await slaap(0.25)
        return None

    async def _stel_vraag(self) -> None:
        tijd = dt_util.now().strftime("%H:%M")
        berichten = await self._stuur(
            TEKST_AF, vraag=True, tijd=tijd, sensor=await self._open_sensoren()
        )
        self._berichten = [
            {k: b[k] for k in ("message_id", "chat_id", "entity_id") if k in b}
            for b in berichten
        ]
        self._bewaar()
        if self.paneel == UIT:
            await self._sluit_vraag()

    async def _sluit_vraag(self, sleutel: str = TEKST_UITGEZET) -> None:
        """Vervang de vraag door de uitkomst; de knoppen verdwijnen."""
        berichten, self._berichten = self._berichten, []
        if not berichten:
            return
        self._bewaar()
        tijd = dt_util.now().strftime("%H:%M")
        for bericht in berichten:
            doel = (
                {"entity_id": [bericht["entity_id"]]}
                if "entity_id" in bericht
                else {"chat_id": bericht["chat_id"]}
            )

            def _maak(eigen: bool, doel=doel, bericht=bericht) -> dict[str, Any]:
                return {
                    **doel,
                    "message_id": bericht["message_id"],
                    "message": self._tekst(sleutel, eigen, tijd=tijd),
                    "parse_mode": "plain_text",
                }

            await self._doe_tekst("telegram_bot", "edit_message", _maak)

    @callback
    def _telegram_knop(self, event: Event) -> None:
        if self.proef or event.data.get("data") not in (KNOP_JA, KNOP_NEE):
            return
        self._taak(self._antwoord(event.data), "antwoord")

    async def _antwoord(self, data: dict[str, Any]) -> None:
        tijd = dt_util.now().strftime("%H:%M")

        async def _toon(tekst: str) -> None:
            vraag = {"callback_query_id": data["id"], "message": tekst[:180]}
            if bot := (data.get("bot") or {}).get("config_entry_id"):
                vraag["config_entry_id"] = bot
            await self._doe("telegram_bot", "answer_callback_query", vraag)

        if data["data"] == KNOP_NEE:
            self._log("Telegram: Nee, alarm blijft actief")
            await _toon(self._tekst(TEKST_BLIJFT, tijd=tijd))
            await self._sluit_vraag(TEKST_BLIJFT)
            return
        if await self._uitschakelen("Telegram: Ja, alarm uitschakelen"):
            await _toon(self._tekst(TEKST_UITGEZET, tijd=tijd))
        else:
            await _toon(self._t("⚠️ Uitzetten is niet gelukt"))

    # ---------- aanwezigheid ----------

    @callback
    def _afwezig_gewijzigd(self, event: Event) -> None:
        self._verwerk_afwezig(_geldig(event.data["new_state"]))

    @callback
    def _personen_gewijzigd(self, event: Event) -> None:
        nieuw = event.data["new_state"]
        if _geldig(nieuw) == STATE_HOME and self._afwezig == "on":
            self._thuiskomer = nieuw.name
        self._verwerk_personen()

    @callback
    def _stop_weg(self) -> None:
        if self._los_weg:
            self._los_weg()
            self._los_weg = None

    def _personen_afwezig(self) -> str | None:
        """Geef "off" als er iemand thuis is, "on" als iedereen zeker weg is."""
        standen = [
            _geldig(self.hass.states.get(p)) for p in self.optie.get(PERSONEN) or []
        ]
        if STATE_HOME in standen:
            return "off"
        # Een onbekende locatie telt niet als weg.
        return None if None in standen else "on"

    @callback
    def _verwerk_personen(self) -> None:
        """Thuis telt meteen, weg pas na de wachttijd (tegen GPS-sprongen)."""
        nu = self._personen_afwezig()
        if nu != "on" or self._afwezig in (None, "on"):
            self._stop_weg()
            self._verwerk_afwezig(nu)
            return
        if self._los_weg:
            return

        @callback
        def _klaar(_nu: datetime) -> None:
            self._los_weg = None
            self._verwerk_afwezig(self._personen_afwezig())

        self._los_weg = async_call_later(self.hass, self.optie[WEG_NA] * 60, _klaar)

    def _zeker_thuis(self) -> bool:
        """Is er iemand thuis? Zonder instelling wordt dat aangenomen."""
        if self.optie.get(PERSONEN):
            return self._afwezig == "off"
        afwezig = self.optie.get(NIEMAND_THUIS)
        return not afwezig or _geldig(self.hass.states.get(afwezig)) == "off"

    @callback
    def _verwerk_afwezig(self, nu: str | None) -> None:
        if nu not in ("on", "off") or nu == self._afwezig:
            # Even onbereikbaar en daarna hetzelfde telt niet als verandering.
            return
        vorig, self._afwezig = self._afwezig, nu
        self._bewaar()
        if vorig is None:
            return
        if nu == "on":
            self._taak(
                self._paneel_actie("alarm_arm_away", "Iedereen is weg: alarm aan"),
                "weg",
            )
        else:
            self._taak(self._kom_thuis(), "thuis")

    async def _kom_thuis(self) -> None:
        # Bij succes wist de statusmelding de naam; die kan iets later komen.
        if not await self._uitschakelen("Er is iemand thuis: alarm uit"):
            self._thuiskomer = None

    # ---------- opstaan ----------

    @callback
    def _opstaan_beweging(self, event: Event) -> None:
        oud, nieuw = event.data["old_state"], event.data["new_state"]
        if _geldig(nieuw) != "on" or (oud and oud.state == "on"):
            return
        if self.paneel != self.nacht:
            return
        if not self._zeker_thuis():
            return
        vanaf = dt_util.parse_time(self.optie[OP_VANAF])
        tot = dt_util.parse_time(self.optie[OP_TOT])
        if not in_tijdvak(dt_util.now().time(), vanaf, tot):
            return
        self._slim_opstaan()
        if self._los_opstaan:
            return

        beweging = self.optie.get(OP_BEVESTIGING) or []
        grenzen = {
            self.optie[e]: float(self.optie[g])
            for e, g in ((OP_WAARDE_1, OP_GRENS_1), (OP_WAARDE_2, OP_GRENS_2))
            if self.optie.get(e) and self.optie.get(g) is not None
        }
        # Een meting telt pas als hij tijdens het wachten over de grens gaat.
        boven = {
            e: (_getal(self.hass.states.get(e)) or float("-inf")) > g
            for e, g in grenzen.items()
        }

        @callback
        def _bevestigd(bron: Event) -> None:
            entiteit = bron.data["entity_id"]
            was, nu = bron.data["old_state"], bron.data["new_state"]
            if entiteit in grenzen:
                if (waarde := _getal(nu)) is None:
                    return
                eerder, boven[entiteit] = boven[entiteit], waarde > grenzen[entiteit]
                if eerder or not boven[entiteit]:
                    return
            elif _geldig(nu) != "on" or (was and was.state == "on"):
                return
            self._stop_opstaan()
            if self.paneel == self.nacht:
                self._taak(self._opgestaan(), "opstaan")

        @callback
        def _te_laat(_nu: datetime) -> None:
            self._los_opstaan.remove(klok)
            for los in self._los_opstaan:
                los()
            self._los_opstaan = []
            self._log("Geen verdere beweging, alarm blijft aan")

        self._log("Beweging bij het opstaan, wacht op bevestiging")
        klok = async_call_later(
            self.hass, self.optie[OP_WACHTTIJD] * 60, _te_laat
        )
        self._los_opstaan = [
            klok,
            async_track_state_change_event(
                self.hass, [*beweging, *grenzen], _bevestigd
            ),
        ]

    @callback
    def _stop_opstaan(self) -> None:
        for los in (*self._los_opstaan, *self._los_slim):
            los()
        self._los_opstaan = []
        self._los_slim = []

    @callback
    def _slim_opstaan(self) -> None:
        """Beweging zonder toiletbezoek telt later in de ochtend als opstaan."""
        toiletten = self.optie.get(OP_TOILET) or []
        if not toiletten or self._los_slim:
            return
        vanaf = dt_util.parse_time(self.optie[OP_SLIM_VANAF])
        tot = dt_util.parse_time(self.optie[OP_TOT])
        if not in_tijdvak(dt_util.now().time(), vanaf, tot):
            return
        nu = dt_util.utcnow()

        def _stil(entiteit: str, duur: timedelta) -> bool:
            # Een sensor die het niet doet, bewijst niet dat het stil is.
            state = self.hass.states.get(entiteit)
            return _geldig(state) == "off" and nu - state.last_changed >= duur

        if not all(_stil(e, TOILET_NA) for e in toiletten):
            return
        if not all(_stil(e, ELDERS_STIL) for e in self.optie.get(OP_BEVESTIGING) or []):
            return

        @callback
        def _klaar(_nu: datetime) -> None:
            self._los_slim.remove(klok)
            stil = all(_geldig(self.hass.states.get(e)) == "off" for e in toiletten)
            self._stop_slim()
            if stil and self.paneel == self.nacht:
                self._stop_opstaan()
                self._taak(self._opgestaan(), "opstaan")

        @callback
        def _toilet(bron: Event) -> None:
            if _geldig(bron.data["new_state"]) != "off":
                self._stop_slim()
                self._log("Toiletbezoek, telt niet als opstaan")

        klok = async_call_later(self.hass, self.optie[OP_TOILET_WACHT], _klaar)
        self._los_slim = [
            klok,
            async_track_state_change_event(self.hass, toiletten, _toilet),
        ]

    @callback
    def _stop_slim(self) -> None:
        for los in self._los_slim:
            los()
        self._los_slim = []

    async def _opgestaan(self) -> None:
        self._zet_ochtend(True)
        gelukt = await self._uitschakelen("Opstaan herkend: alarm uit")
        if gelukt and self._mag_melden(MELD_OPSTAAN):
            await self._stuur(TEKST_OPSTAAN, tijd=dt_util.now().strftime("%H:%M"))

    # ---------- schakelaar ----------

    async def _koppel_knoppen(self) -> None:
        """Koppel enkel, dubbel en lang indrukken van elke schakelaar."""
        for apparaat in self.optie.get(KNOPPEN) or []:
            for druk in ("single", "double", "hold"):
                try:
                    config = await async_validate_trigger_config(
                        self.hass,
                        cv.TRIGGER_SCHEMA(
                            [
                                {
                                    "trigger": "device",
                                    "domain": "mqtt",
                                    "device_id": apparaat,
                                    "type": "action",
                                    "subtype": druk,
                                }
                            ]
                        ),
                    )
                    los = await async_initialize_triggers(
                        self.hass,
                        config,
                        self._maak_knop(druk),
                        DOMAIN,
                        "Schakelaar",
                        lambda niveau, bericht, **kw: _LOGGER.log(
                            niveau, bericht, **kw
                        ),
                    )
                except Exception as fout:  # noqa: BLE001
                    _LOGGER.error("Schakelaar %s (%s): %s", apparaat, druk, fout)
                    self._log("Schakelaar koppelen mislukt ({druk})", druk=druk)
                    continue
                if los:
                    self._los.append(los)

    @callback
    def _knop_event(self, event: Event) -> None:
        """Een knop als event-entiteit, bijvoorbeeld van Hue, Shelly of ZHA."""
        oud, nieuw = event.data["old_state"], event.data["new_state"]
        if oud is None or oud.state == STATE_UNAVAILABLE or _geldig(nieuw) is None:
            # Terug na een storing of herstart is geen druk op de knop.
            return
        if oud.state == nieuw.state:
            return
        soorten = nieuw.attributes.get("event_types") or []
        soort = nieuw.attributes.get("event_type")
        for druk, namen in KNOP_NAMEN.items():
            # Een knop kan meer meldingen per druk geven; alleen de beste telt.
            beste = next((n for n in namen if n in soorten), None)
            if beste is None or soort != beste:
                continue
            if beste == "multi_press" and nieuw.attributes.get("press_count", 2) != 2:
                continue
            self._maak_knop(druk)({})
            return

    def _maak_knop(self, druk: str) -> Callable[..., None]:
        @callback
        def _gedrukt(_variabelen: dict[str, Any], _context: Any = None) -> None:
            if self._knop_bezig:
                return
            stand = self.paneel
            if (
                self.proef
                and self._paneel_vorig
                and self.hass.loop.time() - self._paneel_sinds < 1
            ):
                # Tijdens de proef kan de oude regel net iets sneller zijn.
                stand = self._paneel_vorig
            self._knop_bezig = True
            self._taak(self._knop(druk, stand), "schakelaar")

        return _gedrukt

    async def _lamp(self, actie: str, oms: str | None = None, **data: Any) -> None:
        if lamp := self.optie.get(KNOP_LAMP):
            await self._doe("light", actie, {"entity_id": lamp, **data}, oms)

    async def _knop(self, druk: str, stand: str | None) -> None:
        try:
            if druk == "single":
                await self._lamp(
                    "toggle",
                    "Schakelaar: lamp aan of uit",
                    color_temp_kelvin=int(self.optie[KNOP_KELVIN]),
                    brightness_pct=self.optie[KNOP_HELDER],
                )
            elif druk == "double":
                await self._lamp(
                    "turn_on",
                    "Schakelaar: lamp gedimd aan",
                    brightness_pct=self.optie[KNOP_DIM],
                )
            elif stand == UIT:
                await self._naar_bed()
            else:
                await self._uitschakelen("Schakelaar lang ingedrukt: alarm uit")
                if stand != AF:
                    # Na een alarm gaan de lampen terug, dus geen kleur tonen.
                    await self._toon_kleur("red")
        finally:
            self._knop_bezig = False

    async def _toon_kleur(self, kleur: str) -> None:
        await self._lamp("turn_on", color_name=kleur, brightness_pct=100)
        await slaap(3)
        await self._lamp("turn_off")

    async def _naar_bed(self) -> None:
        await self._paneel_actie(
            NACHTSTANDEN[self.nacht],
            "Schakelaar lang ingedrukt: alarm aan voor de nacht",
        )
        gelukt = await self._wacht_op_paneel(lambda s: s not in (UIT, None))
        if not gelukt:
            self._log("Inschakelen is niet gelukt, lamp wordt oranje")
        await self._toon_kleur("green" if gelukt else "orange")
        if lampen := self.optie.get(KNOP_LAMPEN_UIT):
            await self._doe(
                "light", "turn_off", {"entity_id": lampen}, "Schakelaar: lampen uit"
            )
        for slot in self.optie.get(KNOP_SLOTEN) or []:
            if _geldig(self.hass.states.get(slot)) == "unlocked":
                self._log("Schakelaar: {slot} op slot", slot=slot)
                await self._doe("lock", "lock", {"entity_id": slot})
