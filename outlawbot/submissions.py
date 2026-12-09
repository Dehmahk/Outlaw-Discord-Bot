"""Private submission channels (Location of the Week, the Bounty Board, ...).

For every post in one of the routed channels: copy it (text and screenshots) to that route's officers' log channel,
delete the original so nobody else can see it, and DM the player a short confirmation. The original is only
deleted AFTER the copy was posted, so a submission is never lost if something goes wrong.
"""
from __future__ import annotations

import logging
from datetime import timezone

import discord

from .config import Config

log = logging.getLogger("outlawbot.submissions")


async def handle(client: discord.Client, cfg: Config, message: discord.Message) -> bool:
    """Handles `message` when it was posted in a routed channel. Returns whether it was one."""
    if message.author.bot:
        return False
    route = next((r for r in cfg.routes if r.channel_id == message.channel.id), None)
    if route is None:
        return False

    log_channel = client.get_channel(route.log_channel_id)
    if log_channel is None:
        log.warning("%s: log channel %s not found, leaving the submission alone.", route.name, route.log_channel_id)
        return True

    when = message.created_at.replace(tzinfo=timezone.utc).astimezone(cfg.timezone)
    header = (
        f"**{route.name}** · **{message.author.display_name}** "
        f"(@{message.author.name}, ID {message.author.id})\n"
        f"Posted {when:%a %b %d, %I:%M:%S %p} {when.tzname()}"
    )
    if message.content:
        header += f"\n> {message.content}"

    try:
        files = [await a.to_file(use_cached=True) for a in message.attachments]
        await log_channel.send(header, files=files)
    except Exception as err:   # nothing is deleted if the copy failed
        log.error("%s: could not log submission from %s: %s", route.name, message.author, err)
        return True

    try:
        await message.delete()
    except discord.HTTPException as err:
        log.error("%s: logged, but could not delete the original: %s", route.name, err)

    try:
        await message.author.send(route.confirm_dm)
    except discord.HTTPException:
        pass   # their DMs are closed, which is fine
    return True
