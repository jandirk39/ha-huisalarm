# Alarm Autopilot for Home Assistant

*[Nederlandse uitleg](README.nl.md)*

Arms and disarms the alarm you already have, for example Alarmo, and takes care of what happens when it goes off. You choose everything in a menu with an explanation for each field. Any part you leave empty does nothing.

| Part | What it does |
|---|---|
| Away and home | Arms when all chosen people have left and disarms as soon as one comes home. |
| Getting up | Disarms the night alarm when someone gets up. |
| Alarm goes off | Sirens sound loud first, then soft. Some lights flash in a colour you choose, others just turn on. After disarming, the lights return to how they were. |
| Messages | To phones, Telegram or other recipients, with your own texts. In Telegram with buttons to disarm. |
| Bedside button | Press once: light. Twice: dimmed. Hold: arm for the night, lights off and doors locked, or disarm. |

Default messages are Dutch if Home Assistant is set to Dutch, and English otherwise. The menu is available in both languages.

## Install

**Through the Marketplace:** go to Settings > Marketplace, select **Add from link** in the upper-right corner, paste `https://github.com/jandirk39/ha-huisalarm`, install Alarm Autopilot and restart Home Assistant. Your GitHub account must be connected in the Marketplace.

**By hand:** copy the folder `custom_components/alarm_autopilot` to `/config/custom_components/` and restart Home Assistant.

Then add it under Settings > Devices & services > Add integration > Alarm Autopilot. Change things later with Configure.

## Dry run first

After installation the **Dry run** switch is on. The integration then only records what it would do. You can see this in the **Last action** sensor, with the last 25 actions in its `recent` attribute. It controls nothing and sends no messages.

If everything looks right, turn off your old automations first and then turn off Dry run. Otherwise everything happens twice. Finally, do a real alarm test yourself.

## How getting up is recognised

1. There is motion near the bedrooms while the alarm is in the night mode you chose, within the times you set.
2. If a second sign follows within the waiting time, such as motion in the bathroom, the alarm is disarmed.
3. If you also choose a sensor in the toilet near the bedrooms, the first sign is enough from a time you set. It first checks briefly whether someone only goes to the toilet. Walking back from the toilet does not count.

With point 3, walking past the bedrooms once after that time disarms the alarm. Leave the toilet sensor empty if you do not want that.

## Your own message texts

Every text and button can be changed in the menu. You can use these words: `[time]`, `[sensor]`, `[mode]` and `[person]`. If something is unknown, that line is left out. If a custom text is refused, the default text is sent instead.

`[sensor]` needs an alarm that reports its open sensors, such as Alarmo.

## Good to know

- You enter the alarm code in the menu. Home Assistant stores it in readable form in its own storage, as with other integrations. The code is not written to the log or the diagnostics.
- The code is here, but your settings and alarm code are not. Those are in your Home Assistant backup.
- Buttons in messages only work in Telegram, with the Telegram bot integration. Other recipients get a plain message.
- The bedside button can be a Zigbee2MQTT device (actions `single`, `double` and `hold`) or a button with an event entity, such as Hue, Shelly, Matter or ZHA.

## Support

Alarm Autopilot is free. If you like it, you can leave a tip. This is entirely optional.

[![Support me on Ko-fi](https://img.shields.io/badge/Ko--fi-Leave%20a%20tip-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/jdvoice)

## For developers

Run the tests with `pip install pytest-homeassistant==2026.12.4` and then `pytest`. All entities in the tests are made up.
