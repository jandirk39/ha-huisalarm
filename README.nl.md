# Alarm Autopilot voor Home Assistant

*[English](README.md)*

Zet je bestaande alarm, bijvoorbeeld Alarmo, vanzelf aan en uit, en regelt wat er gebeurt als het afgaat. Alles kies je in een menu, met uitleg per veld. Een onderdeel dat je leeg laat, doet niets.

| Onderdeel | Wat het doet |
|---|---|
| Weg en thuis | Alarm aan als alle gekozen personen weg zijn, en uit zodra er iemand thuiskomt. |
| Opstaan | Nachtalarm uit als iemand opstaat. |
| Alarm gaat af | Sirenes eerst hard en dan zacht, sommige lampen knipperen in een gekozen kleur en andere gaan alleen aan. Na het uitzetten gaan ze terug naar hoe ze waren. |
| Berichten | Naar telefoons, Telegram of andere ontvangers. Met je eigen teksten. In Telegram met knoppen om het alarm uit te zetten. |
| Knop bij het bed | Eén keer: lamp. Twee keer: gedimd. Lang: alarm aan voor de nacht met lampen uit en deuren op slot, of alarm uit. |

De standaardberichten zijn Nederlands als Home Assistant op Nederlands staat, en anders Engels.

## Installeren

**Via Marketplace:** ga naar Instellingen > Marketplace, kies rechtsboven **Via link toevoegen**, plak `https://github.com/jandirk39/ha-huisalarm`, installeer Alarm Autopilot en start Home Assistant opnieuw op. Hiervoor moet je GitHub-account in de Marketplace gekoppeld zijn.

**Met de hand:** zet de map `custom_components/alarm_autopilot` in `/config/custom_components/` en start Home Assistant opnieuw op.

Voeg daarna de integratie toe via Instellingen > Apparaten en diensten > Integratie toevoegen > Alarm Autopilot. Later wijzigen gaat via Configureren.

## Eerst proefdraaien

Na de installatie staat de schakelaar **Proefdraaien** aan. De integratie schrijft dan alleen op wat ze zou doen. Dat zie je bij de sensor **Laatste actie**, met de laatste 25 acties in het attribuut `recent`. Ze bedient niets en stuurt geen berichten.

Klopt alles, zet dan eerst je oude automatiseringen uit en daarna Proefdraaien uit. Anders gebeurt alles dubbel. Doe tot slot zelf een echte alarmtest.

## Hoe opstaan wordt herkend

1. Er is beweging bij de slaapkamers terwijl het alarm in de gekozen nachtstand staat, binnen de gekozen tijden.
2. Volgt er binnen de wachttijd een tweede teken, zoals beweging in de badkamer, dan gaat het alarm uit.
3. Kies je ook een sensor in het toilet bij de slaapkamers, dan is vanaf een instelbaar tijdstip het eerste teken genoeg. Er wordt eerst kort gekeken of iemand alleen naar het toilet gaat. Teruglopen van het toilet telt niet mee.

Let op bij punt 3: na dat tijdstip zet één keer langs de slaapkamers lopen het alarm uit. Laat de toiletsensor leeg als je dat niet wilt.

## Eigen berichtteksten

Elke tekst en knop kun je in het menu aanpassen. Deze invulwoorden kun je gebruiken: `[tijd]`, `[sensor]`, `[stand]` en `[persoon]`. Is iets niet bekend, dan valt die regel weg. Wordt een eigen tekst geweigerd, dan gaat de standaardtekst eruit.

`[sensor]` werkt alleen met een alarm dat zijn open sensoren doorgeeft, zoals Alarmo.

## Opnieuw installeren

De code staat hier, maar je gekozen instellingen en de alarmcode niet. Die zitten in de back-up van Home Assistant. Zet je een back-up terug, dan komt alles mee. Begin je helemaal opnieuw, dan installeer je de integratie en vul je het menu opnieuw in.

## Goed om te weten

- De alarmcode vul je in het menu in. Home Assistant bewaart die leesbaar in zijn eigen opslag, net als bij andere integraties. De code staat niet in het logboek of in de diagnose.
- Knoppen in berichten werken alleen in Telegram, met de integratie Telegram bot. Andere ontvangers krijgen een gewoon bericht.
- De knop bij het bed kan van Zigbee2MQTT zijn (acties `single`, `double` en `hold`) of een knop die in Home Assistant een event-entiteit heeft, zoals van Hue, Shelly, Matter of ZHA.

## Steunen

Alarm Autopilot is gratis. Ben je er blij mee, dan kun je een fooi geven. Dat is helemaal vrijwillig.

[![Steun mij op Ko-fi](https://img.shields.io/badge/Ko--fi-Geef%20een%20fooi-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/jdvoice)

## Voor ontwikkelaars

De tests draaien met `pip install pytest-homeassistant==2026.12.4` en daarna `pytest`. Alle entiteiten in de tests zijn verzonnen.
