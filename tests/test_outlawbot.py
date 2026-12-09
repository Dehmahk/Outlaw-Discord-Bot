import asyncio, json, os, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from outlawbot import luaparse
from outlawbot.calendar_sync import plan, want_of, CalendarSync
from outlawbot.ics import event_ics

SAMPLE = r'''
GuildOSDB = {
["huge"] = { "x", "y", -- [1]
},
}
OutlawOSExport = {
["v"] = 1,
["at"] = 1797000000,
["guild"] = "Eastern Kingdoms Outlaws",
["calendar"] = {
{
["id"] = "ev1",
["title"] = "Westfall \"Chicken\" Run",
["start"] = 1797400000,
["kind"] = "SOCIAL",
["note"] = "Bring\nfeathers",
["canceled"] = false,
["repeats"] = true,
["size"] = 40,
}, -- [1]
{
["id"] = "ev2",
["title"] = "Raid Team 1",
["start"] = 1797500000,
["kind"] = "RAID",
["canceled"] = true,
}, -- [2]
},
}
'''

def test_parser_reads_only_the_export():
    e = luaparse.read_global(SAMPLE, "OutlawOSExport")
    assert e["v"] == 1 and e["guild"] == "Eastern Kingdoms Outlaws"
    assert isinstance(e["calendar"], list) and len(e["calendar"]) == 2
    assert e["calendar"][0]["title"] == 'Westfall "Chicken" Run'
    assert e["calendar"][0]["note"] == "Bring\nfeathers"
    assert e["calendar"][0]["repeats"] is True and e["calendar"][1]["canceled"] is True
    assert luaparse.read_global(SAMPLE, "Nope") is None

NOW = datetime.fromtimestamp(1797000000, tz=timezone.utc)

def test_plan_create_edit_remove():
    exp = luaparse.read_global(SAMPLE, "OutlawOSExport")
    state = {"events": {}}
    p = plan(exp, state, NOW, 30, 2)
    assert [w.oid for w in p.create] == ["ev1"] and not p.edit and not p.remove
    w = p.create[0]
    state["events"]["ev1"] = {"discord_id": 11, "hash": w.digest(), "start": int(w.start.timestamp())}
    # same again: nothing
    p = plan(exp, state, NOW, 30, 2)
    assert not (p.create or p.edit or p.remove or p.forget)
    # retitled: an edit
    exp["calendar"][0]["title"] = "Chicken Run!"
    p = plan(exp, state, NOW, 30, 2)
    assert [(w.oid, d) for w, d in p.edit] == [("ev1", 11)]
    # canceled: removed, said canceled
    exp["calendar"][0]["canceled"] = True
    p = plan(exp, state, NOW, 30, 2)
    assert p.remove == [("ev1", 11, True)]
    # gone from the export after it ran: forgotten, not deleted
    exp["calendar"] = []
    later = NOW + timedelta(days=10)
    p = plan(exp, state, later, 30, 2)
    assert p.forget == ["ev1"] and not p.remove

def test_plan_skips_past_and_far():
    exp = {"v": 1, "calendar": [{"id": "old", "title": "x", "start": 1796990000}, {"id": "far", "title": "y", "start": 1797000000 + 40 * 86400}]}
    p = plan(exp, {"events": {}}, NOW, 30, 2)
    assert not p.create

def test_want_limits_and_text():
    w = want_of({"id": "a", "title": "t" * 200, "start": 1797400000, "kind": "RAID", "size": 20, "lead": "Khong", "note": "n" * 2000}, 2)
    assert len(w.name) == 100 and len(w.description) <= 1000 and w.end - w.start == timedelta(hours=2)
    assert w.location.startswith("In game")

def test_ics():
    s = event_ics("ev1", "Chicken, Run; now", NOW, NOW + timedelta(hours=2), "line1\nline2", "Westfall").decode()
    assert "BEGIN:VEVENT" in s and r"SUMMARY:Chicken\, Run\; now" in s and r"DESCRIPTION:line1\nline2" in s
    assert all(len(l.encode()) <= 75 for l in s.split("\r\n"))

# --- the Discord side, with a fake server
class FakeEvent:
    seq = 100
    def __init__(self, store, **kw):
        FakeEvent.seq += 1; self.id = FakeEvent.seq; self.store = store; self.url = "https://discord.com/events/x"; self.__dict__.update(kw)
    async def edit(self, **kw): self.__dict__.update(kw)
    async def delete(self, reason=None): self.store.pop(self.id)

class FakeGuild:
    def __init__(self): self.events = {}
    async def create_scheduled_event(self, **kw):
        e = FakeEvent(self.events, **kw); self.events[e.id] = e; return e
    async def fetch_scheduled_event(self, i):
        import discord
        if i not in self.events:
            class R: status = 404; reason = "nf"
            raise discord.NotFound(R(), "gone")
        return self.events[i]

class FakeChannel:
    def __init__(self): self.sent = []
    async def send(self, *a, **kw): self.sent.append((a, kw))

class FakeClient:
    def __init__(self, g, ch): self.g, self.ch = g, ch
    def get_guild(self, i): return self.g
    def get_channel(self, i): return self.ch

def test_sync_end_to_end(tmp_path):
    from outlawbot.config import Config
    from zoneinfo import ZoneInfo
    sv = tmp_path / "OutlawOS.lua"; sv.write_text(SAMPLE, encoding="utf-8")
    cfg = Config(token="x", timezone=ZoneInfo("America/New_York"), guild_id=1, savedvars=str(sv), calendar_on=True, announce_channel_id=2)
    g, ch = FakeGuild(), FakeChannel()
    cs = CalendarSync(FakeClient(g, ch), cfg, str(tmp_path / "state.json"))
    exp = luaparse.read_file(str(sv), "OutlawOSExport")
    asyncio.run(cs.apply(plan(exp, cs.state, NOW, 30, 2)))
    assert len(g.events) == 1 and len(ch.sent) == 1
    ev = next(iter(g.events.values()))
    assert ev.name == 'Westfall "Chicken" Run' and ev.location.startswith("In game")
    assert json.loads((tmp_path / "state.json").read_text())["events"]["ev1"]["discord_id"] == ev.id
    # deleted by hand in Discord, then edited in game: made again
    g.events.clear()
    exp["calendar"][0]["title"] = "Chicken Run 2"
    asyncio.run(cs.apply(plan(exp, cs.state, NOW, 30, 2)))
    assert len(g.events) == 1 and next(iter(g.events.values())).name == "Chicken Run 2"
    # canceled in game: removed and said so
    exp["calendar"][0]["canceled"] = True
    asyncio.run(cs.apply(plan(exp, cs.state, NOW, 30, 2)))
    assert not g.events and "canceled" in ch.sent[-1][0][0]
