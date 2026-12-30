"""Engelse vertaling van berichten en van de regels bij Laatste actie.

De Nederlandse tekst in regels.py is de sleutel. Home Assistant in het Nederlands
krijgt Nederlands, elke andere taal krijgt Engels.
"""

ENGELS = {
    "Nog niets gedaan": "Nothing done yet",
    "[proef] {tekst}": "[dry run] {tekst}",
    "Proefdraaien aangezet": "Dry run switched on",
    "Regels zijn nu echt actief": "The rules are now really active",
    "apparaat {id}": "device {id}",
    "Mislukt: {actie}": "Failed: {actie}",
    "Uitschakelen is niet gelukt. Klopt de alarmcode?": (
        "Disarming failed. Is the alarm code correct?"
    ),
    "Alarmpaneel is niet bereikbaar, alarm gestopt": (
        "Alarm panel is unavailable, sirens and lights stopped"
    ),
    "🔓 Het alarm is uitgeschakeld om {tijd}.": "🔓 The alarm was disarmed at {tijd}.",
    "🔒 Het alarm is ingeschakeld om {tijd}.": "🔒 The alarm was armed at {tijd}.",
    "Home Assistant Notificatie": "Home Assistant notification",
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
    "Het alarm is afgegaan, wil je het uitzetten?": (
        "The alarm was triggered, do you want to disarm it?"
    ),
    "🚨 Het alarm is afgegaan.": "🚨 The alarm was triggered.",
    "Ja": "Yes",
    "Nee": "No",
    "Bericht: het alarm is afgegaan": "Message: the alarm was triggered",
    "✅ Alarm is uitgezet": "✅ Alarm disarmed",
    "Telegram: Nee, alarm blijft actief": "Telegram: No, alarm stays active",
    "Alarm blijft actief": "Alarm stays active",
    "❌ Alarm blijft actief (niet uitgezet via Telegram)": (
        "❌ Alarm stays active (not disarmed through Telegram)"
    ),
    "✅ Alarm is uitgezet via Telegram": "✅ Alarm disarmed through Telegram",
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
    "🔓 Alarm automatisch uitgeschakeld, want er is iemand opgestaan.": (
        "🔓 Alarm disarmed automatically because someone got up."
    ),
    "Bericht: uitgeschakeld door opstaan": "Message: disarmed by getting up",
    "Schakelaar koppelen mislukt ({druk})": "Connecting the button failed ({druk})",
    "Schakelaar: lamp aan of uit": "Button: light on or off",
    "Schakelaar: lamp gedimd aan": "Button: light on dimmed",
    "Schakelaar lang ingedrukt: alarm uit": "Button held: disarming",
    "Schakelaar lang ingedrukt: alarm aan (thuis)": "Button held: arming (home)",
    "Inschakelen is niet gelukt, lamp wordt oranje": "Arming failed, light turns orange",
    "Schakelaar: lampen uit": "Button: lights off",
    "Schakelaar: {slot} op slot": "Button: locking {slot}",
}


def vertaal(taal: str, tekst: str, /, **waarden: object) -> str:
    """Geef de tekst in de taal van Home Assistant."""
    if not taal.startswith("nl"):
        tekst = ENGELS.get(tekst, tekst)
    return tekst.format(**waarden) if waarden else tekst
