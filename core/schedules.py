"""The station list: who is scheduled on a frequency, in which language, and when.

The list is EiBi's schedule of the current season (www.eibispace.de, by Eike Bierwirth), which
its README frees for use within third-party software. Kuulotin keeps one copy in its data
folder, <data_dir>/schedules, and works from that copy alone:

  - the copy is read when the program starts;
  - a newer one is looked for only when the copy is older than a number of days (seven), and
    the server is asked whether its file has changed before anything is downloaded;
  - without a connection the copy is used as it is, however old.

What the list says about an entry is kept as EiBi publishes it. Names for its codes come from
the tables in EiBi's README, which is fetched with the list.
"""
import calendar
import datetime
import email.utils
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from core import languages, profiles

SOURCE = "EiBi"
CREDIT = "EiBi shortwave schedules, by Eike Bierwirth"
HOME = "http://www.eibispace.de/"
MAX_BYTES = 8 * 1024 * 1024       # nothing larger is taken for a schedule or its README
MIN_ENTRIES = 100                 # a file with fewer lines than this is not a schedule
RETRY_S = 6 * 3600                # after a check that failed, the next one is not tried sooner
ROWS = 200                        # rows of one answer

DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_DAY = "(?:%s)" % "|".join(DAYS)
RANGE = re.compile(r"(%s)-(%s)$" % (_DAY, _DAY))
SOME = re.compile(r"%s(?:,?%s)*$" % (_DAY, _DAY))
NTH = re.compile(r"([1-5])\.(%s)$" % _DAY)
LAST = re.compile(r"Last(%s|[1-7])$" % _DAY)
DATE = re.compile(r"(\d{1,2})(%s)$" % "|".join(MONTHS))
# What EiBi writes into the days column when the broadcast cannot be counted on.
UNSURE = ("irr", "alt", "tent", "test", "harm", "imod", "Haj", "Ram")
# Signals that are not speech, as EiBi marks them in the language column.
SIGNALS = {"-CW": "Morse", "-EC": "empty carrier", "-HF": "HFDL (aircraft data)", "-MX": "music",
           "-TS": "time signal", "-TY": "teletype or other digital mode"}
# The aeronautical mobile bands on shortwave, in kHz: voice there is traffic with aircraft.
AERO_BANDS = ((2850, 3155), (3400, 3500), (4650, 4750), (5450, 5730), (6525, 6765), (8815, 9040),
              (10005, 10100), (11175, 11400), (13200, 13360), (15010, 15100), (17900, 18030),
              (21924, 22000), (23200, 23350))
# ISO 639-3, as EiBi's README gives it for a language, to the code Whisper knows the language by.
ISO3 = {
    "afr": "af", "sqi": "sq", "amh": "am", "arb": "ar", "hye": "hy", "asm": "as", "azj": "az", "aze": "az",
    "bak": "ba", "eus": "eu", "bel": "be", "ben": "bn", "bos": "bs", "bre": "br", "bul": "bg", "mya": "my",
    "yue": "yue", "cat": "ca", "cmn": "zh", "hrv": "hr", "ces": "cs", "dan": "da", "nld": "nl", "eng": "en",
    "est": "et", "ekk": "et", "fao": "fo", "fin": "fi", "fra": "fr", "glg": "gl", "kat": "ka", "deu": "de",
    "ell": "el", "guj": "gu", "hat": "ht", "hau": "ha", "haw": "haw", "heb": "he", "hin": "hi", "hun": "hu",
    "isl": "is", "ind": "id", "ita": "it", "jpn": "ja", "jav": "jw", "kan": "kn", "kaz": "kk", "khm": "km",
    "kor": "ko", "lao": "lo", "lat": "la", "lvs": "lv", "lav": "lv", "lin": "ln", "lit": "lt", "ltz": "lb",
    "mkd": "mk", "mlg": "mg", "plt": "mg", "zsm": "ms", "msa": "ms", "zlm": "ms", "mal": "ml", "mlt": "mt",
    "mri": "mi", "mar": "mr", "khk": "mn", "mon": "mn", "npi": "ne", "nep": "ne", "nor": "no", "nob": "no",
    "oci": "oc", "pbt": "ps", "pus": "ps", "pes": "fa", "prs": "fa", "fas": "fa", "pol": "pl", "por": "pt",
    "pan": "pa", "ron": "ro", "rus": "ru", "san": "sa", "srp": "sr", "sna": "sn", "snd": "sd", "sin": "si",
    "slk": "sk", "slv": "sl", "som": "so", "spa": "es", "sun": "su", "swh": "sw", "swc": "sw", "swe": "sv",
    "tgl": "tl", "tgk": "tg", "tam": "ta", "tat": "tt", "tel": "te", "tha": "th", "bod": "bo", "tur": "tr",
    "tuk": "tk", "ukr": "uk", "urd": "ur", "uzn": "uz", "uzb": "uz", "vie": "vi", "cym": "cy", "ydd": "yi",
    "yor": "yo",
}
# Other names a language is looked for by, which EiBi's own name for it does not hold: its name
# is Mandarin, and a listener types "chinese". By ISO 639-3; only the search uses them.
ALSO = {
    "cmn": "chinese", "yue": "chinese", "hak": "chinese", "nan": "chinese min nan hokkien", "wuu": "chinese shanghainese",
    "hsn": "chinese", "cdo": "chinese", "czh": "chinese", "uig": "uyghur", "hau": "hausa", "pes": "persian", "prs": "persian",
    "tgl": "filipino", "khm": "cambodian", "bel": "belarusian belorussian", "kir": "kyrgyz kirghiz", "ell": "hellenic",
    "bod": "tibetan", "adx": "tibetan", "khg": "tibetan", "arq": "arabic", "apd": "arabic", "pga": "arabic",
}
# A language with a broadcast method of its own that is not named after Whisper's code for it.
OWN_METHOD = {"uig": "ug_am"}
POINTS = {"C": "Central", "E": "Eastern", "N": "Northern", "S": "Southern", "W": "Western"}
# Country names of the README that are too long for a table.
SHORT = {"United Kingdom of Great Britain and Northern Ireland": "United Kingdom",
         "United States of America": "USA", "Russian Federation": "Russia"}


# --- the season ---------------------------------------------------------------

def _last_sunday(year, month):
    day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, day - (datetime.date(year, month, day).weekday() + 1) % 7)


def season_code(day):
    """The season a date falls into, as EiBi names its files: 'a26' (summer 2026), 'b26' (winter 2026/27).

    The seasons change on the last Sunday of March and of October.
    """
    if day < _last_sunday(day.year, 3):
        return "b%02d" % ((day.year - 1) % 100)
    if day < _last_sunday(day.year, 10):
        return "a%02d" % (day.year % 100)
    return "b%02d" % (day.year % 100)


def previous_season(code):
    year = int(code[1:])
    return "a%02d" % year if code[0] == "b" else "b%02d" % ((year - 1) % 100)


def season_text(code):
    """'b26' as it is said: winter 2026/27."""
    if not re.fullmatch(r"[ab]\d\d", code or ""):
        return ""
    year = 2000 + int(code[1:])
    return "summer %d" % year if code[0] == "a" else "winter %d/%02d" % (year, (year + 1) % 100)


# --- reading the two files --------------------------------------------------------

def parse_csv(data):
    """The entries of a sked-Xzz.csv file: semicolon-separated, Latin-1, one heading line.

    Returns (entries, skipped lines). An entry keeps what EiBi publishes, as it publishes it.
    """
    entries, skipped = [], 0
    for line in data.decode("latin-1").splitlines():
        f = [x.strip() for x in line.split(";")]
        if len(f) < 9 or f[0].startswith("kHz"):
            skipped += 0 if not line.strip() or f[0].startswith("kHz") else 1
            continue
        f += [""] * (11 - len(f))
        m = re.fullmatch(r"(\d{4})-(\d{4})", f[1])
        try:
            khz = float(f[0])
            t0, t1 = (int(g[:2]) * 60 + int(g[2:]) for g in m.groups())
        except (ValueError, AttributeError):
            skipped += 1
            continue
        if not 0 < khz < 3000000 or t0 > 1440 or t1 > 1440:
            skipped += 1
            continue
        stop = re.match(r"\d{4}", f[10])
        heard = re.search(r"\[(\d{4})\]", f[10])
        entries.append({
            "n": len(entries), "khz": khz, "t0": t0, "t1": t1, "days": f[2], "itu": f[3], "station": f[4],
            "lang": f[5], "target": f[6], "site": f[7],
            "p": int(f[8]) % 10 if f[8].isdigit() else 1,
            "start": f[9] if re.fullmatch(r"\d{4}", f[9]) else "", "stop": stop.group(0) if stop else "",
            "heard": heard.group(1) if heard else "",
        })
    return entries, skipped


def _plain(name):
    """'Albanian: Albania (Tosk)(3m), ...' as a name: Albanian; 'Arabic (300m)': Arabic."""
    return re.split(r":| \(", name)[0].strip()


def parse_readme(data):
    """The code tables of EiBi's README.TXT: languages, countries, target areas, transmitter sites.

    languages: code -> (name, ISO 639-3 or ''); countries and targets: code -> name;
    sites: country -> {site code -> name}, with '' for a country's only or main site.
    """
    tables = {"languages": {}, "countries": {}, "targets": {}, "sites": {}}
    part, country = "", ""
    for line in data.decode("latin-1").splitlines():
        head = re.match(r"\s{0,4}(I|II|III|IV)\)\s+(Language|Country|Target-area|Transmitter)", line)
        if head:                               # named once in the list of contents, then at each part
            part = {"I": "languages", "II": "countries", "III": "targets", "IV": "sites"}[head.group(1)]
            continue
        if part == "languages":
            m = re.match(r"\s{3}(\S{1,5})\s{2,}(\S.*?)(?:\s+\[([a-z]{3})(?:,[a-z]{3})*\])?\s*$", line)
            if m and (m.group(1)[0].isupper() or m.group(1)[0] == "-"):
                tables["languages"][m.group(1)] = (_plain(m.group(2)), m.group(3) or "")
        elif part == "countries":
            m = re.match(r"\s{3}([A-Z][A-Za-z]{0,2})\*?\s{2,}(\S.*?)\s*$", line)
            if m:
                name = re.sub(r"\s*\([^)]*\)", "", m.group(2)).strip(" *")
                tables["countries"][m.group(1)] = SHORT.get(name, name)
        elif part == "targets":
            m = re.match(r"\s{3}(\S+)\s+- (\S.*?)\s*$", line)
            if m and not m.group(1).endswith(".."):
                tables["targets"][m.group(1)] = re.sub(r"\s*[(,].*$", "", m.group(2))
        elif part == "sites":
            m = re.match(r"\s{3}([A-Z][A-Za-z]{0,2}):\s*(.*)$", line)
            rest = m.group(2) if m else line.strip() if line.startswith("        ") else None
            if m:
                country = m.group(1)
                tables["sites"].setdefault(country, {})
            if rest is None or not country:
                continue
            rest = re.sub(r"\s+except:?\s*$", "", rest)
            s = re.match(r"([A-Za-z0-9]{1,3})-(\S.*)$", rest)
            code, name = (s.group(1), s.group(2)) if s else ("", rest)
            name = re.sub(r"\s+\d{1,3}[NS]\d.*$", "", name).strip()        # the co-ordinates
            name = re.sub(r"\s*(\([^)]*\)|\"[^\"]*\")", "", name).strip(" ,")
            if name and code not in tables["sites"][country]:
                tables["sites"][country][code] = name
    return tables


# --- when an entry is on the air ---------------------------------------------------

def _day_rule(days, d):
    """Whether a broadcast with these 'days' runs on the date d: True, False, or None for 'cannot be said'."""
    if not days or days in ("LSB", "USB"):
        return True
    if days in UNSURE:
        return None
    wd = d.weekday()
    m = RANGE.match(days)
    if m:
        a, b = DAYS.index(m.group(1)), DAYS.index(m.group(2))
        return a <= wd <= b if a <= b else wd >= a or wd <= b
    if SOME.match(days):
        return DAYS[wd] in re.findall(_DAY, days)
    if re.fullmatch(r"[1-7]+", days):
        return str(wd + 1) in days
    m = NTH.match(days)
    if m:
        return DAYS[wd] == m.group(2) and (d.day - 1) // 7 + 1 == int(m.group(1))
    m = LAST.match(days)
    if m:
        want = int(m.group(1)) - 1 if m.group(1).isdigit() else DAYS.index(m.group(1))
        return wd == want and d.day + 7 > calendar.monthrange(d.year, d.month)[1]
    m = DATE.match(days)
    if m:
        return d.day == int(m.group(1)) and d.month == MONTHS.index(m.group(2)) + 1
    if days == "MF-15":
        return wd < 5 and d.day <= 15
    if days.startswith("alt") and days[3:] in DAYS:
        return None if DAYS[wd] == days[3:] else False
    return None


def _in_dates(e, d):
    """Whether the date lies in the part of the season the entry is given for (DDMM, no year)."""
    def key(ddmm):
        day, month = int(ddmm[:2]), int(ddmm[2:])
        # a winter season runs over the new year: October to December come before January to April
        return ((month + 6) % 12, day) if winter else (month, day)
    winter = season_code(d)[0] == "b"
    here = key("%02d%02d" % (d.day, d.month))
    try:
        return (not e["start"] or key(e["start"]) <= here) and (not e["stop"] or here <= key(e["stop"]))
    except ValueError:
        return True


def state(e, now):
    """What the list says about an entry at a moment (UTC): 'on', 'maybe', 'off', or 'out'.

    'out' is an entry that is not in use at this time of the year: marked inactive, kept for
    the other half of the year, or given for other dates of the season.
    """
    d = now.date()
    if e["p"] == 8 or (e["p"] == 4 and season_code(d)[0] != "b") or (e["p"] == 5 and season_code(d)[0] != "a"):
        return "out"
    minute = now.hour * 60 + now.minute
    t0, t1 = e["t0"], e["t1"]
    if t0 == t1 and t0 not in (0, 1440):       # 1241-1241: a moment, which says nothing about now
        running, began = None, d
    elif t0 < t1 or t0 == t1:
        running, began = (t0 <= minute < t1) or t0 == t1, d
    else:                                      # over midnight: the day is that of the start
        running, began = minute >= t0 or minute < t1, d if minute >= t0 else d - datetime.timedelta(days=1)
    if e["p"] == 6 and not _in_dates(e, began):
        return "out"
    if running is False:
        return "off"
    rule = _day_rule(e["days"], began)
    if rule is False:
        return "off"
    return "maybe" if rule is None or running is None else "on"


def remaining(e, now):
    """Minutes until an entry that is on the air ends; None for one that runs all day."""
    if (e["t0"], e["t1"]) in ((0, 1440), (0, 0)) or e["t0"] == e["t1"]:
        return None
    minute = now.hour * 60 + now.minute
    return e["t1"] - minute if e["t1"] > minute else e["t1"] + 1440 - minute


def next_start(e, now):
    """Minutes until an entry begins the next time within a day, by the list; None if it does not."""
    if e["t0"] == e["t1"] and e["t0"] not in (0, 1440):
        return None
    minute = now.hour * 60 + now.minute
    wait = e["t0"] - minute if e["t0"] > minute else e["t0"] + 1440 - minute
    then = now + datetime.timedelta(minutes=wait)
    return wait if state(e, then) in ("on", "maybe") else None


# --- names for the codes, and what follows for a transcription ----------------------------

def hhmm(minutes):
    return "%02d%02d" % divmod(minutes, 60)


def fmt_khz(khz):
    return ("%.3f" % khz).rstrip("0").rstrip(".")


def in_aero_band(khz):
    return any(a <= khz <= b for a, b in AERO_BANDS)


class StationList:
    """The copy of the list in the data folder, in memory, and its refreshing."""

    def __init__(self, folder, base_url, days=7, update=True, agent="Kuulotin"):
        self.folder = folder
        self.base_url = base_url.rstrip("/") + "/"
        self.days = max(1, days)
        self.update = update
        self.agent = agent
        self.lock = threading.Lock()           # the entries and tables in memory
        self.working = threading.Lock()        # one check at a time
        self.entries, self.tables = [], {"languages": {}, "countries": {}, "targets": {}, "sites": {}}
        self.status = {}
        self._choices = []
        self.said = (0.0, "")              # when the server was last asked by hand, and what came of it
        os.makedirs(folder, exist_ok=True)
        self._load()

    # the files
    def _path(self, name):
        return os.path.join(self.folder, name)

    def _load(self):
        try:
            with open(self._path("eibi.json"), encoding="utf-8") as f:
                status = json.load(f)
        except (OSError, ValueError):
            status = {}
        entries, tables = [], {"languages": {}, "countries": {}, "targets": {}, "sites": {}}
        try:
            with open(self._path("eibi.csv"), "rb") as f:
                entries, _ = parse_csv(f.read())
        except OSError:
            pass
        try:
            with open(self._path("eibi_readme.txt"), "rb") as f:
                tables = parse_readme(f.read())
        except OSError:
            pass
        for e in entries:
            self._describe(e, tables)
        counts = {}
        for e in entries:
            for code in e["langs"]:
                counts[code] = counts.get(code, 0) + 1
        choices = sorted(((code, self._language(code, tables), n) for code, n in counts.items()),
                         key=lambda c: (c[0].startswith("-"), c[1].lower()))
        with self.lock:
            self.entries, self.tables, self.status, self._choices = entries, tables, status, choices

    def _save_status(self, **changes):
        with self.lock:
            self.status = dict(self.status, **changes)
            status = dict(self.status)
        tmp = self._path("eibi.json.part")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(status, f, indent=1)
        os.replace(tmp, self._path("eibi.json"))

    # names
    @staticmethod
    def _language(code, tables):
        if code in SIGNALS:
            return SIGNALS[code]
        return tables["languages"].get(code, (code, ""))[0]

    @staticmethod
    def _target(code, tables):
        if not code:
            return ""
        t, c = tables["targets"], tables["countries"]
        if code in t:
            return t[code]
        if code in c:
            return c[code]
        if code[0] in POINTS and code[1:] in t:
            return "%s %s" % (POINTS[code[0]], t[code[1:]])
        return code

    @staticmethod
    def _site(e, tables):
        """The transmitter as a name: 'Kashi', and with its country when it stands abroad."""
        code, country = e["site"], e["itu"]
        m = re.match(r"/([A-Za-z]{1,3})(?:-(.+))?$", code)
        if m:
            country, code = m.group(1), m.group(2) or ""
        name = tables["sites"].get(country, {}).get(code, "")
        land = tables["countries"].get(country, country)
        if m:
            return "%s (%s)" % (name, land) if name else land
        return name

    def _describe(self, e, tables):
        """The readable half of an entry, and what a search looks at."""
        e["langs"] = [c for c in re.split(r"[,/]", e["lang"]) if c]
        e["language"] = ", ".join(self._language(c, tables) for c in e["langs"])
        e["country"] = tables["countries"].get(e["itu"], e["itu"])
        e["to"] = self._target(e["target"], tables)
        e["from"] = self._site(e, tables)
        also = " ".join(ALSO.get(tables["languages"].get(c, ("", ""))[1], "") for c in e["langs"])
        e["hay"] = " ".join((e["station"], e["language"], also, e["lang"], e["country"], e["itu"], e["to"],
                             e["target"], e["from"])).lower()

    # what the list knows
    def ready(self):
        return bool(self.entries)

    def language_choices(self):
        """(code, name, number of entries) of every language in the list, by name; signals last."""
        return self._choices

    def suggest(self, e):
        """The method and language a transcription of this entry would start from.

        Returns {'method': id or '', 'set_language': Whisper's code or '', 'why': a sentence}. The
        language is set only for a method that lets Whisper detect it. It is a suggestion from
        the language and the frequency, and no more.
        """
        langs, tables = e["langs"], self.tables
        if langs and all(c in SIGNALS for c in langs):
            return {"method": "", "set_language": "", "why": "The list has this as %s, not speech: the method is left as it is." % e["language"]}
        if not langs:
            return {"method": "", "set_language": "", "why": "The list names no language for this entry: the method is left as it is."}
        codes = []
        for c in langs:
            iso = tables["languages"].get(c, ("", ""))[1]
            codes.append((iso, ISO3.get(iso, "")))
        iso, whisper = codes[0] if len(codes) == 1 else ("", "")
        ssb = e["days"] in ("LSB", "USB") or in_aero_band(e["khz"])
        kind = "SSB" if ssb else "broadcast"
        if ssb:
            if "olmet" in e["station"] and whisper == "en":
                method = "en_volmet"
            elif whisper == "ru":
                method = "ru_util"
            elif whisper == "en" and in_aero_band(e["khz"]):
                method = "en_hf_air"
            else:
                method = "any_ssb"
        else:
            method = OWN_METHOD.get(iso) or ("%s_am" % whisper if whisper else "")
            if not profiles.get(method):
                method = "any_am"
        p = profiles.get(method)
        if not p:
            return {"method": "", "set_language": "", "why": ""}
        known = dict(languages.choices())
        language = whisper if p["language"] == "auto" and whisper in known else ""
        if p["language"] != "auto":
            why = "%s: the method %s is chosen." % (e["language"], p["name"])
        elif language:
            why = "%s: Kuulotin has no %s method of its own for it, so %s is chosen with the language set to %s." % (
                e["language"], kind, p["name"], known[language])
        elif len(langs) > 1:
            why = "%s: more than one language, so %s is chosen and Whisper detects the language." % (e["language"], p["name"])
        else:
            why = "%s: Whisper does not know this language by name, so %s is chosen and Whisper detects what it can." % (
                e["language"], p["name"])
        return {"method": method, "set_language": language, "why": why}

    def row(self, e, now, suggest=False):
        """An entry as a page or the start form wants it."""
        r = {
            "n": e["n"], "khz": e["khz"], "frequency": fmt_khz(e["khz"]),
            "time": "%s–%s" % (hhmm(e["t0"]), hhmm(e["t1"])), "days": e["days"],
            "station": e["station"], "language": e["language"], "country": e["country"],
            "to": e["to"], "from": e["from"], "state": state(e, now),
            "heard": "%s %s" % (MONTHS[int(e["heard"][:2]) - 1], 2000 + int(e["heard"][2:]))
                     if e["heard"] and 1 <= int(e["heard"][:2]) <= 12 else "",
        }
        if r["state"] in ("on", "maybe"):      # until when, for choosing the length of a recording
            r["ends_in"] = remaining(e, now)
            r["until"] = hhmm(e["t1"]) if r["ends_in"] is not None else ""
        if suggest:
            r.update(self.suggest(e))
            r["context"] = self.context(e)
        return r

    def programme(self, khz, now=None, station="", width=2.0, later=2):
        """What the list has on a frequency at this minute, and what begins there next.

        Returns (rows on the air, rows to come). On the air, an entry of the named station
        comes first. To come are the entries that begin soonest within a day, each with
        'starts_in' in minutes.
        """
        now = now or datetime.datetime.now(datetime.timezone.utc)
        with self.lock:
            near = [e for e in self.entries if abs(e["khz"] - khz) <= width + 1e-6]
        name = " ".join((station or "").lower().split())
        on, soon = [], []
        for e in near:
            if state(e, now) in ("on", "maybe"):
                on.append(e)
            else:
                wait = next_start(e, now)
                if wait is not None:
                    soon.append((wait, e))
        on.sort(key=lambda e: (not (name and name in e["station"].lower()), abs(e["khz"] - khz), e["t0"]))
        soon.sort(key=lambda x: (x[0], abs(x[1]["khz"] - khz), x[1]["station"]))
        rows = []
        for wait, e in soon[:later]:
            r = self.row(e, now)
            r["starts_in"] = wait
            rows.append(r)
        return [self.row(e, now) for e in on], rows

    def context(self, e):
        """A line for the context field: what the list says about the broadcast, without the station's name."""
        parts = []
        if e["langs"]:
            speech = not all(c in SIGNALS for c in e["langs"])
            parts.append("%s: %s" % ("Language" if speech else "Signal", e["language"]))
        if e["to"]:
            parts.append("Target: %s" % e["to"])
        when = "all day" if (e["t0"], e["t1"]) in ((0, 1440), (0, 0)) else "%s–%s UTC" % (hhmm(e["t0"]), hhmm(e["t1"]))
        parts.append("Scheduled %s on %s kHz" % (when, fmt_khz(e["khz"])))
        if e["from"]:
            parts.append("Transmitter: %s" % e["from"])
        return ". ".join(parts) + "."

    def get(self, n):
        with self.lock:
            return self.entries[n] if isinstance(n, int) and 0 <= n < len(self.entries) else None

    def search(self, text="", on_air=False, language="", width=5.0, now=None, limit=ROWS, suggest=False, khz=None,
               order=""):
        """Entries by frequency, words and language. Returns (rows, number found, the frequency asked for or None).

        Every word must occur in an entry: in its station, language, country, target or
        transmitter. A language is also found by the other names in ALSO. A number is a frequency in kHz, found within ± width. With a frequency the
        nearest come first and, among them, what is on the air; otherwise the order is by frequency.
        order sorts by a column whatever was asked: 'khz' (lowest first), 'utc' (earliest start
        first) or 'name' (stations from A to Z), each with '-' at its end for the reverse.
        """
        now = now or datetime.datetime.now(datetime.timezone.utc)
        words = []
        for w in (text or "").lower().split():
            number = w.replace(",", ".")
            # a frequency: three digits or more, or a number with decimals ("16.3"); "24" is a word
            if khz is None and re.fullmatch(r"\d{3,8}|\d{1,8}\.\d+", number) and 10 <= float(number) <= 30000:
                khz = float(number)
            else:
                words.append(w)
        with self.lock:
            entries = self.entries
        found = []
        for e in entries:
            if khz is not None and abs(e["khz"] - khz) > width + 1e-6:
                continue
            if language and language not in e["langs"]:
                continue
            if any(w not in e["hay"] for w in words):
                continue
            s = state(e, now)
            if on_air and s not in ("on", "maybe"):
                continue
            found.append((e, s))
        rank = {"on": 0, "maybe": 1, "off": 2, "out": 3}
        column = {"khz": lambda x: x[0]["khz"], "utc": lambda x: x[0]["t0"],
                  "name": lambda x: x[0]["station"].lower()}.get(order.rstrip("-"))
        if column:
            # equal values stay in the order of the frequencies, also when the column is reversed
            found.sort(key=lambda x: (x[0]["khz"], x[0]["t0"], x[0]["station"]))
            found.sort(key=column, reverse=order.endswith("-"))
        elif khz is not None:
            found.sort(key=lambda x: (abs(x[0]["khz"] - khz), rank[x[1]], x[0]["khz"], x[0]["t0"]))
        else:
            found.sort(key=lambda x: (x[0]["khz"], x[0]["t0"], x[0]["station"]))
        return [self.row(e, now, suggest) for e, _ in found[:limit]], len(found), khz

    # refreshing
    def summary(self, now=None):
        """The state of the copy, for the page."""
        now = now or time.time()
        with self.lock:
            s, n = dict(self.status), len(self.entries)
        checked, fetched = s.get("checked"), s.get("fetched")
        return {
            "source": SOURCE, "credit": CREDIT, "home": HOME, "entries": n, "season": (s.get("season") or "").upper(),
            "season_text": season_text(s.get("season")), "modified": s.get("last_modified", ""),
            "fetched": fetched, "checked": checked, "tried": s.get("tried"), "problem": s.get("problem", ""),
            "age_days": int((now - fetched) // 86400) if fetched else None,
            "update": self.update, "days": self.days,
            # the copy is of a season that is over: its times may no longer hold
            "past_season": bool(s.get("season")) and s.get("season") != season_code(
                datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()),
            "next": (checked + self.days * 86400) if checked and self.update else None,
        }

    def due(self, now=None):
        """Whether it is time to ask the server: never asked, a week since the last answer, or a new season."""
        now = now or time.time()
        with self.lock:
            s = dict(self.status)
        if s.get("problem") and now - s.get("tried", 0) < RETRY_S:
            return False
        if not s.get("checked") or not os.path.exists(self._path("eibi.csv")):
            return True
        if now - s["checked"] >= self.days * 86400:
            return True
        today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
        return season_code(today) != s.get("season") and now - s["checked"] >= 86400

    def _fetch(self, name, since=""):
        """One file from the server. Returns (HTTP status, bytes, Last-Modified)."""
        req = urllib.request.Request(self.base_url + name, headers={"User-Agent": self.agent})
        if since:
            req.add_header("If-Modified-Since", since)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise OSError("the file is larger than %d MB" % (MAX_BYTES // 1048576))
                return r.status, data, r.headers.get("Last-Modified", "")
        except urllib.error.HTTPError as err:
            return err.code, b"", ""

    def refresh(self, force=False, now=None):
        """Ask the server for a newer list if it is time, or at once with force. Returns a sentence.

        Nothing is asked while the copy is young. What is asked carries If-Modified-Since, so an
        unchanged file is not sent again. A failure changes nothing in the copy.
        """
        if not force and not self.due(now):
            return "The list is up to date."
        if not self.working.acquire(blocking=False):
            return "The list is being checked already."
        try:
            started = time.time() if now is None else now
            today = datetime.datetime.fromtimestamp(started, datetime.timezone.utc).date()
            with self.lock:
                s = dict(self.status)
            have = os.path.exists(self._path("eibi.csv"))
            try:
                season = season_code(today)
                tried = [season, previous_season(season)]
                for i, code in enumerate(tried):
                    since = s.get("last_modified", "") if have and s.get("season") == code else ""
                    status, data, modified = self._fetch("sked-%s.csv" % code, since)
                    # around the change of season the new file may not be there yet
                    if status in (403, 404) and i == 0:
                        continue
                    break
                if status == 304:
                    self._save_status(checked=started, tried=started, problem="")
                    self._readme(s, False)
                    return "The list on the server has not changed: EiBi %s, %d entries." % (code.upper(), len(self.entries))
                if status != 200:
                    raise OSError("the server answered %d for sked-%s.csv" % (status, code))
                entries, _ = parse_csv(data)
                if len(entries) < MIN_ENTRIES:
                    raise OSError("the file received is not a schedule (%d entries)" % len(entries))
                tmp = self._path("eibi.csv.part")
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, self._path("eibi.csv"))
                self._save_status(season=code, last_modified=modified, fetched=started, checked=started,
                                  tried=started, problem="")
                self._readme(s, True)
                self._load()
                return "A new list was fetched: EiBi %s, %d entries." % (code.upper(), len(entries))
            except (OSError, ValueError) as err:
                if isinstance(err, urllib.error.URLError) or isinstance(err, TimeoutError):
                    host = urllib.parse.urlparse(self.base_url).hostname or self.base_url
                    problem = "The list could not be checked: no connection to %s (%s)." % (
                        host, str(getattr(err, "reason", err)).rstrip("."))
                else:
                    problem = "The list could not be checked: %s." % str(err).rstrip(".")
                self._save_status(tried=started, problem=problem)
                return problem + (" The copy that is here is used." if have else "")
        finally:
            self.working.release()

    def _readme(self, s, anew):
        """The README with the code tables: fetched with a new list, or when it is missing."""
        have = os.path.exists(self._path("eibi_readme.txt"))
        if have and not anew:
            return
        try:
            status, data, modified = self._fetch("README.TXT", s.get("readme_modified", "") if have else "")
            if status == 200 and parse_readme(data)["languages"]:
                tmp = self._path("eibi_readme.txt.part")
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, self._path("eibi_readme.txt"))
                self._save_status(readme_modified=modified)
                if not anew:
                    self._load()
        except (OSError, ValueError):
            pass                               # the codes stay codes until the next check

    def watch(self):
        """A thread that checks once at the start and then looks every hour whether it is time."""
        if not self.update:
            return

        def loop():
            while True:
                try:
                    self.refresh()
                except Exception:              # the list is a help, never a reason to stop
                    pass
                time.sleep(3600)
        threading.Thread(target=loop, daemon=True, name="station-list").start()
