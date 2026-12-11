"""Guides: the PDF documents in the doc/ folder that the page lists under "Guides".

The optional manifest doc/guides.json gives each file a title, a short description
and a date (and sets the order); a PDF that is not in the manifest is still listed,
with a title made from its file name. Only plain *.pdf names directly inside doc/
are ever served.

A manifest entry may name the LaTeX source of its PDF ("source": "src/<name>.tex").
The version and the date are then read from the two lines of that source

    \\newcommand{\\docversion}{3.7}
    \\newcommand{\\docdate}{2 December 2026}

so that the window shows what the document itself says, without the manifest having
to be edited at every new version. Without a source, or without those lines, the
"date" (and "version") of the manifest are shown.
"""
import json
import os
import re

_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*\.pdf$')
_SOURCE = re.compile(r'^src/[A-Za-z0-9][A-Za-z0-9._-]*\.tex$')
_VERSION = re.compile(r'\\newcommand\{\\docversion\}\{([0-9][0-9A-Za-z.]{0,11})\}')
_DATE = re.compile(r'\\newcommand\{\\docdate\}\{(\d{1,2}) ([A-Z][a-z]+) (\d{4})\}')
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"]


def is_safe_name(name):
    """True for a plain PDF file name (no path separators, no leading dot)."""
    return bool(name) and bool(_NAME.match(name)) and '..' not in name


def from_source(doc_dir, source):
    """(version, date as YYYY-MM-DD) as the LaTeX source of a document states them; "" for what it does not."""
    if not isinstance(source, str) or not _SOURCE.match(source) or ".." in source:
        return "", ""
    try:
        with open(os.path.join(doc_dir, *source.split("/")), encoding="utf-8", errors="replace") as fh:
            head = fh.read(20000)             # the two lines stand in the preamble
    except OSError:
        return "", ""
    v, d = _VERSION.search(head), _DATE.search(head)
    date = ""
    if d and d.group(2) in _MONTHS:
        date = "%s-%02d-%02d" % (d.group(3), _MONTHS.index(d.group(2)) + 1, int(d.group(1)))
    return (v.group(1) if v else ""), date


def list_guides(doc_dir):
    """Return [{file, title, description, version, date, size_kb}] for the PDFs in doc_dir."""
    manifest = []
    try:
        with open(os.path.join(doc_dir, "guides.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            manifest = [g for g in data if isinstance(g, dict) and isinstance(g.get("file"), str)]
    except (OSError, ValueError):
        pass
    meta = {g["file"]: g for g in manifest}
    try:
        present = {n for n in os.listdir(doc_dir) if is_safe_name(n) and os.path.isfile(os.path.join(doc_dir, n))}
    except OSError:
        return []
    ordered = [g["file"] for g in manifest if g["file"] in present]
    ordered += sorted(present - set(ordered))
    out = []
    for name in ordered:
        m = meta.get(name, {})
        version, date = from_source(doc_dir, m.get("source"))
        out.append({
            "file": name,
            "title": str(m.get("title") or name[:-4].replace("_", " ")),
            "description": str(m.get("description") or ""),
            "version": version or str(m.get("version") or ""),
            "date": date or str(m.get("date") or ""),
            "size_kb": round(os.path.getsize(os.path.join(doc_dir, name)) / 1024),
        })
    return out
