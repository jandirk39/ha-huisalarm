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
from homeassistant.helpers.trigger import (
    async_initialize_triggers,
    async_validate_trigger_config,
)
from homeassistant.util import dt as dt_util

from .const import (
    CODE,
    DOMAIN,
    ENTITEIT_OPTIES,
    HERHAAL_NA,
    KEER_HARD,
    KEER_ZACHT,
    KNIPPER,
    KNOP_DIM,
    KNOP_HELDER,
    KNOP_JA,
    KNOP_KELVIN,
    KNOP_LAMP,
    KNOP_LAMPEN_UIT,
    KNOP_NEE,
    KNOP_SLOTEN,
    KNOPPEN,
    LAMPEN,
    LAMPLABELS,
    MELD_OPSTAAN,
    MELD_STATUS,
    NA_HELDERHEID,
    NA_KELVIN,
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
    VOLUME_HARD,
    VOLUME_ZACHT,
    VOLUMES,
    VRAAG_UITZETTEN,
    WEG_NA,
)

_LOGGER = logging.getLogger(__name__)

ONGELDIG = (None, STATE_UNAVAILABLE, STATE_UNKNOWN)
AF = "triggered"
UIT = "disarmed"
THUIS = "armed_home"
WEG = "armed_away"

# Apart, zodat de tests de tijd kunnen versnellen.
slaap = asyncio.sleep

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

        self.laatste = "Nog niets gedaan"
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
        self._knop_bezig = False
        self._einde_tekst: str | None = None

    # ---------- opslag en entiteiten ----------

    async def async_laad(self) -> None:
        """Haal op wat een herstart moet overleven."""
        data = await self._store.async_load() or {}
        self.proef = data.get("proef", True)
        self.ochtend = data.get("ochtend", False)
        self._afwezig = data.get("afwezig")
        self._berichten = data.get("berichten", [])

    async def async_verwijder(self) -> None:
        """Verwijder de opslag en de meldingen."""
        await self._store.async_remove()
        for issue in ("proef", "ontbreekt"):
            ir.async_delete_issue(self.hass, DOMAIN, issue)

    @callback
    def _bewaar(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "proef": self.proef,
                "ochtend": self.ochtend,
                "afwezig": self._afwezig,
                "berichten": self._berichten,
            },
            1,
        )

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
    def _log(self, tekst: str) -> None:
        """Leg vast wat er gebeurt, zichtbaar in de sensor."""
        if self.proef:
            tekst = f"[proef] {tekst}"
        _LOGGER.info(tekst)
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
            f"apparaat {d}"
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
            self._log(f"Mislukt: {domein}.{actie}")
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

    async def _stuur(self, tekst: str, extra: dict[str, Any], oms: str) -> list[dict]:
        """Stuur een bericht per ontvanger, zodat één fout de ander niet raakt."""
        self._log(oms)

        async def _een(ontvanger: str) -> list[dict]:
            _, antwoord = await self._doe(
                "telegram_bot",
                "send_message",
                {"entity_id": [ontvanger], "message": tekst, **extra},
                antwoord=True,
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

        if nu != THUIS:
            self._stop_opstaan()

        if nu == AF:
            if oud_ruw is not None:
                self._start_alarm()
        elif vorig == AF or self._alarm_taak:
            self._taak(self._stop_alarm(nu), "stop")

        if vorig is None or nu == vorig:
            return
        if nu == THUIS:
            self._zet_ochtend(False)
        if nu == UIT:
            self._taak(self._sluit_vraag(), "vraag sluiten")
        if nu in (UIT, THUIS, WEG) and self._mag_melden(MELD_STATUS):
            tijd = dt_util.as_local(nieuw.last_changed).strftime("%H:%M")
            tekst = (
                f"🔓 Het alarm is uitgeschakeld om {tijd}."
                if nu == UIT
                else f"🔒 Het alarm is ingeschakeld om {tijd}."
            )
            self._taak(
                self._stuur(
                    tekst,
                    {"title": "Home Assistant Notificatie"},
                    f"Telegram: {tekst}",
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
            self._log(f"Ochtend actief {'aan' if aan else 'uit'}")

    # ---------- alarm gaat af ----------

    @callback
    def _start_alarm(self) -> None:
        if self._alarm_taak:
            self._alarm_taak.cancel()
        self._log("Alarm gaat af")
        self._einde_tekst = None
        self._alarm_echt = not self.proef
        self._alarm_taak = self._taak(self._alarm(), "alarm")
        if self._mag_melden(VRAAG_UITZETTEN):
            self._taak(self._stel_vraag(), "vraag")

    async def _alarm(self) -> None:
        """Sirenes en lampen lopen los van elkaar en van Telegram."""
        await asyncio.gather(self._sirenes(), self._knipper())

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
            self._log(f"Sirenes {keer} keer op volume {stand}")
            await self._volume(stand)
            for _ in range(keer):
                await self._sirene_keer()
        await slaap(max(0, opnieuw - self.hass.loop.time()))
        self._log("Alarm staat nog aan, sirenes blijven zacht herhalen")
        await self._volume(self.optie[VOLUME_ZACHT])
        while True:
            await self._sirene_keer()

    def _lampdoel(self) -> dict[str, Any]:
        doel = {}
        if self.optie.get(LAMPEN):
            doel["entity_id"] = self.optie[LAMPEN]
        if self.optie.get(LAMPLABELS):
            doel["label_id"] = self.optie[LAMPLABELS]
        return doel

    async def _knipper(self) -> None:
        if not (doel := self._lampdoel()):
            return
        self._log("Lampen knipperen rood")
        while True:
            await self._doe(
                "light",
                "turn_on",
                {**doel, "color_name": "red", "brightness_pct": 100, "transition": 0},
            )
            await slaap(self.optie[KNIPPER])
            await self._doe("light", "turn_off", {**doel, "transition": 0})
            await slaap(self.optie[KNIPPER])

    async def _stop_alarm(self, stand: str | None) -> None:
        """Stop sirenes en lampen. Na uitschakelen gaan de lampen warm aan."""
        if (taak := self._alarm_taak) is None:
            return
        self._alarm_taak = None
        taak.cancel()
        self._log("Sirenes uit, lampen stoppen met knipperen")
        if not self._alarm_echt:
            return
        taken = []
        if self.optie.get(SIRENES):
            taken.append(self._sirene("turn_off"))
        doel = self._lampdoel()
        if doel:
            taken.append(self._doe("light", "turn_off", {**doel, "transition": 0}))
        await asyncio.gather(*taken)
        if doel and stand == UIT:
            await slaap(0.3)
            await self._doe(
                "light",
                "turn_on",
                {
                    **doel,
                    "color_temp_kelvin": int(self.optie[NA_KELVIN]),
                    "brightness_pct": self.optie[NA_HELDERHEID],
                    "transition": 0,
                },
            )

    # ---------- uitzetten via Telegram ----------

    async def _stel_vraag(self) -> None:
        berichten = await self._stuur(
            "Het alarm is afgegaan, wil je het uitzetten?",
            {
                "title": "Home Assistant Alert!!!",
                "inline_keyboard": [[["Ja", KNOP_JA], ["Nee", KNOP_NEE]]],
            },
            "Telegram: vraag of het alarm uit moet",
        )
        self._berichten = [
            {k: b[k] for k in ("message_id", "chat_id", "entity_id") if k in b}
            for b in berichten
        ]
        self._bewaar()
        if self.paneel == UIT:
            await self._sluit_vraag()

    async def _sluit_vraag(self, tekst: str | None = None) -> None:
        """Vervang de vraag door de uitkomst; de knoppen verdwijnen."""
        berichten, self._berichten = self._berichten, []
        if not berichten:
            return
        self._bewaar()
        tekst = tekst or self._einde_tekst or "✅ Alarm is uitgezet"
        self._einde_tekst = None
        for bericht in berichten:
            doel = (
                {"entity_id": [bericht["entity_id"]]}
                if "entity_id" in bericht
                else {"chat_id": bericht["chat_id"]}
            )
            await self._doe(
                "telegram_bot",
                "edit_message",
                {**doel, "message_id": bericht["message_id"], "message": tekst},
            )

    @callback
    def _telegram_knop(self, event: Event) -> None:
        if self.proef or event.data.get("data") not in (KNOP_JA, KNOP_NEE):
            return
        self._taak(self._antwoord(event.data), "antwoord")

    async def _antwoord(self, data: dict[str, Any]) -> None:
        async def _toon(tekst: str) -> None:
            vraag = {"callback_query_id": data["id"], "message": tekst}
            if bot := (data.get("bot") or {}).get("config_entry_id"):
                vraag["config_entry_id"] = bot
            await self._doe("telegram_bot", "answer_callback_query", vraag)

        if data["data"] == KNOP_NEE:
            self._log("Telegram: Nee, alarm blijft actief")
            await _toon("Alarm blijft actief")
            await self._sluit_vraag(
                "❌ Alarm blijft actief (niet uitgezet via Telegram)"
            )
            return
        self._einde_tekst = "✅ Alarm is uitgezet via Telegram"
        if await self._uitschakelen("Telegram: Ja, alarm uitschakelen"):
            await _toon("✅ Alarm is uitgezet")
        else:
            self._einde_tekst = None
            await _toon("⚠️ Uitzetten is niet gelukt")

    # ---------- aanwezigheid ----------

    @callback
    def _afwezig_gewijzigd(self, event: Event) -> None:
        self._verwerk_afwezig(_geldig(event.data["new_state"]))

    @callback
    def _personen_gewijzigd(self, _event: Event) -> None:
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
            self._taak(self._uitschakelen("Er is iemand thuis: alarm uit"), "thuis")

    # ---------- opstaan ----------

    @callback
    def _opstaan_beweging(self, event: Event) -> None:
        oud, nieuw = event.data["old_state"], event.data["new_state"]
        if _geldig(nieuw) != "on" or (oud and oud.state == "on"):
            return
        if self.paneel != THUIS:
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
            if self.optie.get(e)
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
            if self.paneel == THUIS:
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
            if stil and self.paneel == THUIS:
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
            await self._stuur(
                "🔓 Alarm automatisch uitgeschakeld, want er is iemand opgestaan.",
                {},
                "Telegram: uitgeschakeld door opstaan",
            )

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
                    self._log(f"Schakelaar koppelen mislukt ({druk})")
                    continue
                if los:
                    self._los.append(los)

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
                await self._toon_kleur("red")
        finally:
            self._knop_bezig = False

    async def _toon_kleur(self, kleur: str) -> None:
        await self._lamp("turn_on", color_name=kleur, brightness_pct=100)
        await slaap(3)
        await self._lamp("turn_off")

    async def _naar_bed(self) -> None:
        await self._paneel_actie(
            "alarm_arm_home", "Schakelaar lang ingedrukt: alarm aan (thuis)"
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
                await self._doe(
                    "lock", "lock", {"entity_id": slot}, f"Schakelaar: {slot} op slot"
                )
