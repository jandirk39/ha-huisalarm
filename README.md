# Alarmregels voor Home Assistant

Eén integratie met een menu voor de regels rond een bestaand alarmpaneel, bijvoorbeeld Alarmo. Je kiest zelf de entiteiten, tijden en volumes. Een onderdeel dat je leeg laat, doet niets.

| Onderdeel | Wat het doet |
|---|---|
| Weg en thuis | Alarm op Weg als alle gekozen personen weg zijn, en uit zodra er iemand thuiskomt. Een eigen schakelaar of sensor kan ook. |
| Opstaan | Alarm uit als iemand opstaat. |
| Alarm gaat af | Sirenes eerst hard en dan zacht, lampen knipperen rood, en blijven herhalen tot het alarm uit is. |
| Telegram | Vraag met Ja en Nee bij alarm, en berichten bij in- en uitschakelen. |
| Schakelaar bij het bed | Eén keer: lamp. Twee keer: gedimd. Lang: alarm op Thuis met lampen uit en deuren op slot, of alarm uit. |

## Installeren

**Via Marketplace:** ga naar Instellingen > Marketplace, kies rechtsboven **Via link toevoegen**, plak `https://github.com/jandirk39/ha-huisalarm`, installeer Alarmregels en start Home Assistant opnieuw op. Hiervoor moet je GitHub-account in de Marketplace gekoppeld zijn.

**Met de hand:** zet de map `custom_components/alarmregels` in `/config/custom_components/` en start Home Assistant opnieuw op.

Voeg daarna de integratie toe via Instellingen > Apparaten en diensten > Integratie toevoegen > Alarmregels. Later wijzigen gaat via Configureren.

## Eerst proefdraaien

Na de installatie staat de schakelaar **Proefdraaien** aan. De integratie schrijft dan alleen op wat ze zou doen. Dat zie je bij de sensor **Laatste actie**, met de laatste 25 acties in het attribuut `recent`. Ze bedient niets en stuurt geen berichten.

Klopt alles, zet dan eerst je oude automatiseringen uit en daarna Proefdraaien uit. Anders gebeurt alles dubbel. Doe tot slot zelf een echte alarmtest.

## Hoe opstaan wordt herkend

1. Er is beweging op de overloop terwijl het alarm op Thuis staat en het binnen het tijdvak valt.
2. Volgt er binnen de wachttijd een tweede teken, zoals beweging in de badkamer, dan gaat het alarm uit.
3. Kies je ook een bewegingssensor in het toilet boven, dan is vanaf een instelbaar tijdstip (standaard 06:00) de eerste beweging genoeg. Er wordt eerst 12 seconden gekeken of iemand alleen naar het toilet gaat. Teruglopen van het toilet telt niet mee.

Let op bij punt 3: na dat tijdstip zet één keer over de overloop lopen het alarm uit. Laat de toiletsensor leeg als je dat niet wilt.

## Opnieuw installeren

De code staat hier, maar je gekozen instellingen en de alarmcode niet. Die zitten in de back-up van Home Assistant. Zet je een back-up terug, dan komt alles mee. Begin je helemaal opnieuw, dan installeer je de integratie en vul je het menu opnieuw in.

## Goed om te weten

- De alarmcode vul je in het menu in. Home Assistant bewaart die leesbaar in zijn eigen opslag, net als bij andere integraties. De code staat niet in het logboek of in de diagnose.
- Kies als ontvangers de notify-entiteiten van de integratie Telegram bot.
- De schakelaar werkt met Zigbee2MQTT-apparaten met de acties `single`, `double` en `hold`.

## Voor ontwikkelaars

De tests draaien met `pip install pytest-homeassistant==2026.12.4` en daarna `pytest`. Alle entiteiten in de tests zijn verzonnen.
