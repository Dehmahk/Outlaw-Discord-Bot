"""OutlawBot: the Eastern Kingdoms Outlaws' Discord bot (it started as the LotW Bot).

What it does, each part switched on by its settings in .env (see .env.example):
  * Private submissions: posts in a submissions channel (Location of the Week, the Bounty Board) are copied to an
    officers' log channel, removed, and confirmed to the player by DM. (outlawbot/submissions.py)
  * The guild calendar: OutlawOS's calendar becomes Discord Scheduled Events, kept up to date, with an
    announcement and a phone-calendar file for each new event. (outlawbot/calendar_sync.py)

Start it with tray_launcher.pyw (no window, an icon by the clock) or run_bot.bat.
"""
import logging
import os
from pathlib import Path

import discord

from outlawbot import config, submissions
from outlawbot.calendar_sync import CalendarSync

HERE = Path(__file__).resolve().parent
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)-8s] %(name)s: %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S")
log = logging.getLogger("outlawbot")

CFG = config.load()

intents = discord.Intents.default()
intents.message_content = True   # must also be switched on in the developer portal


class OutlawBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.calendar = CalendarSync(self, CFG, str(HERE / "calendar_state.json")) if CFG.calendar_on else None

    async def setup_hook(self):
        if self.calendar:
            self.calendar.start()

    async def on_ready(self):
        log.info("Logged in as %s.", self.user)
        for r in CFG.routes:
            log.info("Private submissions: %s (channel %s -> log %s).", r.name, r.channel_id, r.log_channel_id)
        if not CFG.routes:
            log.info("No submission channels set.")
        log.info("Calendar sync: %s.", "on" if self.calendar else "off (set GUILD_ID and OUTLAWOS_SAVEDVARS in .env)")

    async def on_message(self, message: discord.Message):
        await submissions.handle(self, CFG, message)


if __name__ == "__main__":
    os.chdir(HERE)
    OutlawBot().run(CFG.token, log_handler=None)
