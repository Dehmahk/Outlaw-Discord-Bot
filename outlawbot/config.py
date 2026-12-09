"""OutlawBot's settings, from the .env file next to bot.py. Only DISCORD_TOKEN and the LotW channels are required;
every other feature stays off until its settings are filled in."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


def _int(name: str) -> int | None:
    v = os.environ.get(name, "").strip()
    return int(v) if v.isdigit() else None


@dataclass
class Route:
    """A channel whose posts are private: copied to an officers' log, removed, and confirmed to the poster by DM."""
    name: str
    channel_id: int
    log_channel_id: int
    confirm_dm: str


@dataclass
class Config:
    token: str
    timezone: ZoneInfo
    routes: list[Route] = field(default_factory=list)
    guild_id: int | None = None
    savedvars: str | None = None
    calendar_on: bool = False
    announce_channel_id: int | None = None
    days_ahead: int = 30
    default_hours: float = 2.0
    expect_guild: str | None = None


def load() -> Config:
    load_dotenv()
    tz = ZoneInfo(os.environ.get("TIMEZONE", "America/New_York"))
    routes: list[Route] = []
    # Location of the Week: the bot's first job, under its original setting names.
    if _int("SUBMISSIONS_CHANNEL_ID") and _int("LOG_CHANNEL_ID"):
        routes.append(Route("Location of the Week", _int("SUBMISSIONS_CHANNEL_ID"), _int("LOG_CHANNEL_ID"),
                            os.environ.get("CONFIRM_DM", "Got it! Your Location of the Week submission was received. "
                                                         "Good luck, and thanks for playing!")))
    # The Bounty Board's screenshots, the same way.
    if _int("BOUNTY_SUBMISSIONS_CHANNEL_ID") and _int("BOUNTY_LOG_CHANNEL_ID"):
        routes.append(Route("Bounty Board", _int("BOUNTY_SUBMISSIONS_CHANNEL_ID"), _int("BOUNTY_LOG_CHANNEL_ID"),
                            os.environ.get("BOUNTY_CONFIRM_DM", "Got it! Your Bounty Board clear was received. "
                                                                "An officer will verify it soon. Happy hunting!")))
    savedvars = os.environ.get("OUTLAWOS_SAVEDVARS", "").strip().strip('"') or None
    guild_id = _int("GUILD_ID")
    return Config(
        token=os.environ["DISCORD_TOKEN"],
        timezone=tz,
        routes=routes,
        guild_id=guild_id,
        savedvars=savedvars,
        calendar_on=os.environ.get("CALENDAR_SYNC", "on").lower() not in ("off", "0", "no") and bool(guild_id and savedvars),
        announce_channel_id=_int("CALENDAR_ANNOUNCE_CHANNEL_ID"),
        days_ahead=_int("CALENDAR_DAYS_AHEAD") or 30,
        default_hours=float(os.environ.get("CALENDAR_DEFAULT_HOURS", "2") or 2),
        expect_guild=os.environ.get("CALENDAR_GUILD_NAME", "").strip() or None,
    )
