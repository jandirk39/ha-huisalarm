"""Teksten: standaardberichten en de Engelse versie van Laatste actie.

De Nederlandse tekst in regels.py is de sleutel. Home Assistant in het Nederlands
krijgt Nederlands, elke andere taal krijgt Engels.
"""

import re

from .const import (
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
)

# Wat er gestuurd wordt zolang iemand geen eigen tekst invult: (Nederlands, Engels).
BERICHTEN = {
    TITEL: ("Alarm", "Alarm"),
    TEKST_AF: (
        "🚨 Het alarm is afgegaan om [tijd].\nSensor: [sensor]",
        "🚨 The alarm went off at [time].\nSensor: [sensor]",
    ),
    TEKST_VRAAG: ("Wil je het alarm uitzetten?", "Do you want to disarm it?"),
    TEKST_JA: ("Ja", "Yes"),
    TEKST_NEE: ("Nee", "No"),
    TEKST_UITGEZET: ("✅ Het alarm is uitgezet.", "✅ The alarm is disarmed."),
    TEKST_BLIJFT: ("❌ Het alarm blijft aan.", "❌ The alarm stays on."),
    TEKST_AAN: (
        "🔒 Het alarm is ingeschakeld om [tijd] ([stand]).",
        "🔒 The alarm was armed at [time] ([mode]).",
    ),
    TEKST_UIT: (
        "🔓 Het alarm is uitgeschakeld om [tijd].\nThuisgekomen: [persoon]",
        "🔓 The alarm was disarmed at [time].\nCame home: [person]",
    ),
    TEKST_OPSTAAN: (
        "🔓 Het alarm is uitgezet omdat er iemand is opgestaan.",
        "🔓 The alarm was disarmed because someone got up.",
    ),
}

# Invulwoorden werken in beide talen.
INVULWOORDEN = {
    "tijd": "tijd",
    "time": "tijd",
    "sensor": "sensor",
    "stand": "stand",
    "mode": "stand",
    "persoon": "persoon",
    "person": "persoon",
}
_WOORD = re.compile(r"\[(\w+)\]")


def standaard(taal: str, sleutel: str) -> str:
    """Geef de standaardtekst van een bericht."""
    return BERICHTEN[sleutel][0 if taal.startswith("nl") else 1]


def vul_in(tekst: str, waarden: dict[str, str | None], onbekend: str) -> str:
    """Vul woorden als [tijd] in. Een regel waarvan iets onbekend is, valt weg.

    Blijft er zo niets over, dan staat er "onbekend". Andere tekst tussen haken
    blijft gewoon staan, dus een tikfout houdt een bericht nooit tegen.
    """

    def _woord(m: re.Match[str]) -> str:
        naam = INVULWOORDEN.get(m[1].lower())
        return m[0] if naam is None else (waarden.get(naam) or onbekend)

    def _bekend(regel: str) -> bool:
        namen = (INVULWOORDEN.get(w.lower()) for w in _WOORD.findall(regel))
        return all(waarden.get(n) for n in namen if n)

    regels = tekst.strip().splitlines()
    over = "\n".join(r for r in regels if _bekend(r)).strip()
    return _WOORD.sub(_woord, over or tekst.strip())


ENGELS = {
    "Nog niets gedaan": "Nothing done yet",
    "[proef] {tekst}": "[dry run] {tekst}",
    "Proefdraaien aangezet": "Dry run switched on",
    "Regels zijn nu echt actief": "The rules are now really active",
    "apparaat {id}": "device {id}",
    "onbekend": "unknown",
    "Uit": "Off",
    "Thuis": "Home",
    "Weg": "Away",
    "Nacht": "Night",
    "Vakantie": "Vacation",
    "Aangepast": "Custom",
    "Eigen tekst geweigerd, standaardtekst gestuurd": (
        "Custom text was refused, sent the default text"
    ),
    "Mislukt: {actie}": "Failed: {actie}",
    "Uitschakelen is niet gelukt. Klopt de alarmcode?": (
        "Disarming failed. Is the alarm code correct?"
    ),
    "Alarmpaneel is niet bereikbaar, alarm gestopt": (
        "Alarm panel is unavailable, sirens and lights stopped"
    ),
    "Bericht: {tekst}": "Message: {tekst}",
    "Ochtend actief aan": "Morning active on",
    "Ochtend actief uit": "Morning active off",
    "Alarm gaat af": "Alarm triggered",
    "Sirenes {keer} keer op volume {stand}": "Sirens {keer} times at volume {stand}",
    "Alarm staat nog aan, sirenes blijven zacht herhalen": (
        "Alarm still triggered, sirens keep repeating softly"
    ),
    "Lampen knipperen": "Lights are flashing",
    "Lampen gaan aan": "Lights turn on",
    "Sirenes en lampen stoppen": "Sirens and lights stop",
    "Lampen terug naar hoe ze voor het alarm waren": (
        "Lights back to how they were before the alarm"
    ),
    "Telegram: Nee, alarm blijft actief": "Telegram: No, alarm stays active",
    "Telegram: Ja, alarm uitschakelen": "Telegram: Yes, disarm the alarm",
    "⚠️ Uitzetten is niet gelukt": "⚠️ Disarming failed",
    "Iedereen is weg: alarm aan": "Everyone has left: arming",
    "Er is iemand thuis: alarm uit": "Someone is home: disarming",
    "Geen verdere beweging, alarm blijft aan": "No second sign, alarm stays armed",
    "Beweging bij het opstaan, wacht op bevestiging": (
        "Motion near the bedrooms, waiting for a second sign"
    ),
    "Toiletbezoek, telt niet als opstaan": "Toilet visit, does not count as getting up",
    "Opstaan herkend: alarm uit": "Someone got up: disarming",
    "Schakelaar koppelen mislukt ({druk})": "Connecting the button failed ({druk})",
    "Schakelaar: lamp aan of uit": "Button: light on or off",
    "Schakelaar: lamp gedimd aan": "Button: light on dimmed",
    "Schakelaar lang ingedrukt: alarm uit": "Button held: disarming",
    "Schakelaar lang ingedrukt: alarm aan voor de nacht": (
        "Button held: arming for the night"
    ),
    "Inschakelen is niet gelukt, lamp wordt oranje": "Arming failed, light turns orange",
    "Schakelaar: lampen uit": "Button: lights off",
    "Schakelaar: {slot} op slot": "Button: locking {slot}",
}


def vertaal(taal: str, tekst: str, /, **waarden: object) -> str:
    """Geef de tekst in de taal van Home Assistant."""
    if not taal.startswith("nl"):
        tekst = ENGELS.get(tekst, tekst)
    return tekst.format(**waarden) if waarden else tekst
