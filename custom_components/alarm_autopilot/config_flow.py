"""Het configuratiemenu."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import selector as s

from . import const as c
from .teksten import BERICHTEN, standaard


def _entiteit(domein: str | list[str], meer: bool = False, **filter_: Any) -> Any:
    return s.EntitySelector(
        s.EntitySelectorConfig(
            filter=[{"domain": domein, **filter_}], multiple=meer
        )
    )


def _getal(laag: float, hoog: float, stap: float = 1, eenheid: str = "") -> Any:
    config: dict[str, Any] = {
        "min": laag,
        "max": hoog,
        "step": stap,
        "mode": s.NumberSelectorMode.BOX,
    }
    if eenheid:
        config["unit_of_measurement"] = eenheid
    return s.NumberSelector(s.NumberSelectorConfig(**config))


VOLUME = s.SelectSelector(
    s.SelectSelectorConfig(
        options=["low", "medium", "high", "max"],
        custom_value=True,
        mode=s.SelectSelectorMode.DROPDOWN,
    )
)
NACHT_VELD = s.SelectSelector(
    s.SelectSelectorConfig(
        options=list(c.NACHTSTANDEN),
        translation_key=c.NACHT,
        mode=s.SelectSelectorMode.LIST,
    )
)
REGEL = s.TextSelector()
TEKST = s.TextSelector(s.TextSelectorConfig(multiline=True))
CODE_VELD = s.TextSelector(s.TextSelectorConfig(type=s.TextSelectorType.PASSWORD))

BEWEGING = ["motion", "occupancy", "presence"]
OPENING = ["door", "window", "opening"]
# Een deurbelgong kan niet uit en maakt geen alarmgeluid, dus die staat er niet bij.
SIRENE = s.EntitySelector(
    s.EntitySelectorConfig(
        filter=[
            {
                "domain": "siren",
                "supported_features": ["siren.SirenEntityFeature.TURN_OFF"],
            },
            {"domain": "switch"},
        ],
        multiple=True,
    )
)
BEWEEGSENSOR = _entiteit("binary_sensor", True, device_class=BEWEGING)

# Per scherm de velden. Wat in STANDAARD staat is verplicht en vooraf ingevuld,
# de rest mag leeg blijven. Een leeg onderdeel doet niets.
ONDERDELEN: dict[str, dict[str, Any]] = {
    "aanwezigheid": {
        c.PERSONEN: _entiteit("person", True),
        c.WEG_NA: _getal(0, 60, 1, "min"),
        c.NIEMAND_THUIS: _entiteit(["switch", "input_boolean", "binary_sensor"]),
    },
    "opstaan": {
        c.OP_SENSOR: _entiteit("binary_sensor", device_class=BEWEGING),
        c.OP_BEVESTIGING: _entiteit(
            "binary_sensor", True, device_class=[*BEWEGING, *OPENING]
        ),
        c.OP_WACHTTIJD: _getal(1, 120, 1, "min"),
        c.OP_VANAF: s.TimeSelector(),
        c.OP_TOT: s.TimeSelector(),
    },
    "opstaan_toilet": {
        c.OP_TOILET: BEWEEGSENSOR,
        c.OP_SLIM_VANAF: s.TimeSelector(),
        c.OP_TOILET_WACHT: _getal(3, 60, 1, "s"),
    },
    "opstaan_meting": {
        c.OP_WAARDE_1: _entiteit(["sensor", "input_number"]),
        c.OP_GRENS_1: _getal(-1000, 100000, 0.1),
        c.OP_WAARDE_2: _entiteit(["sensor", "input_number"]),
        c.OP_GRENS_2: _getal(-1000, 100000, 0.1),
    },
    "sirenes": {
        c.SIRENES: SIRENE,
        c.VOLUMES: _entiteit("select", True),
        c.VOLUME_HARD: VOLUME,
        c.KEER_HARD: _getal(0, 50, 1, "×"),
        c.VOLUME_ZACHT: VOLUME,
        c.KEER_ZACHT: _getal(0, 50, 1, "×"),
        c.SIRENE_AAN: _getal(1, 300, 1, "s"),
        c.SIRENE_UIT: _getal(1, 300, 1, "s"),
        c.HERHAAL_NA: _getal(1, 240, 1, "min"),
    },
    "lampen": {
        c.LAMPEN: _entiteit("light", True),
        c.LAMPLABELS: s.LabelSelector(s.LabelSelectorConfig(multiple=True)),
        c.LAMP_KLEUR: s.ColorRGBSelector(),
        c.LAMP_HELDER: _getal(1, 100, 1, "%"),
        c.KNIPPER: _getal(0.3, 10, 0.1, "s"),
    },
    "lampen_aan": {
        c.AAN_LAMPEN: _entiteit("light", True),
        c.AAN_LABELS: s.LabelSelector(s.LabelSelectorConfig(multiple=True)),
        c.AAN_GEDRAG: s.SelectSelector(
            s.SelectSelectorConfig(
                options=[c.LAMP_WIT, c.LAMP_VAST],
                translation_key=c.AAN_GEDRAG,
                mode=s.SelectSelectorMode.LIST,
            )
        ),
        c.AAN_KLEUR: s.ColorRGBSelector(),
        c.AAN_HELDER: _getal(1, 100, 1, "%"),
    },
    "berichten": {
        c.ONTVANGERS: _entiteit("notify", True),
        c.VRAAG_UITZETTEN: s.BooleanSelector(),
        c.MELD_STATUS: s.BooleanSelector(),
        c.MELD_OPSTAAN: s.BooleanSelector(),
    },
    "teksten": {
        c.TITEL: REGEL,
        c.TEKST_AF: TEKST,
        c.TEKST_VRAAG: REGEL,
        c.TEKST_JA: REGEL,
        c.TEKST_NEE: REGEL,
        c.TEKST_UITGEZET: REGEL,
        c.TEKST_BLIJFT: REGEL,
        c.TEKST_AAN: TEKST,
        c.TEKST_UIT: TEKST,
        c.TEKST_OPSTAAN: TEKST,
    },
    "schakelaar": {
        c.KNOPPEN: s.DeviceSelector(
            s.DeviceSelectorConfig(filter=[{"integration": "mqtt"}], multiple=True)
        ),
        c.KNOP_EVENTS: _entiteit("event", True, device_class="button"),
        c.KNOP_LAMP: _entiteit("light", True),
        c.KNOP_KELVIN: _getal(1500, 9000, 1, "K"),
        c.KNOP_HELDER: _getal(1, 100, 1, "%"),
        c.KNOP_DIM: _getal(1, 100, 1, "%"),
        c.KNOP_LAMPEN_UIT: _entiteit("light", True),
        c.KNOP_SLOTEN: _entiteit("lock", True),
    },
}
VOLGORDE = list(ONDERDELEN)


def _schema(onderdeel: str, huidig: dict[str, Any], taal: str) -> vol.Schema:
    velden = {}
    for sleutel, kiezer in ONDERDELEN[onderdeel].items():
        if sleutel in c.STANDAARD:
            veld = vol.Required(
                sleutel, default=huidig.get(sleutel, c.STANDAARD[sleutel])
            )
        else:
            waarde = huidig.get(sleutel)
            if sleutel in BERICHTEN:
                waarde = waarde or standaard(taal, sleutel)
            veld = vol.Optional(sleutel, description={"suggested_value": waarde})
        velden[veld] = kiezer
    return vol.Schema(velden)


def _schoon(invoer: dict[str, Any], taal: str) -> dict[str, Any]:
    """Bewaar een berichttekst alleen als die echt is aangepast."""
    return {
        k: v
        for k, v in invoer.items()
        if k not in BERICHTEN or (v.strip() and v.strip() != standaard(taal, k))
    }


def _fouten(onderdeel: str, invoer: dict[str, Any]) -> dict[str, str]:
    if (
        onderdeel == "aanwezigheid"
        and invoer.get(c.PERSONEN)
        and invoer.get(c.NIEMAND_THUIS)
    ):
        return {c.NIEMAND_THUIS: "kies_een"}
    if (
        onderdeel == "opstaan"
        and invoer.get(c.OP_SENSOR)
        and not invoer.get(c.OP_BEVESTIGING)
    ):
        return {c.OP_BEVESTIGING: "geen_bevestiging"}
    if onderdeel == "opstaan_meting":
        for waarde, grens in (
            (c.OP_WAARDE_1, c.OP_GRENS_1),
            (c.OP_WAARDE_2, c.OP_GRENS_2),
        ):
            if invoer.get(waarde) and invoer.get(grens) is None:
                return {grens: "geen_grens"}
    if (
        onderdeel == "schakelaar"
        and (invoer.get(c.KNOPPEN) or invoer.get(c.KNOP_EVENTS))
        and not invoer.get(c.KNOP_LAMP)
    ):
        return {c.KNOP_LAMP: "geen_lamp"}
    return {}


class AutopilotConfigFlow(ConfigFlow, domain=c.DOMAIN):
    """Eerste keer instellen: alle onderdelen na elkaar."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Begin leeg."""
        self._basis: dict[str, Any] = {}
        self._opties: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AutopilotOptionsFlow:
        """Menu om later iets te wijzigen."""
        return AutopilotOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Alarmpaneel en code."""
        if user_input is not None:
            self._basis = user_input
            return await self.async_step_aanwezigheid()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(c.PANEEL): _entiteit("alarm_control_panel"),
                    vol.Optional(c.CODE): CODE_VELD,
                    vol.Required(c.NACHT, default="armed_home"): NACHT_VELD,
                }
            ),
        )

    async def _stap(
        self, onderdeel: str, invoer: dict[str, Any] | None
    ) -> ConfigFlowResult:
        fouten = _fouten(onderdeel, invoer) if invoer is not None else {}
        if invoer is None or fouten:
            return self.async_show_form(
                step_id=onderdeel,
                data_schema=_schema(
                    onderdeel, invoer or {}, self.hass.config.language
                ),
                errors=fouten,
                last_step=onderdeel == VOLGORDE[-1],
            )
        self._opties.update(_schoon(invoer, self.hass.config.language))
        volgende = VOLGORDE.index(onderdeel) + 1
        if volgende < len(VOLGORDE):
            return await self._stap(VOLGORDE[volgende], None)
        return self.async_create_entry(
            title="Alarm Autopilot", data=self._basis, options=self._opties
        )

    async def async_step_aanwezigheid(self, user_input=None) -> ConfigFlowResult:
        """Wie is er thuis."""
        return await self._stap("aanwezigheid", user_input)

    async def async_step_opstaan(self, user_input=None) -> ConfigFlowResult:
        """Uit bij opstaan."""
        return await self._stap("opstaan", user_input)

    async def async_step_opstaan_toilet(self, user_input=None) -> ConfigFlowResult:
        """Slimmer met een toiletsensor."""
        return await self._stap("opstaan_toilet", user_input)

    async def async_step_opstaan_meting(self, user_input=None) -> ConfigFlowResult:
        """Metingen als extra teken."""
        return await self._stap("opstaan_meting", user_input)

    async def async_step_sirenes(self, user_input=None) -> ConfigFlowResult:
        """Sirenes bij alarm."""
        return await self._stap("sirenes", user_input)

    async def async_step_lampen(self, user_input=None) -> ConfigFlowResult:
        """Lampen die knipperen bij alarm."""
        return await self._stap("lampen", user_input)

    async def async_step_lampen_aan(self, user_input=None) -> ConfigFlowResult:
        """Lampen die alleen aan gaan bij alarm."""
        return await self._stap("lampen_aan", user_input)

    async def async_step_berichten(self, user_input=None) -> ConfigFlowResult:
        """Berichten."""
        return await self._stap("berichten", user_input)

    async def async_step_teksten(self, user_input=None) -> ConfigFlowResult:
        """Eigen berichtteksten."""
        return await self._stap("teksten", user_input)

    async def async_step_schakelaar(self, user_input=None) -> ConfigFlowResult:
        """Schakelaar bij het bed."""
        return await self._stap("schakelaar", user_input)


class AutopilotOptionsFlow(OptionsFlowWithReload):
    """Later wijzigen: kies één onderdeel uit een menu."""

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        """Toon het menu."""
        return self.async_show_menu(step_id="init", menu_options=["basis", *VOLGORDE])

    async def async_step_basis(self, user_input=None) -> ConfigFlowResult:
        """Alarmpaneel en code. Een leeg codeveld laat de oude code staan."""
        entry = self.config_entry
        if user_input is not None:
            nieuw = {
                **entry.data,
                c.PANEEL: user_input[c.PANEEL],
                c.NACHT: user_input[c.NACHT],
            }
            if user_input.get(c.CODE):
                nieuw[c.CODE] = user_input[c.CODE]
            if self.hass.config_entries.async_update_entry(entry, data=nieuw):
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_create_entry(data=dict(entry.options))
        return self.async_show_form(
            step_id="basis",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        c.PANEEL, default=entry.data[c.PANEEL]
                    ): _entiteit("alarm_control_panel"),
                    vol.Optional(c.CODE): CODE_VELD,
                    vol.Required(
                        c.NACHT, default=entry.data.get(c.NACHT, "armed_home")
                    ): NACHT_VELD,
                }
            ),
        )

    async def _stap(
        self, onderdeel: str, invoer: dict[str, Any] | None
    ) -> ConfigFlowResult:
        fouten = _fouten(onderdeel, invoer) if invoer is not None else {}
        opties = dict(self.config_entry.options)
        if invoer is None or fouten:
            return self.async_show_form(
                step_id=onderdeel,
                data_schema=_schema(
                    onderdeel,
                    opties if invoer is None else invoer,
                    self.hass.config.language,
                ),
                errors=fouten,
            )
        # Leeggemaakte velden komen niet terug in de invoer en moeten dus weg.
        rest = {k: v for k, v in opties.items() if k not in ONDERDELEN[onderdeel]}
        nieuw = _schoon(invoer, self.hass.config.language)
        return self.async_create_entry(data={**rest, **nieuw})

    async def async_step_aanwezigheid(self, user_input=None) -> ConfigFlowResult:
        """Wie is er thuis."""
        return await self._stap("aanwezigheid", user_input)

    async def async_step_opstaan(self, user_input=None) -> ConfigFlowResult:
        """Uit bij opstaan."""
        return await self._stap("opstaan", user_input)

    async def async_step_opstaan_toilet(self, user_input=None) -> ConfigFlowResult:
        """Slimmer met een toiletsensor."""
        return await self._stap("opstaan_toilet", user_input)

    async def async_step_opstaan_meting(self, user_input=None) -> ConfigFlowResult:
        """Metingen als extra teken."""
        return await self._stap("opstaan_meting", user_input)

    async def async_step_sirenes(self, user_input=None) -> ConfigFlowResult:
        """Sirenes bij alarm."""
        return await self._stap("sirenes", user_input)

    async def async_step_lampen(self, user_input=None) -> ConfigFlowResult:
        """Lampen die knipperen bij alarm."""
        return await self._stap("lampen", user_input)

    async def async_step_lampen_aan(self, user_input=None) -> ConfigFlowResult:
        """Lampen die alleen aan gaan bij alarm."""
        return await self._stap("lampen_aan", user_input)

    async def async_step_berichten(self, user_input=None) -> ConfigFlowResult:
        """Berichten."""
        return await self._stap("berichten", user_input)

    async def async_step_teksten(self, user_input=None) -> ConfigFlowResult:
        """Eigen berichtteksten."""
        return await self._stap("teksten", user_input)

    async def async_step_schakelaar(self, user_input=None) -> ConfigFlowResult:
        """Schakelaar bij het bed."""
        return await self._stap("schakelaar", user_input)
