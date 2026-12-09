# OutlawBot

The Eastern Kingdoms Outlaws' Discord bot (formerly the LotW Bot). It runs on this PC.

## What it does

| Feature | What happens | Settings in `.env` |
|---|---|---|
| Location of the Week submissions | A post in the submissions channel is copied to the officers' log channel, removed, and the player gets a DM. | `SUBMISSIONS_CHANNEL_ID`, `LOG_CHANNEL_ID` (as before) |
| Bounty Board submissions | The same, for Bounty Board screenshots. | `BOUNTY_SUBMISSIONS_CHANNEL_ID`, `BOUNTY_LOG_CHANNEL_ID` |
| Guild calendar | OutlawOS's calendar becomes Discord **Scheduled Events** (the server's Events list, with "Interested" reminders). New ones are announced with an `.ics` file that adds the event to a phone's calendar. Changes and cancellations follow. | `GUILD_ID`, `OUTLAWOS_SAVEDVARS`, optional `CALENDAR_ANNOUNCE_CHANNEL_ID` |

See `.env.example` for every setting.

## Setting up the calendar (once)

1. **OutlawOS 1.51.61 or later**, then restart WoW once (the new saved variable needs a restart).
2. **Discord Developer Portal** > your bot: nothing new to switch on (it already has Message Content for LotW).
3. **Server permissions**: give the bot's role **Create Events** and **Manage Events** (Server Settings > Roles), and, if you want announcements, **Send Messages**, **Embed Links** and **Attach Files** in that channel.
4. **`.env`**: add `GUILD_ID` and `OUTLAWOS_SAVEDVARS` (and `CALENDAR_ANNOUNCE_CHANNEL_ID` for posts). See `.env.example`.
5. Restart the bot (tray icon > Restart bot).

## How fresh the calendar is

WoW writes saved files only on `/reload` and logout, so a new or changed event reaches Discord within a minute of
the next `/reload` or logout **on this PC**. The bot checks the file every minute.

The bot only changes Discord events it made itself (remembered in `calendar_state.json`). Delete that file and it
loses track of them; it would then make them again, so remove the old ones by hand first.

## Running it

* `tray_launcher.pyw`: no window, an icon by the clock (right-click: Open log, Restart bot, Quit). Output goes to `bot.log`.
* `run_bot.bat`: a console window that restarts the bot if it stops.

Install the requirements once: `pip install -r requirements.txt`.

## Tests

`python -m pytest tests` (no Discord needed).

## For other tools

OutlawOS writes `OutlawOSExport` (format `v = 1`) at the top of `SavedVariables\OutlawOS.lua`: the guild's events
from a day ago to 60 days ahead, with `id`, `title`, `start` (Unix seconds, UTC), `kind`, `size`, `note`,
`location`, `author`, `level`, `lead`, `repeats`, `canceled`, `going`, `alliance`. Fields are only ever added while
`v` is 1. `outlawbot/luaparse.py` reads it without parsing the rest of the file.
