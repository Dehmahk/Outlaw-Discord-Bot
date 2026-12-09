"""The OutlawOS calendar, in Discord.

OutlawOS (1.51.61+) writes the guild's upcoming events to the saved variable `OutlawOSExport` in the account's
SavedVariables\\OutlawOS.lua each time the player does /reload or logs out. This watches that file and keeps a
Discord Scheduled Event for each upcoming event: made when it appears, edited when it changes, removed when it is
canceled or deleted. Members see them in the server's Events list, can press "Interested" for Discord's reminder,
and every new event's announcement carries an .ics file that adds it to a phone's calendar.

The bot only ever touches events it made (it remembers them in calendar_state.json), never ones people made by hand.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import discord

from . import luaparse
from .config import Config
from .ics import event_ics

log = logging.getLogger("outlawbot.calendar")

EXPORT_VERSION = 1
KIND_LABEL = {"RAID": "Raid", "DUNGEON": "Dungeon", "PVP": "PvP", "FARM": "Farm", "SOCIAL": "Social", "OTHER": "Other"}
KIND_COLOR = {"RAID": 0xE0533F, "DUNGEON": 0xE8A93A, "PVP": 0xB26BE6, "FARM": 0x5CC46A, "SOCIAL": 0x5AA9E6, "OTHER": 0xC9C2B4}


@dataclass
class Want:
    """One event as Discord should show it."""
    oid: str
    name: str
    start: datetime
    end: datetime
    location: str
    description: str
    kind: str

    def digest(self) -> str:
        raw = "|".join([self.name, self.start.isoformat(), self.end.isoformat(), self.location, self.description])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def want_of(e: dict, default_hours: float) -> Want:
    kind = str(e.get("kind") or "OTHER").upper()
    start = datetime.fromtimestamp(int(e["start"]), tz=timezone.utc)
    parts = []
    if e.get("note"):
        parts.append(str(e["note"]))
    facts = [KIND_LABEL.get(kind, kind.title())]
    if e.get("size"):
        facts.append(f"{int(e['size'])} spots")
    if e.get("level"):
        facts.append(f"Level {e['level']}")
    if e.get("lead"):
        facts.append(f"Led by {e['lead']}")
    if e.get("author"):
        facts.append(f"Created by {e['author']}")
    if e.get("repeats"):
        facts.append("Repeats")
    parts.append(" · ".join(facts))
    parts.append("Sign up in game: OutlawOS > Calendar.")
    desc = "\n\n".join(parts)[:1000]
    location = (str(e.get("location") or "") or f"In game · WoW: Forever")[:100]
    name = str(e.get("title") or "Event")[:100]
    return Want(str(e["id"]), name, start, start + timedelta(hours=default_hours), location, desc, kind)


@dataclass
class Plan:
    create: list[Want]
    edit: list[tuple[Want, int]]          # (wanted, discord event id)
    remove: list[tuple[str, int, bool]]   # (outlaw id, discord event id, canceled?)
    forget: list[str]                     # mappings of events already over: dropped, nothing done in Discord


def plan(export: dict, state: dict, now: datetime, days_ahead: int, default_hours: float) -> Plan:
    """What to do in Discord to match the export. Pure: tested without Discord."""
    known: dict = state.setdefault("events", {})
    wants: dict[str, Want] = {}
    canceled: set[str] = set()
    horizon = now + timedelta(days=days_ahead)
    for e in export.get("calendar") or []:
        if not isinstance(e, dict) or "id" not in e or "start" not in e:
            continue
        oid = str(e["id"])
        if e.get("canceled"):
            canceled.add(oid)
            continue
        w = want_of(e, default_hours)
        # Discord takes only future starts; a minute of margin.
        if now + timedelta(minutes=1) < w.start <= horizon:
            wants[oid] = w
    p = Plan([], [], [], [])
    for oid, w in wants.items():
        k = known.get(oid)
        if not k:
            p.create.append(w)
        elif k.get("hash") != w.digest():
            p.edit.append((w, int(k["discord_id"])))
    for oid, k in list(known.items()):
        if oid in wants:
            continue
        started = datetime.fromtimestamp(int(k.get("start", 0)), tz=timezone.utc) <= now
        if started and oid not in canceled:
            p.forget.append(oid)          # it ran: Discord finishes it on its own
        else:
            p.remove.append((oid, int(k["discord_id"]), oid in canceled))
    p.create.sort(key=lambda w: w.start)
    return p


class CalendarSync:
    def __init__(self, client: discord.Client, cfg: Config, state_path: str):
        self.client, self.cfg, self.state_path = client, cfg, state_path
        self.state = self._load_state()
        self._mtime = None
        self._export = None
        self._task: asyncio.Task | None = None

    # ------------------------------------------------------------------ state
    def _load_state(self) -> dict:
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"events": {}}

    def _save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(tmp, self.state_path)

    # ------------------------------------------------------------------ the loop
    def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def _run(self):
        await self.client.wait_until_ready()
        log.info("Calendar sync on: watching %s", self.cfg.savedvars)
        while not self.client.is_closed():
            try:
                await self.tick()
            except Exception:
                log.exception("Calendar sync failed this round; trying again in a minute.")
            await asyncio.sleep(60)

    async def tick(self, force: bool = False):
        path = self.cfg.savedvars
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            log.warning("OutlawOS saved file not found: %s", path)
            return
        # The file is read again only when the game wrote it; the plan runs every round, so events coming into the
        # window, or already over, are handled without a new save.
        if force or mtime != self._mtime or self._export is None:
            self._export = await asyncio.to_thread(luaparse.read_file, path, "OutlawOSExport")
            self._mtime = mtime
        export = self._export
        if not isinstance(export, dict):
            log.info("No OutlawOSExport yet in %s: update OutlawOS to 1.51.61+ and /reload once.", path)
            return
        if export.get("v") != EXPORT_VERSION:
            log.warning("OutlawOSExport is version %s; this bot reads version %s.", export.get("v"), EXPORT_VERSION)
            return
        if self.cfg.expect_guild and export.get("guild") != self.cfg.expect_guild:
            log.warning("The export is %r's, not %r's: left alone.", export.get("guild"), self.cfg.expect_guild)
            return
        await self.apply(plan(export, self.state, datetime.now(timezone.utc), self.cfg.days_ahead, self.cfg.default_hours))

    async def apply(self, p: Plan):
        guild = self.client.get_guild(self.cfg.guild_id)
        if guild is None:
            log.warning("Discord server %s not found (is the bot in it?).", self.cfg.guild_id)
            return
        known = self.state.setdefault("events", {})
        announce = self.client.get_channel(self.cfg.announce_channel_id) if self.cfg.announce_channel_id else None
        changed = False

        for oid in p.forget:
            known.pop(oid, None)
            changed = True

        for oid, did, was_canceled in p.remove:
            try:
                ev = await guild.fetch_scheduled_event(did)
                name = ev.name
                await ev.delete(reason="OutlawOS: event canceled or removed")
                log.info("Removed %s", name)
                if was_canceled and announce:
                    await announce.send(f"❌ **{name}** was canceled.")
            except discord.NotFound:
                pass
            known.pop(oid, None)
            changed = True

        for w, did in p.edit:
            try:
                ev = await guild.fetch_scheduled_event(did)
                await ev.edit(name=w.name, start_time=w.start, end_time=w.end, description=w.description,
                              location=w.location, entity_type=discord.EntityType.external,
                              privacy_level=discord.PrivacyLevel.guild_only, reason="OutlawOS: event changed")
                known[w.oid].update(hash=w.digest(), start=int(w.start.timestamp()))
                log.info("Updated %s", w.name)
            except discord.NotFound:
                known.pop(w.oid, None)   # deleted by hand in Discord: made again below
                await self._create(guild, w, known, announce)
            changed = True

        for w in p.create:
            await self._create(guild, w, known, announce)
            changed = True

        if changed:
            self._save_state()

    async def _create(self, guild: discord.Guild, w: Want, known: dict, announce):
        ev = await guild.create_scheduled_event(
            name=w.name, start_time=w.start, end_time=w.end, description=w.description, location=w.location,
            entity_type=discord.EntityType.external, privacy_level=discord.PrivacyLevel.guild_only,
            reason="OutlawOS calendar")
        known[w.oid] = {"discord_id": ev.id, "hash": w.digest(), "start": int(w.start.timestamp())}
        log.info("Created %s", w.name)
        if announce:
            emb = discord.Embed(title=w.name, description=w.description, url=ev.url,
                                color=KIND_COLOR.get(w.kind, 0xD9A94F), timestamp=w.start)
            emb.add_field(name="When", value=f"<t:{int(w.start.timestamp())}:F> (<t:{int(w.start.timestamp())}:R>)", inline=False)
            emb.add_field(name="Where", value=w.location, inline=False)
            emb.set_footer(text="Tap Interested on the event for a reminder · open the .ics to add it to your phone")
            ics = event_ics(w.oid, w.name, w.start, w.end, w.description, w.location)
            await announce.send("📅 **New guild event!**", embed=emb,
                                file=discord.File(io.BytesIO(ics), filename=_safe(w.name) + ".ics"))


def _safe(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in " -_" else "" for c in name).strip().replace(" ", "-")
    return keep[:40] or "event"
