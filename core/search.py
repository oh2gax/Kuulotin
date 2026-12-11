"""Search in the texts of the results: transcripts, translations and summaries.

A query is a row of words; a result is found when every one of them occurs in
its texts. Upper and lower case are the same.

  north korea        both words, anywhere in the texts of a result
  "north korea"      the two words next to each other, in this order
  korea*             * stands for any number of letters: Korea, Korean, Koreans
  wom?n              ? stands for one letter: woman, women

A word is found as a whole word: korea does not find Korean. Chinese, Japanese,
Korean, Thai and other scripts written without spaces are found anywhere, and a
word or figure set directly against such characters still counts as a word.

The page of one result marks the places in its texts in the browser. The rules
are repeated there (findWord and findTerms in static/js/app.js): change both.
"""
import bisect
import re
import unicodedata

from . import radio

MAX_QUERY = 200          # characters of a query that are read
MAX_TERMS = 8
MAX_STARS = 3            # wildcards * read in one word
SNIPPETS = 3             # places shown per text
AROUND = 70              # characters shown on each side of a place
AROUND_DENSE = 28        # the same for scripts without spaces, whose characters are words

# What counts as part of a word: letters, digits, and the marks written onto letters.
WORD = r"\ẁ-֑ͯ-ׇً-ٟऀ-෿"
DENSE = r"\u0E00-\u0EFF\u1000-\u109F\u1780-\u17FF\u2E80-\U0010FFFF"       # scripts written without spaces
LETTER = "(?![%s])[%s]" % (DENSE, WORD)
KINDS = (("station", "Station"), ("translation", "Translation"), ("transcript", "Transcript"), ("summary", "Summary"))


def _spaced(ch):
    """Is this a letter of a script that puts spaces between its words?"""
    c = ord(ch)
    return not (0x0E00 <= c <= 0x0EFF or 0x1000 <= c <= 0x109F or 0x1780 <= c <= 0x17FF or c >= 0x2E80)


def _word(word):
    """A regular expression for one word of the query, or "" if it is wildcards only."""
    word = re.sub(r"\*+", "*", word)
    if not word.strip("*?"):
        return ""
    if not all(_spaced(ch) for ch in word):
        word = word.replace("*", "")          # found anywhere as it is: a * adds nothing
    stars, out = 0, []
    for ch in word:
        if ch == "*":
            stars += 1
            out.append("(?:%s){0,40}" % LETTER if stars <= MAX_STARS else "")
        else:
            out.append("(?:%s)" % LETTER if ch == "?" else re.escape(ch))
    first, last = word[0], word[-1]
    # A word ends where no letter of a script with spaces follows: Chinese beside it does not count.
    before = "(?<!%s)" % LETTER if first in "*?" or (first.isalnum() and _spaced(first)) else ""
    after = "(?!%s)" % LETTER if last in "*?" or (last.isalnum() and _spaced(last)) else ""
    return before + "".join(out) + after


def parse(query):
    """The terms of a query: a list of (text as typed, compiled expression)."""
    query = unicodedata.normalize("NFC", (query or "")[:MAX_QUERY])
    query = query.replace("“", '"').replace("”", '"').replace("„", '"')
    terms = []
    for phrase, word in re.findall(r'"([^"]*)"|(\S+)', query):
        words = [w for w in (_word(x) for x in (phrase.split() if phrase else [word.strip('"')])) if w]
        if not words:
            continue
        shown = '"%s"' % " ".join(phrase.split()) if phrase and len(words) > 1 else (phrase.strip() or word.strip('"'))
        try:
            terms.append((shown, re.compile(r"[^\w]{1,4}".join(words), re.IGNORECASE)))
        except re.error:
            continue
        if len(terms) == MAX_TERMS:
            break
    return terms


def texts(job):
    """The texts of a job that can be searched: kind -> (label, text, line starts or None)."""
    s = job.get("settings") or {}
    found = {}
    noted = radio.log_line(job)                 # the frequency and the station, where they were noted
    if noted:
        found["station"] = ("Station and frequency", noted, None)
    segs = [g for g in job.get("segments") or [] if (g.get("text") or "").strip()]
    if segs:
        lines, starts, at = [], [], 0
        for g in segs:
            line = g["text"].strip()
            starts.append((at, g.get("t0")))
            lines.append(line)
            at += len(line) + 1
        found["transcript"] = ("Transcript", "\n".join(lines), starts)
    elif (job.get("transcript") or "").strip():
        found["transcript"] = ("Transcript", job["transcript"].strip(), None)

    label = s.get("llm_title") or "%s translation" % s.get("target_name", "English")
    answer = re.sub(r"(?m)^#+ .*\n?", "", job.get("llm_text") or "").strip()      # without its headings
    live = "\n".join(g["en"].strip() for g in segs if (g.get("en") or "").strip())
    if answer or live:
        found["translation"] = (label, "\n".join(t for t in (answer, live) if t), None)

    summary = ((job.get("summary") or {}).get("text") or "").strip()
    if summary:
        made = job.get("summary") or {}
        # a text translated in full sits where the summary does
        label = "%s translation, in full" % made.get("language_name", "") if made.get("length") == "full" else "Summary"
        found["summary"] = (label.strip(), summary, None)
    return {k: (lbl, unicodedata.normalize("NFC", text), starts) for k, (lbl, text, starts) in found.items()}


def _time_at(starts, pos):
    """The time of the transcript line that holds a place of the text."""
    t = None
    for at, t0 in starts:
        if at > pos:
            break
        t = t0
    return t


def _snippets(text, places, starts):
    """Up to SNIPPETS pieces of the text around the places found; those with most of the terms first."""
    sample = text[:300]
    around = AROUND_DENSE if sum(not _spaced(ch) for ch in sample) * 3 > len(sample) else AROUND

    begins = [p[0] for p in places]

    def score(i):                       # how many of the terms stand within reach of this place
        a, b, _ = places[i]
        near = places[bisect.bisect_left(begins, a - around):bisect.bisect_right(begins, b + around)]
        return len({t for x, y, t in near if y <= b + around})

    chosen = []
    for i in sorted(range(len(places)), key=lambda i: (-score(i), places[i][0])):
        a, b, _ = places[i]
        lo, hi = max(0, a - around), min(len(text), b + around)
        if any(lo < h and l < hi for l, h in chosen):
            continue
        chosen.append((lo, hi))
        if len(chosen) == SNIPPETS:
            break

    out = []
    for lo, hi in sorted(chosen):
        # begin and end at a word, not in the middle of one
        if lo > 0:
            m = re.search(r"\s", text[lo:lo + 20])
            lo += m.end() if m else 0
        if hi < len(text):
            m = re.search(r"\s\S*$", text[max(lo, hi - 20):hi])
            hi = max(lo, hi - 20) + m.start() if m else hi
        parts, at, first = [], lo, None
        for a, b, _ in places[bisect.bisect_left(begins, lo):bisect.bisect_right(begins, hi)]:
            if a < at or b > hi:
                continue
            first = a if first is None else first
            if a > at:
                parts.append((text[at:a].replace("\n", " "), False))
            parts.append((text[a:b].replace("\n", " "), True))
            at = b
        if at < hi:
            parts.append((text[at:hi].replace("\n", " "), False))
        out.append({"time": _time_at(starts, lo if first is None else first) if starts else None, "parts": parts,
                    "cut_before": lo > 0, "cut_after": hi < len(text)})
    return out


def find(job, terms, where="all"):
    """Where the terms occur in a job: a list of hits per text, or [] if a term is missing."""
    available = texts(job)
    if where in available:
        available = {where: available[where]}
    elif where != "all":
        return []
    missing = set(range(len(terms)))
    hits = []
    for kind, _ in KINDS:
        if kind not in available:
            continue
        label, text, starts = available[kind]
        places = []
        for n, (_, rx) in enumerate(terms):
            for m in rx.finditer(text):
                if m.end() > m.start():
                    places.append((m.start(), m.end(), n))
                    missing.discard(n)
        if not places:
            continue
        places.sort()
        kept, end = [], -1                      # places that overlap count once
        for a, b, n in places:
            if a >= end:
                kept.append((a, b, n))
                end = b
        hits.append({"kind": kind, "label": label, "count": len(kept), "snippets": _snippets(text, kept, starts)})
    return [] if missing else hits
