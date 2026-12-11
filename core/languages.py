"""The languages Whisper knows, by the code it uses for them.

The list is that of whisper.cpp (g_lang in src/whisper.cpp) with the names written out in
English. A method with the language "auto" lets Whisper choose among them.
"""

import re

AUTO = "auto"
# What whisper.cpp writes to its log when it has detected the language of a piece of audio.
DETECTED = re.compile(r"auto-detected language: ([a-z]+) \(p = ([0-9.]+)\)")

WHISPER_LANGUAGES = {
    "af": "Afrikaans", "sq": "Albanian", "am": "Amharic", "ar": "Arabic", "hy": "Armenian",
    "as": "Assamese", "az": "Azerbaijani", "ba": "Bashkir", "eu": "Basque", "be": "Belarusian",
    "bn": "Bengali", "bs": "Bosnian", "br": "Breton", "bg": "Bulgarian", "my": "Burmese",
    "yue": "Cantonese", "ca": "Catalan", "zh": "Chinese (Mandarin)", "hr": "Croatian", "cs": "Czech",
    "da": "Danish", "nl": "Dutch", "en": "English", "et": "Estonian", "fo": "Faroese",
    "fi": "Finnish", "fr": "French", "gl": "Galician", "ka": "Georgian", "de": "German",
    "el": "Greek", "gu": "Gujarati", "ht": "Haitian Creole", "ha": "Hausa", "haw": "Hawaiian",
    "he": "Hebrew", "hi": "Hindi", "hu": "Hungarian", "is": "Icelandic", "id": "Indonesian",
    "it": "Italian", "ja": "Japanese", "jw": "Javanese", "kn": "Kannada", "kk": "Kazakh",
    "km": "Khmer", "ko": "Korean", "lo": "Lao", "la": "Latin", "lv": "Latvian",
    "ln": "Lingala", "lt": "Lithuanian", "lb": "Luxembourgish", "mk": "Macedonian", "mg": "Malagasy",
    "ms": "Malay", "ml": "Malayalam", "mt": "Maltese", "mi": "Maori", "mr": "Marathi",
    "mn": "Mongolian", "ne": "Nepali", "no": "Norwegian", "nn": "Norwegian (Nynorsk)", "oc": "Occitan",
    "ps": "Pashto", "fa": "Persian", "pl": "Polish", "pt": "Portuguese", "pa": "Punjabi",
    "ro": "Romanian", "ru": "Russian", "sa": "Sanskrit", "sr": "Serbian", "sn": "Shona",
    "sd": "Sindhi", "si": "Sinhala", "sk": "Slovak", "sl": "Slovenian", "so": "Somali",
    "es": "Spanish", "su": "Sundanese", "sw": "Swahili", "sv": "Swedish", "tl": "Tagalog",
    "tg": "Tajik", "ta": "Tamil", "tt": "Tatar", "te": "Telugu", "th": "Thai",
    "bo": "Tibetan", "tr": "Turkish", "tk": "Turkmen", "uk": "Ukrainian", "ur": "Urdu",
    "uz": "Uzbek", "vi": "Vietnamese", "cy": "Welsh", "yi": "Yiddish", "yo": "Yoruba",
}


def name(code, unknown="foreign"):
    """The English name of a language code; `unknown` for "auto" and for anything not in the list."""
    return WHISPER_LANGUAGES.get(code, unknown)


def choices():
    """[(code, name)] in the order of the names, for a list to choose from."""
    return sorted(WHISPER_LANGUAGES.items(), key=lambda kv: kv[1])


# Telling the languages of a translation apart. A language model asked for Finnish now and then
# answers in Swedish, or goes on in English: the commonest small words of a text show which it is.
NATIVE = {"en": "English", "fi": "suomi"}
SMALL_WORDS = {
    "fi": "ja että ei oli se joka mutta kun myös ovat tämä sekä kuin sen tai niin hän sitä siitä "
          "tässä kanssa vain nyt vielä eli koska jos mukaan jotka ole olla ollut tämän ovat on",
    "en": "the and of to is in that for was with as are by it this from at be has have an which "
          "were will their its not but or they",
    "sv": "och är att det som en ett för av på med den till inte har om så kan från var vid eller "
          "men också när sig ska där detta dessa än nu under efter",
    "de": "der die das und ist nicht mit von zu den auf für ein eine sich auch dem des wird sind "
          "wurde werden bei nach",
    "et": "ja on et ei oli see mis aga kui ka on selle või nii ta seda siis veel ning kes olid "
          "poolt kohta järgi",
}
SMALL_WORDS = {k: frozenset(v.split()) for k, v in SMALL_WORDS.items()}
LANGUAGE_WORDS = 40          # a text with fewer words in Latin letters than this is not judged


def written_in(text):
    """The language a text in Latin letters seems to be written in, of those above; "" if that is not clear."""
    words = re.findall(r"[a-zåäöüõßéèáàíóúñç]+", (text or "").lower())
    if len(words) < LANGUAGE_WORDS:
        return ""
    share = {code: sum(1 for w in words if w in small) / len(words) for code, small in SMALL_WORDS.items()}
    best = max(share, key=share.get)
    rest = max(v for k, v in share.items() if k != best)
    return best if share[best] >= 0.08 and share[best] >= rest * 1.5 else ""


def strayed(text, target):
    """The name of the language a text is written in, if that is clearly another one than the target; else ""."""
    found = written_in(text)
    return name(found) if found and found != target else ""


def spoken(job, unknown="foreign"):
    """(code, name) of the language of a job: the one set, or the one Whisper detected."""
    code = job["settings"].get("language", "")
    if code == AUTO:
        code = (job.get("detected") or {}).get("code", "")
    return code, name(code, unknown)


def detections(log_text):
    """Every language whisper.cpp reports to have detected in a piece of its log: [{"code", "name", "p"}]."""
    found = []
    for code, p in DETECTED.findall(log_text or ""):
        try:
            p = round(float(p), 2)
        except ValueError:
            p = None
        found.append({"code": code, "name": name(code, code), "p": p})
    return found
