"""Reads one top-level table out of a WoW SavedVariables file.

WoW writes saved variables as Lua: `Name = { ["key"] = value, ... }`. This reads only the table named, so the
13 MB guild database next to it in the same file is never parsed.
"""
from __future__ import annotations

import re


class LuaError(ValueError):
    pass


_NUM = re.compile(r"-?(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ESC = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}


class _Reader:
    def __init__(self, text: str, pos: int):
        self.s, self.i = text, pos

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n":
                self.i += 1
            elif s.startswith("--", self.i):
                end = s.find("\n", self.i)
                self.i = n if end < 0 else end + 1
            else:
                break

    def peek(self) -> str:
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def expect(self, ch: str):
        if self.peek() != ch:
            raise LuaError(f"expected {ch!r} at {self.i}")
        self.i += 1

    def string(self) -> str:
        q = self.s[self.i]
        self.i += 1
        out = []
        s = self.s
        while True:
            if self.i >= len(s):
                raise LuaError("unterminated string")
            c = s[self.i]
            if c == q:
                self.i += 1
                return "".join(out)
            if c == "\\":
                nxt = s[self.i + 1]
                if nxt.isdigit():
                    m = re.match(r"\d{1,3}", s[self.i + 1:])
                    out.append(chr(int(m.group())))
                    self.i += 1 + len(m.group())
                    continue
                out.append(_ESC.get(nxt, nxt))
                self.i += 2
                continue
            out.append(c)
            self.i += 1

    def value(self):
        c = self.peek()
        if c == "{":
            return self.table()
        if c in "\"'":
            return self.string()
        m = _NUM.match(self.s, self.i)
        if m and m.group():
            self.i = m.end()
            t = m.group()
            if t.lower().startswith(("0x", "-0x")):
                return int(t, 16)
            v = float(t)
            return int(v) if v.is_integer() and "." not in t and "e" not in t.lower() else v
        m = _IDENT.match(self.s, self.i)
        if m:
            self.i = m.end()
            w = m.group()
            if w == "true":
                return True
            if w == "false":
                return False
            if w == "nil":
                return None
        raise LuaError(f"unexpected input at {self.i}: {self.s[self.i:self.i + 20]!r}")

    def table(self):
        self.expect("{")
        d: dict = {}
        arr: list = []
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                break
            if c == "[":
                self.i += 1
                key = self.value()
                self.expect("]")
                self.expect("=")
                d[key] = self.value()
            else:
                m = _IDENT.match(self.s, self.i)
                save = self.i
                if m and m.group() not in ("true", "false", "nil"):
                    self.i = m.end()
                    if self.peek() == "=":
                        self.i += 1
                        d[m.group()] = self.value()
                    else:
                        self.i = save
                        arr.append(self.value())
                else:
                    arr.append(self.value())
            if self.peek() in ",;":
                self.i += 1
        # A table that is only a list reads as a list; numeric keys 1..n read as a list too.
        if arr and not d:
            return arr
        if not arr and d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [d[k] for k in range(1, len(d) + 1)]
        for n, v in enumerate(arr, 1):
            d[n] = v
        return d


def read_global(text: str, name: str):
    """The value of the top-level `name = ...` in a SavedVariables file, or None when it is not there."""
    m = re.search(r"(?m)^" + re.escape(name) + r"\s*=\s*", text)
    if not m:
        return None
    return _Reader(text, m.end()).value()


def read_file(path: str, name: str):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return read_global(f.read(), name)
