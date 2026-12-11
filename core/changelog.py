"""Reads doc/whats_new.md for the "What's new" window (as in WSPR Logger).

The file holds short, plain-language notes for the users of the page, newest
first, one section per day of development:

    ## v.27112026 — A headline in a few words

    - **Short lead** — one or two sentences of what changed and what it means.

The technical history (Added / Changed / Fixed) stays in CHANGELOG.md and is not
shown in the window. The version label under the page title is the newest
heading, v.DDMMYYYY.
"""
import re

_HEAD = re.compile(r"^##\s+v\.(\d{2})(\d{2})(\d{4})\s*(?:[—–-]+\s*(.*))?$")
_LEAD = re.compile(r"^\*\*(.+?)\*\*\s*(?:[—–:-]+\s*)?(.*)$")


def _item(text):
    text = " ".join(text.split())
    m = _LEAD.match(text)
    if m:
        return {"lead": m.group(1).strip(), "text": m.group(2).strip()}
    return {"lead": "", "text": text}


def parse(text):
    """[{"date", "version", "headline", "items": [{"lead", "text"}]}], newest first."""
    entries, cur, bullet = [], None, None

    def flush():
        nonlocal bullet
        if bullet is not None and cur is not None:
            it = _item(" ".join(bullet))
            if it["lead"] or it["text"]:
                cur["items"].append(it)
        bullet = None

    for line in text.splitlines():
        h = _HEAD.match(line)
        if h:
            flush()
            dd, mm, yyyy, head = h.groups()
            cur = {"date": "%s-%s-%s" % (yyyy, mm, dd), "version": "v.%s%s%s" % (dd, mm, yyyy),
                   "headline": (head or "").strip(), "items": []}
            entries.append(cur)
            continue
        if line.startswith("- "):
            flush()
            bullet = [line[2:]]
        elif bullet is not None:
            if line.startswith("  ") and line.strip():
                bullet.append(line.strip())            # a wrapped line of the same bullet
            else:
                flush()
    flush()
    entries = [e for e in entries if e["items"]]
    entries.sort(key=lambda e: e["date"], reverse=True)
    return entries


def whats_new(text, limit=10):
    """The newest *limit* versions and the version label of the newest."""
    entries = parse(text)
    if not entries:
        return {"version": "", "latest": "", "entries": []}
    return {"version": entries[0]["version"], "latest": entries[0]["date"], "entries": entries[:limit]}
