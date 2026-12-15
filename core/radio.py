"""The frequency and the station of a recording: two optional notes for the listening log.

Neither is needed for a transcript. They are kept with a result so that the list of results
can be read, sorted and searched as a log of what was heard where. The name of the station is
also told to the language model, before the context (told_context).
"""
import re

MAX_KHZ = 3000000.0          # 3 GHz: above this nothing is taken for a frequency
STATION_MAX = 80             # characters of a station's name that are kept
UNITS = {"hz": 0.001, "khz": 1.0, "mhz": 1000.0, "ghz": 1000000.0}
# What a file name says about its sound, not about the radio: "audio_16kHz.wav".
SAMPLE_RATES = (8.0, 11.025, 12.0, 16.0, 22.05, 24.0, 32.0, 44.1, 48.0, 88.2, 96.0, 192.0)
# The modes receivers write into the names of their recordings, after the frequency.
MODES = ("am|amn|amw|sam|sal|sau|sas|qam|usb|usn|lsb|lsn|ssb|cw|cwn|cwu|cwl|nbfm|nnfm|nfm|wfm|fm|"
         "iq|drm|dsb|ecss|rtty|fsk|fax")
WITH_UNIT = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)[ _]?(hz|khz|mhz|ghz)(?![a-z])", re.I)
BEFORE_MODE = re.compile(r"(?<![\d.,])(\d{3,9}(?:\.\d{1,3})?|\d{1,2}\.\d{1,3})[ _\-](?:%s)(?![a-z\d])" % MODES, re.I)


def _khz(number, unit):
    try:
        khz = float(number.replace(",", ".")) * UNITS[unit.lower()]
    except (ValueError, KeyError):
        return None
    return round(khz, 3) if 0 < khz <= MAX_KHZ else None


def parse_frequency(text):
    """A frequency as it is typed, in kHz; None if the text is not one.

    Without a unit the number is kHz. A comma is a decimal comma, spaces only group the digits:
    "12045", "12 045", "3699,5", "7.1 MHz", "12045000 Hz".
    """
    t = " ".join((text or "").replace(" ", " ").split()).lower()
    m = re.fullmatch(r"(\d[\d ']*(?:[.,]\d+)?) ?(hz|khz|mhz|ghz)?", t)
    if not m:
        return None
    return _khz(m.group(1).replace(" ", "").replace("'", ""), m.group(2) or "khz")


def frequency_from_name(name):
    """The frequency a receiver wrote into the name of a recording, in kHz, or None.

    Read are a number with its unit ("12045kHz", "12.045 MHz", "12045000Hz") and a number that
    stands before the mode, as KiwiSDR writes it ("..._12044.64_am.wav"). A whole number before
    a mode that is too large for kHz is Hz. The sample rate of the file is not a frequency.
    """
    name = name or ""
    for number, unit in WITH_UNIT.findall(name):
        khz = _khz(number, unit)
        if khz and not (unit.lower() == "khz" and khz in SAMPLE_RATES):
            return khz
    for number in BEFORE_MODE.findall(name):
        khz = _khz(number, "hz" if "." not in number and float(number) > 60000 else "khz")
        if khz:
            return khz
    return None


def fmt_frequency(khz):
    """A frequency for the page: "12045 kHz", "12044.64 kHz"; "" for none."""
    if not isinstance(khz, (int, float)) or khz <= 0:
        return ""
    text = ("%.3f" % khz).rstrip("0").rstrip(".")
    return text + " kHz"


def clean_station(text):
    """A station's name as it is kept: one line, without control characters."""
    text = "".join(ch if ch.isprintable() else " " for ch in (text or ""))
    return " ".join(text.split())[:STATION_MAX].strip()


def told_context(job, key="context"):
    """The context as the language model is given it: the station of the result, then the context.

    The station is read when the request is written, so a station noted or changed later is
    used by the next translation or summary. It is left out when the context names it already.
    """
    context = (job.get(key) or "").strip()
    station = clean_station(job.get("station") or "").rstrip(".")
    if not station or station.lower() in context.lower():
        return context
    return ("Station: %s. %s" % (station, context)).strip()


def log_line(job):
    """Frequency and station of a job in one line, for a list and for the search: "12045 kHz CNR 1"."""
    return " ".join(x for x in (fmt_frequency(job.get("frequency_khz")), job.get("station") or "") if x)


def stations(jobs, limit=40):
    """The names of the stations noted so far, the most recent first, each once."""
    seen, out = set(), []
    for job in jobs:
        name = job.get("station") or ""
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
            if len(out) >= limit:
                break
    return out
