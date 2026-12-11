"""Uyghur: from its Latin spelling to its Arabic script.

Uyghur is written in an Arabic script in daily use, and nearly all Uyghur text
that a language model has read is in that script. A Whisper model trained for
Uyghur writes the Latin spelling instead (Uyghur Latin Yéziqi, ULY), because
Whisper has no Uyghur of its own and such models are trained through its Uzbek
setting. The two spellings match letter for letter, so the transcript can be
turned into the script the language model knows before it is translated.

The rules, in short:
  * one sign per sound; ch, gh, ng, sh and zh are one letter each;
  * an apostrophe keeps two letters apart that would otherwise read as one
    (n'g, s'h) and, before a vowel, marks the start of a syllable;
  * a vowel at the start of a word or after such an apostrophe is written
    with the sign hamza in front of it.

Only a text that is in this Latin spelling is converted. What Whisper writes
for Uyghur without such a model (letters of Azerbaijani or Uzbek, or Cyrillic)
is left as it is: by these rules it would turn into nonsense.
"""
import re
import unicodedata

HAMZA = "ئ"                     # ئ
VOWELS = {
    "a": "ا",                   # ا
    "e": "ە",                   # ە
    "é": "ې",              # é ې
    "ë": "ې",              # ë, an older way of writing é
    "i": "ى",                   # ى
    "o": "و",                   # و
    "u": "ۇ",                   # ۇ
    "ö": "ۆ",              # ö ۆ
    "ü": "ۈ",              # ü ۈ
}
PAIRS = {
    "ch": "چ",                  # چ
    "gh": "غ",                  # غ
    "ng": "ڭ",                  # ڭ
    "sh": "ش",                  # ش
    "zh": "ژ",                  # ژ
}
SINGLE = {
    "b": "ب", "p": "پ", "t": "ت", "j": "ج", "x": "خ",
    "d": "د", "r": "ر", "z": "ز", "s": "س", "f": "ف",
    "q": "ق", "k": "ك", "g": "گ", "l": "ل", "m": "م",
    "n": "ن", "h": "ھ", "w": "ۋ", "y": "ي",
    "v": "ۋ",                   # not a letter of the spelling; heard as w
}
MARKS = {",": "،", ";": "؛", "?": "؟"}
APOSTROPHES = "'’ʼ`"
LETTERS = set(VOWELS) | set(SINGLE)
WORD = re.compile(r"[^\W\d_]+(?:[%s][^\W\d_]+)*" % re.escape(APOSTROPHES))
# How much of a text may be in letters the spelling does not have before it is taken for
# something else than this spelling.
FOREIGN_LIMIT = 0.01


def word_to_arabic(word):
    """One word in the Latin spelling, in Arabic script; None if it has letters the spelling lacks."""
    w = unicodedata.normalize("NFC", word).lower()
    out, i, start = [], 0, True          # start: at the beginning of a syllable that needs hamza
    while i < len(w):
        ch = w[i]
        if ch in APOSTROPHES:
            start = i + 1 < len(w) and w[i + 1] in VOWELS
            i += 1
            continue
        if ch in VOWELS:
            out.append((HAMZA if start else "") + VOWELS[ch])
            start = False
            i += 1
            continue
        start = False
        pair = w[i:i + 2]
        # n + gh, as in qilinghan, far more often than ng + h: read "ngh" that way
        if pair == "ng" and w[i + 2:i + 3] == "h":
            out.append(SINGLE["n"])
            i += 1
            continue
        if pair in PAIRS:
            out.append(PAIRS[pair])
            i += 2
            continue
        if ch in SINGLE:
            out.append(SINGLE[ch])
            i += 1
            continue
        return None
    return "".join(out)


def to_arabic(text):
    """A text in the Latin spelling, in Arabic script. Words that are not in the spelling stay as they are."""
    def swap(m):
        return word_to_arabic(m.group(0)) or m.group(0)
    out = WORD.sub(swap, text)
    return "".join(MARKS.get(ch, ch) for ch in out)


def is_latin_spelling(text):
    """Is this text Uyghur in its Latin spelling, as far as its letters tell?

    True when it has letters, nearly all of them letters of the spelling. A text with the
    letters of Azerbaijani, Uzbek or Turkish (ə, ş, ç, ı, ğ), with Cyrillic or with Uyghur
    script itself is something else.
    """
    letters = foreign = 0
    for ch in unicodedata.normalize("NFC", text).lower():
        if ch.isalpha():
            letters += 1
            # c stands in ch. v is no letter of the spelling (it writes w), and is the mark of
            # Whisper's Uzbek, so it counts against the text although it can be converted.
            if (ch not in LETTERS and ch != "c") or ch == "v":
                foreign += 1
    return letters >= 20 and foreign <= letters * FOREIGN_LIMIT


def lines_for_model(lines):
    """The lines of a transcript as the language model should get them.

    Returns the lines in Arabic script if the transcript is in the Latin spelling; None if it
    is not, and the lines are to be given as they are.
    """
    if not is_latin_spelling("\n".join(lines)):
        return None
    return [to_arabic(line) for line in lines]
