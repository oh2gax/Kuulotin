"""The work on one recording: clean the audio, transcribe, correct and translate.

The steps are those of the study log (and of the zh-radio script):
  1. ffmpeg     -> 16 kHz mono WAV, with the method's audio filter
  2. whisper    -> transcript with times, voice activity detection in front
  3. llama      -> optional: corrections and a translation, from the language model

A live job has another first step: it listens to a sound device and transcribes
piece by piece while it records (core/live.py). Steps 1 and 3 follow as usual;
step 2 is left out, because the transcript is there already.
"""
import json
import os
import re
import shlex
import subprocess
import time
import urllib.error
import urllib.request
import wave

from core import languages, live, profiles, radio, uyghur

SEG_LINE = re.compile(
    r"^\[(\d\d):(\d\d):(\d\d)[.,](\d{3}) --> (\d\d):(\d\d):(\d\d)[.,](\d{3})\]\s?(.*)$")
SRT_TIME = re.compile(
    r"(\d\d):(\d\d):(\d\d)[.,](\d{3}) --> (\d\d):(\d\d):(\d\d)[.,](\d{3})")


class StepError(Exception):
    """A step failed in a way the user can act on; the text is shown on the page."""


class Discarded(Exception):
    """The user threw a live session away while it ran."""


class Stopped(Exception):
    """The user asked a waiting or running job to stop."""


# A method that lets Whisper detect the language: the language is asked for at several places
# of the recording, not only at its beginning, and the places vote.
DETECT_SAMPLES = 5                        # at most this many places
DETECT_SAMPLE_S = 40                      # each this long; Whisper hears up to 30 s of its speech
PROCESSING = re.compile(r"processing '([^']+)'")


def _secs(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _tail(path, lines=12):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:]).strip()
    except OSError:
        return ""


def model_file(cfg, name):
    return os.path.join(cfg.models_dir, "ggml-%s.bin" % name)


def list_models(cfg):
    """Whisper models and detection models found in the whisper.cpp models folder."""
    whisper, vad = [], []
    try:
        names = sorted(os.listdir(cfg.models_dir))
    except OSError:
        names = []
    for n in names:
        if not (n.startswith("ggml-") and n.endswith(".bin")) or "for-tests" in n:
            continue
        short = n[5:-4]
        (vad if short.startswith("silero") else whisper).append(short)
    return whisper, vad


def llama_get(cfg, path, timeout=3):
    try:
        with urllib.request.urlopen(cfg.llama_url + path, timeout=timeout) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def llama_models(cfg):
    data = llama_get(cfg, "/v1/models")
    try:
        return sorted(m["id"] for m in data["data"] if m.get("id") and m["id"] != "default")
    except (TypeError, KeyError):
        return []


def whisper_command(cfg, s, wav, out_prefix):
    """The whisper-cli command for the settings s, as a list of arguments."""
    cmd = [cfg.whisper_cli,
           "-m", model_file(cfg, s["whisper_model"]),
           "-f", wav, "-l", s["language"], "-mc", str(s["max_context"]),
           "--vad", "-vm", model_file(cfg, s["vad_model"]),
           "-vt", "%.2f" % s["vad_threshold"],
           "-vmsd", str(s["vad_max_speech_s"]),
           "-vsd", str(s["vad_min_silence_ms"]),
           "-vp", str(s["vad_speech_pad_ms"]),
           "-otxt", "-osrt", "-of", out_prefix]
    if s.get("prompt"):
        cmd += ["--prompt", s["prompt"]]
    return cmd


def detect_command(cfg, s, wavs):
    """whisper-cli asked only for the language of each of several files; the model is loaded once."""
    cmd = [cfg.whisper_cli, "-m", model_file(cfg, s["whisper_model"]), "-l", "auto", "-dl",
           "--vad", "-vm", model_file(cfg, s["vad_model"]), "-vt", "%.2f" % s["vad_threshold"]]
    for wav in wavs:
        cmd += ["-f", wav]
    return cmd


def cut_samples(wav_path, folder, count=DETECT_SAMPLES, length=DETECT_SAMPLE_S):
    """Cut pieces spread evenly over a WAV file -> [(start_s, path)]. None for a short file."""
    with wave.open(wav_path, "rb") as w:
        rate, frames = w.getframerate(), w.getnframes()
        seconds = frames / float(rate)
        n = min(count, int(seconds // length))
        if n < 2:
            return None                   # too short to ask at more than one place
        out = []
        for k in range(n):
            start = (seconds - length) * k / (n - 1)
            w.setpos(int(start * rate))
            data = w.readframes(int(length * rate))
            path = os.path.join(folder, "detect_%d.wav" % (k + 1))
            with wave.open(path, "wb") as piece:
                piece.setparams((w.getnchannels(), w.getsampwidth(), rate, 0, "NONE", "not compressed"))
                piece.writeframes(data)
            out.append((round(start, 1), path))
    return out


def count_votes(samples, log_text):
    """What whisper-cli wrote about each sample -> the language most of them agree on.

    Returns {"code", "name", "p", "agree", "of", "samples": [{"at", "code", "name", "p"}]} or None.
    A sample without speech in it has no language and does not vote.
    """
    by_path, current = {}, None
    for line in log_text.splitlines():
        m = PROCESSING.search(line)
        if m:
            current = m.group(1)
            continue
        found = languages.detections(line)
        if found and current:
            by_path[current] = found[0]
    votes, listed = {}, []
    for at, path in samples:
        d = by_path.get(path)
        listed.append(dict({"at": at}, **(d or {"code": "", "name": "", "p": None})))
        if d:
            votes.setdefault(d["code"], []).append(d["p"] or 0.0)
    if not votes:
        return None
    code, ps = max(votes.items(), key=lambda kv: (sum(kv[1]), len(kv[1])))
    return {"code": code, "name": languages.name(code, code), "p": round(sum(ps) / len(ps), 2),
            "agree": len(ps), "of": sum(len(v) for v in votes.values()), "samples": listed}


# A summary of a finished job, made only when the user asks for one.
SUMMARY_INPUT_TOKENS = 4500               # a longer text is read in parts first
# length -> (what the model is asked for, most tokens of the answer, how the page names it)
SUMMARY_LENGTHS = {
    "points": ("as a list of its items, one line for each item, every line starting with '- '", 700,
               "One line per item"),
    "short": ("in at most three sentences, about 50 words", 250, "Short, about 50 words"),
    "medium": ("in about 150 words", 550, "Medium, about 150 words"),
    "long": ("in about 350 words, in paragraphs", 1200, "Long, about 350 words"),
    "detailed": ("in about 700 words, in paragraphs", 2500, "Detailed, about 700 words"),
    "extensive": ("in about 1500 words, in paragraphs", 5200, "Extensive, about 1500 words"),
    # no summary: the whole text, translated into the language chosen
    "full": ("", None, "Translate all, nothing left out"),
}
# The two longest are handled apart. A summary is never asked longer than half of its text, and
# when text and summary do not fit one request together, the text is cut into sections and the
# summary is written section by section, in the order of the text.
SUMMARY_WORDS = {"detailed": 700, "extensive": 1500}
SUMMARY_BUDGET_TOKENS = 6500              # text and summary of one request together (a context of 8192 less prompt and margin)
SUMMARY_SECTION_TOKENS = 3000             # the text of one section
SUMMARY_SECTION_HOW = ("in about %d words, in paragraphs. It is one section of a longer summary that is put "
                       "together in the order of the text: begin with the content, and write no introduction "
                       "and no conclusion")
SUMMARY_PROMPT = (
    "Context: {context}\n"
    "The text below is {what}. Write a summary of it in {language}, {how}.\n\n"
    "- Say what the text reports, the most important first. In a news bulletin keep the news "
    "items apart.\n"
    "- Use only what is in the text. Add no background, no explanation and no opinion.\n"
    "- Keep names, places, dates and numbers as they are in the text.\n"
    "- A mark [?] in the text is a place that was unclear: leave out what rests on it, or keep the mark.\n"
    "- If the text is two-way radio traffic and not a broadcast, say who talked with whom and about what.\n"
    "- Plain text only: no heading, no bold marks, no tables.\n\n"
    "{text}"
)


# "Translate all": the whole text into another language, paragraph for paragraph. A long text is
# translated in parts; a part and its translation must fit one request together.
FULL_PART_TOKENS = 1500
FULL_AGAIN = (" Important: an answer to this request was written in %(other)s. That is wrong: write the "
              "whole translation in %(target)s.")
FULL_PROMPT = (
    "Context: {context}\n"
    "The text below is {what}. Translate it into {language}, in full.{again}\n\n"
    "- Translate every sentence. Leave nothing out, shorten nothing and add nothing.\n"
    "- Keep the paragraphs: one paragraph of the text is one paragraph of the translation, in the same order.\n"
    "- Write names of people and places in the spelling usual in {language}; keep dates and numbers as they are.\n"
    "- Keep every mark [?] where it stands: it marks a place that was unclear.\n"
    "- A word that stands in another language or script in the text stays as it is.\n"
    "- Plain text only: no heading, no remark before or after the translation, no bold marks.\n\n"
    "{text}"
)


def source_language(job, kind):
    """The code of the language the text of a summary is in: of the translation, or of the speech."""
    if kind in ("translation", "tidied"):
        return job["settings"].get("target", "en")
    return languages.spoken(job)[0]


def split_long(line, budget):
    """A paragraph too long for one request, cut at the ends of sentences into pieces that fit."""
    if estimate_tokens(line) <= budget:
        return [line]
    pieces, cur = [], ""
    for sentence in re.split(r"(?<=[.!?\u3002\uff01\uff1f\u061f\u06d4])\s+|(?<=[\u3002\uff01\uff1f])", line):
        if not sentence:
            continue
        if cur and estimate_tokens(cur + " " + sentence) > budget:
            pieces.append(cur)
            cur = sentence
        else:
            cur = (cur + " " + sentence).strip()
    if cur:
        pieces.append(cur)
    return pieces


def summary_tokens(words):
    """The most tokens a summary of so many words may take: Finnish needs about three a word."""
    return int(words * 3.4) + 100


def count_words(text):
    """The words of a text; for a script written without spaces, an estimate from its tokens."""
    dense = sum(1 for ch in text if ord(ch) >= 0x2E80)
    return len(text.split()) if dense * 3 < len(text) else int(estimate_tokens(text) * 0.6)


def summary_source(job):
    """The text a summary is made from -> (kind, text, how the model is told what it is).

    The translation if there is one, as it is the text the reader reads; otherwise the transcript.
    """
    s = job["settings"]
    sections = job.get("llm_sections") or {}
    heads = s.get("llm_headings") or []
    main = sections.get(heads[-1]) if heads else None
    if main and main.strip() and job["steps"].get("llm", {}).get("state") == "done":
        if s.get("llm_title"):
            return "tidied", main, "radio traffic that was transcribed by speech recognition and then written out plainly"
        return "translation", main, ("a translation into %s of a radio transcript made by speech recognition"
                                     % s.get("target_name", "English"))
    return "transcript", job.get("transcript") or "", ("a transcript of %s radio speech, made by speech recognition"
                                                         % languages.spoken(job)[1])


def parse_srt(path):
    segs = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            blocks = f.read().replace("\r", "").strip().split("\n\n")
    except OSError:
        return segs
    for b in blocks:
        lines = b.split("\n")
        for i, line in enumerate(lines):
            m = SRT_TIME.search(line)
            if m:
                g = m.groups()
                text = " ".join(x.strip() for x in lines[i + 1:]).strip()
                if text:
                    segs.append({"t0": _secs(*g[:4]), "t1": _secs(*g[4:]), "text": text})
                break
    return segs


def split_sections(text, headings):
    """Cut the language model's answer at its headings.

    Returns {heading: text}; empty when the first heading is not found, in
    which case the page shows the answer as it came.
    """
    marks = []
    for h in headings:
        m = re.search(r"(?im)^[ \t#*]*%s[ \t*:]*$" % re.escape(h), text)
        if m:
            marks.append((m.start(), m.end(), h))
    if not marks:
        return {}
    marks.sort()
    out = {}
    for i, (_, end, h) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = re.sub(r"\n[ \t]*[-*_]{3,}[ \t]*$", "", text[end:stop].rstrip())   # a closing rule line
        out[h] = body.strip("\n").rstrip()
    return out


ARROWS = re.compile(r"\s*(?:\$\s*\\+(?:right|long|Right)arrow\s*\$|\\+(?:right|long|Right)arrow\b|=>|->|\u2192|\u27f6|\u21d2)\s*")


def tidy_shown(text):
    """Make a section of the model's answer readable as plain text on the page.

    Models slip into Markdown and LaTeX whatever the prompt says: an arrow written as
    $\\rightarrow$, marks in **bold**, bullets and numbers of several kinds. The words are
    not touched. The answer as it came stays in llm.txt.
    """
    out = []
    for line in text.split("\n"):
        line = ARROWS.sub(" \u2192 ", line)
        line = re.sub(r"(\*\*|__)(.+?)\1", r"\2", line)             # **bold** and __bold__
        line = re.sub(r"^\s*(?:[*\u2022\-]|\d{1,2}[.)])\s+", "- ", line)   # bullets and numbers of a list
        out.append(line.rstrip())
    return "\n".join(out)


TERMS_PROMPT = (
    "Context: {context}\n"
    "Below is an automatic speech-recognition transcript of {language} radio speech. It will be "
    "translated into {target} in several parts, and each part is translated on its own. Before "
    "that, read the whole transcript once and list what a translator must call the same in every part:\n"
    "- names of people, places, organisations, stations, programmes and call signs;\n"
    "- words and phrases that come up more than once, above all where the transcript writes the "
    "same thing in different ways. Speech recognition often mishears the same words differently "
    "each time; the place where they are written most clearly shows what is meant.\n\n"
    "One per line, in this form:\n"
    "as written in the transcript (several spellings separated by ' / ') -> what is meant, in the "
    "language of the transcript = how to write it in {target}\n\n"
    "At most {limit} lines. List only what you are reasonably sure of and leave out the rest. "
    "Plain text: no headings, no numbering, no explanations. If there is nothing to list, write "
    "the single word: none.\n"
    "What is meant must sound like what is written. A name that you do not know is still listed: "
    "after the arrow write it by its sound. Do not put another name there, and add no guesses in "
    "brackets.\n\n"
    "{text}"
)
# Put before the transcript when an answer came in another language than the one asked for.
LANGUAGE_AGAIN = ("Important: an answer to this request was written in %(other)s. That is wrong. Write the "
                  "whole answer in %(target)s: the translation and every explanation. Only the "
                  "headings named above and words quoted from the transcript stay as they are.\n\n")
TERMS_LIMIT = 15                     # lines of the list
LINES_AT_ONCE = 8                    # lines of a transcript in one request, when they are translated one by one
TERMS_FILE = "first_reading.txt"     # the model's answer to the first reading, as it came
TERMS_SHOWN = 3000                   # characters of it shown on the page when no line of it could be used
# The transcript as the language model was given it, when that is in another script than Whisper's.
SCRIPT_FILE = "transcript_for_model.txt"
TERMS_INPUT_TOKENS = 4500            # more transcript than this is read in several goes


# A line of the first reading that says of itself that it is a guess. Every part would be told it
# as a likely reading, and a guessed name that reads well is the worst thing a translation can carry.
UNSURE = re.compile(r"\?|\b(?:likely|possibly|probably|perhaps|maybe|presumably|or similar|unknown|unclear|"
                    r"uncertain|unsure|todenn\u00e4k\u00f6isesti|luultavasti|mahdollisesti|ehk\u00e4|kenties|"
                    r"tai vastaava|ep\u00e4selv\u00e4|ep\u00e4varma|tuntematon)\b", re.I)


def read_terms(text, limit=TERMS_LIMIT, dropped=None):
    """The lines of the model's list of names and terms: only those of the form asked for.

    A line whose reading is marked as a guess is left out; *dropped*, a list, receives such lines.
    """
    out = []
    for line in tidy_shown(text).split("\n"):
        line = line.strip()
        if line.startswith("- "):
            line = line[2:].strip()
        if "\u2192" not in line:
            # models leave the arrow out when what is meant is what is written: "as written = how to write it"
            m = re.match(r"(.+?)\s*(?:=|\uff1a|:\s|\u2014|\u2013)\s*(.+)$", line)
            if not m:
                continue
            line = "%s \u2192 %s" % (m.group(1).strip(), m.group(2).strip())
        if len(line) > 240 or line in out:
            continue
        left, right = line.split("\u2192", 1)
        if not left.strip() or not right.strip():
            continue
        if UNSURE.search(right):
            if dropped is not None and line not in dropped:
                dropped.append(line)
            continue
        out.append(line)
        if len(out) >= limit:
            break
    return out


def earlier_corrections(sections_so_far, limit=12):
    """The corrections of the parts already translated, newest last, for the next part."""
    lines = []
    for sec in sections_so_far:
        for line in tidy_shown(sec.get("Corrections", "")).split("\n"):
            if "\u2192" not in line:
                continue
            left, rest = line.split("\u2192", 1)
            left = left.strip().lstrip("- ").strip()
            mark = re.search(r"\b(CERTAIN|GUESS)\b", rest)
            right = re.split(r"\s*[(\[:]?\s*\b(?:CERTAIN|GUESS|UNCLEAR)\b", rest)[0].strip(" ([:")
            if not left or not right or "?" in right or len(left) > 60 or len(right) > 80:
                continue                             # nothing was settled there
            pair = "%s \u2192 %s%s" % (left, right, " (%s)" % mark.group(1) if mark else "")
            if pair not in lines:
                lines.append(pair)
    return lines[-limit:]


def part_notes(index, count, terms, corrections, lines_before):
    """What a part is told about the rest of the recording, in front of its lines."""
    out = ["Notes for the translator. They are not part of the transcript: do not translate them "
           "and do not list them as corrections."]
    if terms:
        out.append("Names and terms from a first reading of the whole transcript (as written -> "
                   "what is meant = how to write it). They are likely readings, not certain ones. "
                   "Where they fit, use them, so that the same thing has the same name in every part. "
                   "A name there that does not sound like what the transcript has is a wrong guess: "
                   "do not use it.\n"
                   + "\n".join(terms))
    if corrections:
        out.append("Corrections already made in the parts before this one. Where the same words "
                   "come up again, the same reading is likely to be right:\n" + "\n".join(corrections))
    if lines_before:
        out.append("The part before this one ended with these lines. They are translated already "
                   "and are shown only so that you know what was being said:\n" + "\n".join(lines_before))
    out.append("The transcript, part %d of %d:" % (index + 1, count))
    return "\n\n".join(out) + "\n"


def estimate_tokens(text):
    """A rough count of the tokens a text costs the language model.

    Chinese, Japanese and Korean characters cost about a token each; the letters of the
    Indian, South-East Asian, Georgian and Ethiopic scripts somewhat less; Greek, Cyrillic,
    Armenian, Hebrew and Arabic letters about half; Latin letters about a third. Only used
    to cut long transcripts into parts.
    """
    n = 0.0
    for ch in text:
        o = ord(ch)
        n += (1.0 if o >= 0x2E80 else
              0.8 if 0x0900 <= o <= 0x1FFF else
              0.5 if 0x0370 <= o <= 0x06FF else 0.3)
    return n


def size_cuts(costs, budget):
    """Where a text is cut by size alone: the index of the first line of every part but the first.

    The parts come out about equal, none much over *budget* tokens.
    """
    total = sum(costs)
    if total <= budget:
        return []
    count = int(-(-total // budget))               # rounded up
    target = total / count
    cuts, size = [], 0.0
    for i, cost in enumerate(costs):
        if i and size and size + cost / 2 > target and len(cuts) < count - 1:
            cuts.append(i)
            size = 0.0
        size += cost
    return cuts


def split_into_parts(lines, budget):
    """Group transcript lines into parts of about equal size, none much over *budget* tokens."""
    if not lines:
        return []
    cuts = size_cuts([estimate_tokens(line) + 1 for line in lines], budget)
    return [lines[a:b] for a, b in zip([0] + cuts, cuts + [len(lines)])]


# The size decides how many parts a transcript is given in and about where they end. Which line
# a part ends with is then chosen near that place: at a silence, at the end of a sentence, or
# where the language model sees a sentence begin. A part cut in the middle of a sentence leaves
# one half without its end and the other without its beginning.
CUT_BACK = 0.15            # how far before the cut by size a better line is looked for, as a share of a part
CUT_AHEAD = 0.10           # and how far after it
CUT_GROWTH = 1.10          # no part grows beyond the size asked for by more than this
PAUSE_MIN_S = 1.0          # a silence this long before a line is taken for a new subject or speaker
PAUSE_LONG_S = 3.0         # longer silences count alike; the nearest of them is taken
SENTENCE_END = re.compile(r"[.!?\u2026\u3002\uff1f\uff01][\"'\u201d\u2019\u00bb)\]]*\s*$")
CUT_LINE_CHARS = 160       # of a long line, this much is shown when the model is asked for the cut
CUT_PROMPT = (
    "Below are consecutive lines of an automatic speech-recognition transcript of {language} speech. "
    "The lines are pieces cut at pauses, not sentences, and there may be no punctuation. The "
    "transcript has to be divided in two, and the second half must begin with one of the numbered "
    "lines. Choose the numbered line with which a new sentence begins. If a new subject or a new "
    "speaker begins with one of them, choose that one. Words that introduce a speaker or a report "
    "belong to what follows them: choose the line where the introduction begins, not a line inside "
    "it or after it. Answer with the number of the line and nothing else.\n\n{text}"
)


def speech_units(text):
    """How much there is to say in a line, about one for a syllable. Digits are said at length."""
    n = 0.0
    for ch in text:
        if ch.isdigit():
            n += 2.0
        elif ord(ch) >= 0x2E80:
            n += 1.0
        elif ch.isalpha():
            n += 0.4
    return n


def line_pauses(segments, lines):
    """The seconds of silence before each line of the transcript, or None where that cannot be told.

    Whisper's times join one line to the next, so a silence seldom shows as a gap between two
    lines. It shows in the line that follows: the music before a news item lies inside the item's
    first line, which then lasts longer than its words need. Both are counted here, the second
    against the speed of speech of the recording itself.
    """
    try:
        segs = [(float(g["t0"]), float(g["t1"]), g["text"]) for g in segments or [] if (g.get("text") or "").strip()]
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if len(segs) != len(lines) or len(segs) < 2:
        return None
    rates = sorted((t1 - t0) / speech_units(text) for t0, t1, text in segs if t1 > t0 and speech_units(text) >= 4)
    rate = rates[len(rates) // 2] if len(rates) >= 10 else None
    out = [0.0]
    for (_a, before_end, _t), (t0, t1, text) in zip(segs, segs[1:]):
        gap = max(0.0, t0 - before_end)
        longer = max(0.0, (t1 - t0) - speech_units(text) * rate * 1.3) if rate else 0.0
        out.append(round(gap + longer, 2))
    return out


def choose_cuts(lines, budget, pauses=None, ask=None):
    """Where a long transcript is cut into parts: [{"line": index of a part's first line, "how": ...}].

    The cuts by size are taken first. Each is then moved, by no more than CUT_BACK of a part
    backwards and CUT_AHEAD forwards, to the best line near it: the one before which the longest
    silence lies ("pause"); failing that, the nearest one that follows the end of a sentence
    ("sentence"); failing that, the one *ask* names ("model"). *ask* is called with the lines
    shown before the candidates and the candidate lines, and returns the number of one of them
    (0 for the first) or None. A cut that finds nothing better stays where the size put it
    ("size"). No part becomes larger than CUT_GROWTH times *budget* through this.
    """
    costs = [estimate_tokens(line) + 1 for line in lines]
    cuts = size_cuts(costs, budget)
    if not cuts:
        return []
    cum = [0.0]
    for cost in costs:
        cum.append(cum[-1] + cost)
    target, limit = cum[-1] / (len(cuts) + 1), budget * CUT_GROWTH
    out, prev = [], 0
    for k, c in enumerate(cuts):
        nxt = cuts[k + 1] if k + 1 < len(cuts) else len(lines)
        near = [j for j in range(prev + 1, nxt)
                if -CUT_BACK * target <= cum[j] - cum[c] <= CUT_AHEAD * target
                and cum[j] - cum[prev] <= limit and cum[nxt] - cum[j] <= limit]
        at, how = c, "size"
        silent = [j for j in near if pauses and pauses[j] >= PAUSE_MIN_S]
        ended = [j for j in near if SENTENCE_END.search(lines[j - 1])]
        if silent:
            at, how = max(silent, key=lambda j: (min(pauses[j], PAUSE_LONG_S), -abs(cum[j] - cum[c]))), "pause"
        elif ended:
            at, how = min(ended, key=lambda j: abs(cum[j] - cum[c])), "sentence"
        elif ask and len(near) > 1:
            n = ask(lines[max(prev, near[0] - 2):near[0]], [lines[j] for j in near])
            if isinstance(n, int) and 0 <= n < len(near):
                at, how = near[n], "model"
        entry = {"line": at, "how": how, "moved": at - c}
        if how == "pause":
            entry["pause"] = pauses[at]
        out.append(entry)
        prev = at
    return out


def cut_question(language, before, numbered):
    """The request that asks the language model at which of some lines a sentence begins."""
    def short(line):
        return line if len(line) <= CUT_LINE_CHARS else line[:CUT_LINE_CHARS] + " \u2026"
    text = "\n".join(["(before) " + short(x) for x in before]
                     + ["%d: %s" % (i + 1, short(x)) for i, x in enumerate(numbered)])
    return CUT_PROMPT.replace("{language}", language).replace("{text}", text)


def read_cut_answer(text, count):
    """The line the model named, counted from 0, or None if the answer names none of them."""
    m = re.search(r"\d+", text or "")
    if not m:
        return None
    n = int(m.group(0))
    return n - 1 if 1 <= n <= count else None


class Pipeline:
    def __init__(self, cfg, store, capture=None):
        self.cfg = cfg
        self.store = store
        self.capture = capture
        self.server = None                    # the whisper-server of a running live session
        self.proc = None                      # the whisper-cli that runs now, so that it can be stopped
        self.session = None                   # the live session that runs now
        self.stop_ids = set()                 # jobs the user asked to stop

    def stop(self, job_id):
        """Ask a waiting or running job to stop. Whisper is ended at once; the language model
        at its next word."""
        self.stop_ids.add(job_id)
        with self.store.lock:
            job = self.store.live.get(job_id)         # the job itself, not a copy of it
        if job:
            self.store.update(job, stopping=True)
            if job.get("status") == "running" and job.get("step") == "whisper" and self.proc:
                try:
                    self.proc.terminate()
                except OSError:
                    pass

    def _stopping(self, job):
        return job["id"] in self.stop_ids

    def detect_again(self, job_id):
        """A live session that lets Whisper detect the language: drop what it settled on. True if done."""
        session = self.session
        if not session or session.job["id"] != job_id or session.job["settings"]["language"] != languages.AUTO:
            return False
        session.detect_again()
        return True

    # ── helpers ────────────────────────────────────────────
    def _step(self, job, name, **fields):
        with self.store.lock:
            job["steps"][name].update(fields)

    def _begin(self, job, name):
        self.store.update(job, step=name)
        self._step(job, name, state="running")
        self.store.save(job)
        return time.time()

    def _end(self, job, name, t0, **fields):
        self._step(job, name, state="done", seconds=round(time.time() - t0, 1), **fields)
        self.store.save(job)

    # ── the whole job ──────────────────────────────────────
    def run(self, job):
        if job.get("task") == "summary":      # a finished job of which a summary was asked
            self.store.update(job, task=None)
            return self._run_summary(job)
        # A live session whose translation was kept for later comes here a second time, with its
        # session done: it keeps the start it had, so that its times stay those of one job.
        resumed = (job["steps"].get("live") or {}).get("state") == "done" and job.get("started")
        # A live session that listens on after it had ended (continue_live) is one job too.
        continued = bool(job.get("live_before")) and bool(job.get("started"))
        self.store.update(job, status="running", started=job["started"] if resumed or continued else time.time())
        if (resumed or continued) and job.get("asked_at"):
            # the wait for its turn since the translation was asked for is not work on it either
            self.store.update(job, asked_at=None,
                              held_s=round((job.get("held_s") or 0) + time.time() - job["asked_at"], 1))
        name = None
        try:
            for name in ("live", "audio", "whisper", "lines", "llm"):
                # "reused": a step whose result was taken from an earlier job (a transcript translated again)
                # "done": a step of this job that was finished before it was kept for later
                if (name not in job["steps"] or job["steps"][name]["state"] in ("skip", "done")
                        or job["steps"][name].get("reused")):
                    continue
                if self._stopping(job):
                    raise Stopped()
                if name == "llm" and job.get("later") and "live" in job["steps"]:
                    # "Translate later" was ticked during the session: the job ends with its transcript,
                    # and the translation waits until it is asked for (job_transcribe)
                    self.store.update(job, llm_later=True)
                    break
                try:
                    getattr(self, "_do_" + name)(job)
                finally:
                    if name == "live":
                        self.capture.release()      # the input was kept open for this session
            self.store.update(job, status="done", step=None)
        except Discarded:
            self.store.update(job, status="error", step=None, discard=True, error="Thrown away.")
        except Stopped:
            if resumed:
                # the translation of a finished live session, stopped while it waited for its turn:
                # the result is as it was, with the translation still to be asked for
                self.store.update(job, status="done", step=None, llm_later=True)
            elif continued and job["steps"]["live"]["state"] == "wait":
                # a session that was to listen on, stopped while it waited for its turn: the result
                # is as it was before, without the translation that was dropped for it
                with self.store.lock:
                    job["steps"]["live"] = job.pop("live_before")
                    job["live_parts"].pop()
                self.store.update(job, status="done", step=None, llm_later=bool(job["settings"].get("llm_on")))
            else:
                if name and job["steps"].get(name, {}).get("state") == "running":
                    self._step(job, name, state="error")
                self.store.update(job, status="error", step=None, stopped=True,
                                  error="Stopped before the translation began." if job.get("translate_of")
                                  else "Stopped before the transcript was ready.")
        except StepError as exc:
            self._step(job, name, state="error")
            # A failed translation still leaves a usable transcript.
            if name == "llm":
                # llm_stopped: the user stopped it; the pages then say "Stopped", not "Failed"
                self.store.update(job, status="done", step=None, warning=str(exc), llm_stopped=self._stopping(job))
            else:
                self.store.update(job, status="error", step=None, error=str(exc))
        self.stop_ids.discard(job["id"])
        self.store.update(job, finished=time.time(), stopping=False)
        # "Continue listening" was asked while the translation of the session waited or ran: that
        # has been stopped now, and the job goes on at once (True tells the worker so).
        limit = job.pop("continue_s", None)
        if limit and job.get("status") in ("done", "error") and not job.get("discard"):
            self.continue_live(job, limit)
            return True
        return False

    def continue_live(self, job, limit_s):
        """Make a live session without audio that has ended ready to listen on, as the same job.

        The job goes back to its first step with the lines it has. What was translated or summed
        up of its text is dropped: it is not the whole text any more, and the translation is made
        again when the listening has ended. The time in between is not counted as work on the job.
        """
        now = time.time()
        with self.store.lock:
            ended = job.get("finished") or now
            job.setdefault("live_parts", []).append({"t0": round(job.get("audio_seconds") or 0, 1), "ended": round(ended, 1)})
            for key in [k for k in job if k.startswith(("llm_", "summary"))]:
                job.pop(key)
            for key in ("warning", "error", "stopped", "same_language", "finished", "discard"):
                job.pop(key, None)
            job["live_before"] = job["steps"]["live"]       # put back if the job is stopped before it listens
            job["steps"]["live"] = {"state": "wait", "note": ""}
            job["steps"]["llm"] = {"state": "wait" if job["settings"].get("llm_on") else "skip", "note": ""}
            job["source"] = dict(job["source"], limit_s=int(limit_s))
            job.update(status="queued", step=None, later=False, stopping=False, asked_at=now,
                       held_s=round((job.get("held_s") or 0) + now - ended, 1))
        for name in ("llm.txt", "summary.txt", "first_reading.txt", SCRIPT_FILE):
            try:
                os.remove(os.path.join(self.store.dir(job["id"]), name))
            except OSError:
                pass
        self.store.save(job)

    # ── 1. audio ───────────────────────────────────────────
    def _do_audio(self, job):
        t0 = self._begin(job, "audio")
        jd = self.store.dir(job["id"])
        src = os.path.join(jd, job["input_file"])
        wav = os.path.join(jd, "audio_16k.wav")
        cmd = [self.cfg.ffmpeg, "-y", "-loglevel", "error", "-i", src]
        if job["settings"]["audio_filter"]:
            cmd += ["-af", job["settings"]["audio_filter"]]
        cmd += ["-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800)
        except FileNotFoundError:
            raise StepError("ffmpeg was not found. Install it with: sudo apt install ffmpeg")
        except subprocess.TimeoutExpired:
            raise StepError("ffmpeg did not finish within 30 minutes.")
        if r.returncode != 0 or not os.path.exists(wav):
            raise StepError("ffmpeg could not read the recording.\n" + r.stderr.strip()[-600:])
        with wave.open(wav, "rb") as w:
            seconds = w.getnframes() / float(w.getframerate())
        if seconds < 0.5:
            raise StepError("The recording holds no audio.")
        self.store.update(job, audio_seconds=round(seconds, 1))
        self._end(job, "audio", t0)

    # ── 2. whisper ─────────────────────────────────────────
    def _free_gpu(self, job, step="whisper"):
        """Unload the language model, which otherwise holds the graphics card."""
        if not self.cfg.restart_cmd:
            return
        self._step(job, step, note="Freeing the graphics card")
        try:
            subprocess.run(shlex.split(self.cfg.restart_cmd), capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass                                      # whisper will say if memory is short
        time.sleep(self.cfg.restart_wait_s)

    def _do_whisper(self, job):
        t0 = self._begin(job, "whisper")
        cfg, s = self.cfg, job["settings"]
        jd = self.store.dir(job["id"])
        for label, name in (("Whisper model", s["whisper_model"]), ("Detection model", s["vad_model"])):
            if not os.path.exists(model_file(cfg, name)):
                raise StepError("%s not found: %s" % (label, model_file(cfg, name)))
        if not os.path.exists(cfg.whisper_cli):
            raise StepError("whisper-cli not found: %s" % cfg.whisper_cli)

        self._free_gpu(job)
        wav = os.path.join(jd, "audio_16k.wav")
        asked = None
        if s["language"] == languages.AUTO:
            asked = self._ask_language(job, wav)
            if self._stopping(job):
                raise Stopped()
        self._step(job, "whisper", note="Loading the model")
        # With a language found at several places, Whisper is told it; otherwise it detects it itself.
        cmd = whisper_command(cfg, dict(s, language=asked["code"]) if asked else s, wav, os.path.join(jd, "whisper"))
        self.store.update(job, command=" ".join(shlex.quote(c) for c in cmd))
        log_path = os.path.join(jd, "whisper.log")
        t_run = time.time()
        with open(log_path, "w", encoding="utf-8") as log:
            proc = self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, cwd=cfg.whisper_dir,
                                                text=True, encoding="utf-8", errors="replace", bufsize=1)
            total = max(job.get("audio_seconds") or 1.0, 1.0)
            for line in proc.stdout:
                m = SEG_LINE.match(line.strip())
                if not m:
                    continue
                g = m.groups()
                seg = {"t0": _secs(*g[:4]), "t1": _secs(*g[4:8]), "text": g[8].strip()}
                with self.store.lock:
                    job["segments"].append(seg)
                    job["steps"]["whisper"]["progress"] = min(1.0, seg["t1"] / total)
                    job["steps"]["whisper"]["note"] = ""
            code = proc.wait()
        self.proc = None
        if self._stopping(job):
            raise Stopped()
        if code != 0:
            tail = _tail(log_path)
            hint = ""
            if "OutOfDeviceMemory" in tail or "failed to allocate" in tail:
                hint = ("The graphics card was full. Something else is holding its memory; "
                        "check with nvidia-smi.\n")
            raise StepError("Whisper stopped with an error (code %d).\n%s%s" % (code, hint, tail[-900:]))

        segs = parse_srt(os.path.join(jd, "whisper.srt")) or job["segments"]
        kept, removed = [], []
        patterns = [re.compile(p) for p in s.get("drop_patterns", [])]
        for seg in segs:
            (removed if any(p.search(seg["text"]) for p in patterns) else kept).append(seg)
        text = "\n".join(seg["text"] for seg in kept)
        with open(os.path.join(jd, "transcript.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        took = time.time() - t_run
        head = _tail(log_path, lines=10000)[:8000]
        if "No devices found" in head or ("no GPU found" in head
                                          and not re.search(r"whisper_backend_init_gpu: using \S+ backend", head)):
            self.store.update(job, no_gpu="Whisper found no graphics card and ran on the processor alone, "
                                          "which is many times slower. Check the card with nvidia-smi.")
        self.store.update(job, segments=kept, removed=removed, transcript=text,
                          speed=round(job["audio_seconds"] / took, 1) if took > 0 else None)
        if s["language"] == languages.AUTO and not asked:
            found = languages.detections(_tail(log_path, lines=100000))
            self._language_found(job, found[0] if found else None)
        if not kept:
            raise StepError("Whisper found no speech in the recording. A lower detection "
                            "threshold lets weaker speech through.")
        self._end(job, "whisper", t0, progress=1.0, note="")

    def _ask_language(self, job, wav):
        """Ask Whisper for the language at several places of the recording and let them vote.

        Returns what _language_found() keeps, or None when the recording is too short for
        more than one place, or nothing came of it: Whisper then detects it as it transcribes.
        """
        cfg, s, jd = self.cfg, job["settings"], self.store.dir(job["id"])
        try:
            samples = cut_samples(wav, jd)
        except (OSError, EOFError, wave.Error):
            samples = None
        if not samples:
            return None
        self._step(job, "whisper", note="Detecting the language at %d places" % len(samples))
        log_path = os.path.join(jd, "detect.log")
        found = None
        try:
            with open(log_path, "w", encoding="utf-8") as log:
                proc = self.proc = subprocess.Popen(detect_command(cfg, s, [p for _at, p in samples]),
                                                    stdout=subprocess.DEVNULL, stderr=log, cwd=cfg.whisper_dir)
                try:
                    proc.wait(timeout=600)
                except subprocess.TimeoutExpired:
                    proc.kill()
            found = count_votes(samples, _tail(log_path, lines=100000))
        except OSError:
            pass
        finally:
            self.proc = None
            for _at, path in samples:
                try:
                    os.remove(path)
                except OSError:
                    pass
        if found:
            self._language_found(job, found)
        return found

    def _language_found(self, job, found):
        """Keep the language Whisper detected. Asked for in that same language, there is nothing to translate."""
        self.store.update(job, detected=found)
        if found and found["code"] == job["settings"].get("target") and job["steps"]["llm"]["state"] != "skip":
            with self.store.lock:
                job["steps"]["llm"] = {"state": "skip", "note": ""}
                job["same_language"] = True

    # ── live: listen and transcribe piece by piece ─────────
    def stop_server(self):
        if self.server:
            self.server.stop()
            self.server = None

    def _do_live(self, job):
        t0 = self._begin(job, "live")
        cfg, s, src = self.cfg, job["settings"], job["source"]
        jd = self.store.dir(job["id"])
        for label, name in (("Whisper model", s["whisper_model"]), ("Detection model", s["vad_model"])):
            if not os.path.exists(model_file(cfg, name)):
                raise StepError("%s not found: %s" % (label, model_file(cfg, name)))
        if not os.path.exists(cfg.whisper_server):
            raise StepError("whisper-server not found: %s" % cfg.whisper_server)

        self._free_gpu(job, "live")
        self._step(job, "live", note="Loading the model")
        self.server = live.WhisperServer(cfg, s, model_file(cfg, s["whisper_model"]),
                                         model_file(cfg, s["vad_model"]), os.path.join(jd, "whisper.log"))
        self.store.update(job, command=self.server.command_text())
        session = self.session = live.LiveSession(cfg, self.store, job, self.server, 2 if src["channel"] == "both" else 1)
        keep = bool(job.get("input_file"))              # False: the text only, no audio is stored
        # A session that listens on after it had ended: the part of it that begins now, and the
        # live step as it stood before (continue_live).
        part = job["live_parts"][-1] if job.get("live_before") and job.get("live_parts") else None
        before = job.get("live_before") or {}
        session.offset = part["t0"] if part else 0.0
        discarded = False
        try:
            try:
                self.server.start()
                self._step(job, "live", note="Warming up")
                self.server.warm_up()
            except live.LiveError as exc:
                raise StepError(str(exc))
            session.had_gpu = self.server.gpu_state() == "gpu"
            if self.server.gpu_state() == "cpu":
                self._step(job, "live", no_gpu=True)
            if session.tr_on:
                # Whisper is loaded; now the small language model goes into what is left of the card.
                self._step(job, "live", note="Loading the language model for live translation", tr_on=True, tr_done=0)
                try:
                    if not self._wait_for_llama():
                        raise live.LiveError("llama-server does not answer at %s." % cfg.llama_url)
                    session.tr_warm_up()
                    if not self.server.alive():
                        raise StepError("whisper-server stopped when the language model was loaded: the two "
                                        "did not fit on the graphics card together.\n" + self.server._log_tail())
                except live.LiveError as exc:
                    session.tr_stop("No live translation: %s" % str(exc).split("\n")[0])
            keep = bool(job.get("input_file"))          # False: the text only, no audio is stored
            session.keep_audio = keep
            session.stop_capture = lambda: self.capture.stop_recording(job["id"])
            problem = self.capture.record(src["device"], job["id"],
                                          os.path.join(jd, job["input_file"]) if keep else None,
                                          src["channel"], src["limit_s"], session.on_done, on_audio=session.feed)
            if problem:
                raise StepError(problem)
            if part:
                with self.store.lock:
                    part["at"] = round(time.time(), 1)
                    part["pause_s"] = max(0, int(round(part["at"] - part["ended"])))
                    session.pause = part["pause_s"] if job["segments"] else None
            self._step(job, "live", note="", listening=True, pieces=0, lines=len(job["segments"]), waiting=0)
            self.store.save(job)
            try:
                seconds, error, discarded, info = session.run()
            except live.LiveError as exc:
                # Whisper is gone, but the recording so far is worth keeping: end it properly.
                self.capture.stop_recording(job["id"])
                session.ended.wait(timeout=10)
                raise StepError("%s\n%s" % (exc, "The recording up to that moment is kept; Run again transcribes it "
                                             "in the usual way." if keep else
                                             "The text up to that moment is kept. The audio was not recorded."))
        except StepError:
            if not keep and job["segments"]:
                # the length of a session that broke off: up to its last line, so that a part it
                # is continued with begins after it
                self.store.update(job, audio_seconds=round(max(job.get("audio_seconds") or 0, job["segments"][-1]["t1"]), 1))
            if part:
                self._live_text(job)        # the text of the session so far stays whole and in its files
                job.pop("live_before", None)
            raise
        finally:
            self.session = None
            self.stop_server()
            if s.get("live_translate"):
                # The small model was fitted around Whisper. Unload it, so that whatever
                # comes next gets the whole graphics card.
                self._free_gpu(job, "live")
                self._step(job, "live", note="")
        if discarded and not part:      # (a part that a session was continued with is never thrown away)
            raise Discarded()
        seconds += session.offset           # the whole session, with the parts before this one
        with self.store.lock:
            job["recorded"] = dict(info, seconds=round(seconds, 1))
            job["steps"]["live"]["listening"] = False
            job.pop("live_before", None)
        if not keep:
            self.store.update(job, audio_seconds=round(seconds, 1))     # the length of the session
        if error:
            if part:
                self._live_text(job)        # the text of the session so far stays whole and in its files
            raise StepError(error)
        if seconds < 1:
            raise StepError("The recording holds no audio." if keep else "No audio arrived.")
        kept = self._live_text(job)
        if s["language"] == languages.AUTO:
            self._language_found(job, session.language_heard())
        if session.gpu_gone_at is not None:
            # No card, no language model either: the translation is left for a later run.
            with self.store.lock:
                if job["steps"]["llm"]["state"] != "skip":
                    job["steps"]["llm"] = {"state": "skip", "note": ""}
        if not kept and session.gpu_gone_at is None:
            raise StepError("Whisper heard no speech during the session. A lower detection threshold "
                            "lets weaker speech through. %s" % ("The recording is kept." if keep else
                                                                "The audio was not recorded."))
        self._end(job, "live", t0, note="", audio_s=round(seconds, 1), waiting=0)
        if part:
            # the step shows the time of all its parts together
            self._step(job, "live", seconds=round(job["steps"]["live"]["seconds"] + (before.get("seconds") or 0), 1))

    def _live_text(self, job):
        """The lines of a live session written to its transcript and its files. Returns the lines."""
        jd, kept = self.store.dir(job["id"]), job["segments"]
        text = "\n".join(seg["text"] for seg in kept)
        live.write_srt(os.path.join(jd, "whisper.srt"), kept)
        with open(os.path.join(jd, "transcript.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        self.store.update(job, transcript=text)
        english = [seg["en"] for seg in kept if seg.get("en")]
        if english:
            with open(os.path.join(jd, "live_en.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(english) + "\n")
        return kept

    # ── 3. language model ──────────────────────────────────
    def _wait_for_llama(self, seconds=90):
        end = time.time() + seconds
        while time.time() < end:
            if llama_get(self.cfg, "/health", timeout=3) is not None:
                return True
            time.sleep(2)
        return False

    def _ask(self, job, prompt, thinking, shown_before, part_label, show=True, max_tokens=None, summary=False):
        """One request to the language model, read as a stream.

        Returns (answer, finish_reason, thinking_chars). While the answer comes
        in, the page is kept up to date through the job's state: that of the
        translation, or with summary=True that of the summary.
        """
        cfg, s = self.cfg, job["settings"]
        body = {"model": s.get("llm_model") or profiles.GEMMA, "stream": True,
                "messages": [{"role": "user", "content": prompt}]}
        if max_tokens:
            body["max_tokens"] = int(max_tokens)
        if not thinking:
            # llama.cpp passes this to the model's chat template: no reasoning before the answer
            body["chat_template_kwargs"] = {"enable_thinking": False}
        elif s.get("llm_think_tokens"):
            # A limit on the reasoning. When it is reached, llama-server closes the reasoning
            # and the model goes on to the answer. A build that does not know the field ignores it.
            body["reasoning_budget_tokens"] = int(s["llm_think_tokens"])
            body["reasoning_budget_message"] = "That is enough thinking. I now write the answer in the form asked for."
        req = urllib.request.Request(cfg.llama_url + "/v1/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        answer, thinking_chars, finish, last_save = [], 0, None, time.time()
        try:
            with urllib.request.urlopen(req, timeout=cfg.llama_timeout_s) as r:
                for raw in r:
                    if self._stopping(job):
                        # Leaving the request ends the connection, and with it the model's writing.
                        raise StepError("The %s was stopped." % ("summary" if summary else
                                                                  "tidying" if s.get("llm_title") else "translation"))
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    if obj.get("error"):
                        err = obj["error"]
                        raise StepError("llama-server reported an error: %s"
                                        % (err.get("message") if isinstance(err, dict) else err))
                    try:
                        choice = obj["choices"][0]
                    except (KeyError, IndexError, TypeError):
                        continue
                    finish = choice.get("finish_reason") or finish
                    delta = choice.get("delta") or {}
                    if delta.get("reasoning_content"):
                        thinking_chars += len(delta["reasoning_content"])
                    if delta.get("content"):
                        answer.append(delta["content"])
                    if not show:                   # a request of its own, such as the first reading
                        continue
                    with self.store.lock:
                        if summary:
                            job["summary_note"] = part_label + ("Writing" if answer else "Thinking")
                            job["summary_text"] = shown_before + "".join(answer)
                            continue
                        st = job["steps"]["llm"]
                        st["thinking"] = thinking_chars
                        st["chars"] = len(shown_before) + sum(len(x) for x in answer)
                        st["note"] = part_label + ("Writing" if answer else "Thinking")
                        job["llm_text"] = shown_before + "".join(answer)
                    if time.time() - last_save > 10:
                        self.store.save(job)
                        last_save = time.time()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            raise StepError("llama-server refused the request (HTTP %d). Is the model '%s' "
                            "downloaded?\n%s" % (exc.code, s["llm_model"], detail))
        except OSError as exc:
            raise StepError("The connection to llama-server broke: %s" % exc)
        return "".join(answer).strip(), finish, thinking_chars

    def _first_reading(self, job, lines):
        """Ask the model for the names and terms of the whole transcript; [] if that fails.

        Reading is cheap and the list is short, so the whole transcript fits into one request
        where its translation does not. It is made without thinking. Nothing depends on it:
        without a list the parts are translated as before.
        """
        s = job["settings"]
        self._step(job, "llm", note="Loading the language model")
        chunks = split_into_parts(lines, TERMS_INPUT_TOKENS)
        found, problem, guesses, answers = [], "", [], []
        for n, chunk in enumerate(chunks):
            prompt = (TERMS_PROMPT.replace("{context}", radio.told_context(job))
                      .replace("{language}", languages.spoken(job)[1])
                      .replace("{target}", s.get("target_name", "English"))
                      .replace("{limit}", str(TERMS_LIMIT)).replace("{text}", "\n".join(chunk)))
            try:
                self._step(job, "llm", note="Reading the whole transcript for names and terms")
                text, _finish, _thought = self._ask(job, prompt, False, "", "", show=False, max_tokens=700)
            except StepError as exc:
                problem = str(exc).split("\n")[0]
                break
            answers.append(text.strip())
            for line in read_terms(text, dropped=guesses):
                if line not in found:
                    found.append(line)
        found = found[:TERMS_LIMIT * 2]
        answer = "\n\n".join(a for a in answers if a)
        with open(os.path.join(self.store.dir(job["id"]), TERMS_FILE), "w", encoding="utf-8") as f:
            f.write(answer + "\n")
        note = ""
        if problem:
            note = "The first reading failed (%s); the parts were translated without a list of terms." % problem
        elif not found:
            note = "The first reading listed no names or terms."
        if guesses and not problem:
            one = len(guesses) == 1
            note = (note + " " if note else "") + ("%d %s of the first reading %s left out, because the model marked %s."
                                                    % (len(guesses), "line" if one else "lines", "was" if one else "were",
                                                       "it as a guess" if one else "them as guesses"))
        self.store.update(job, llm_terms=found, llm_terms_note=note, llm_terms_dropped=guesses,
                          llm_terms_answer="" if found else answer[:TERMS_SHOWN], llm_terms_file=True)
        return found

    def _cut_asker(self, job):
        """What choose_cuts() calls to let the language model name the line a part begins with."""
        def ask(before, numbered):
            self._step(job, "llm", note="Choosing where to cut the transcript")
            try:
                text, _finish, _thought = self._ask(job, cut_question(languages.spoken(job)[1], before, numbered),
                                                    False, "", "", show=False, max_tokens=12)
            except StepError:
                return None                      # the cut by size stands; a stop is noticed at the next part
            return read_cut_answer(text, len(numbered))
        return ask

    # ── a summary, when asked for ──────────────────────────
    def _run_summary(self, job):
        """Write the summary the user asked for. The job itself stays as it is, whatever happens here."""
        cfg, s = self.cfg, job["settings"]
        req = job.get("summary_request") or {}
        t0 = time.time()
        self.store.update(job, summary_state="running", summary_note="Waiting for llama-server",
                          summary_text="", summary_error="")
        try:
            how, most, _name = SUMMARY_LENGTHS[req.get("length", "medium")]
            language = profiles.TARGETS[req.get("language", "en")]
            kind, text, what = summary_source(job)
            lines = [x for x in text.split("\n") if x.strip()]
            if not lines:
                raise StepError("There is no text to summarise.")
            if not self._wait_for_llama():
                raise StepError("llama-server does not answer at %s." % cfg.llama_url)
            if req.get("length") == "full":
                self._translate_all(job, req, kind, lines, what, language, t0)
                return

            def prompt(what, how, lines):
                return (SUMMARY_PROMPT.replace("{context}", radio.told_context(job)).replace("{what}", what)
                        .replace("{language}", language).replace("{how}", how).replace("{text}", "\n".join(lines)))

            words = SUMMARY_WORDS.get(req.get("length"))
            asked = None
            if words:
                # A long summary: never longer than half of its text, and written section by
                # section when the text and the summary do not fit one request together.
                have = count_words("\n".join(lines))
                asked = min(words, max(50, have // 20 * 10))
                costs = [estimate_tokens(x) + 1 for x in lines]
                total = sum(costs)
                if total + summary_tokens(asked) <= SUMMARY_BUDGET_TOKENS:
                    chunks = [lines]
                else:
                    chunks = split_into_parts(lines, SUMMARY_SECTION_TOKENS)
                sections, at = [], 0
                for n, chunk in enumerate(chunks):
                    size = sum(costs[at:at + len(chunk)])
                    at += len(chunk)
                    room = int((SUMMARY_BUDGET_TOKENS - size - 100) / 3.4)        # what still fits beside the text
                    per = max(50, min(room, int(round(asked * size / total / 10.0)) * 10))
                    one = len(chunks) == 1
                    label = "" if one else "Section %d of %d · " % (n + 1, len(chunks))
                    self.store.update(job, summary_note=label + ("Loading the language model" if n == 0 else "Thinking"))
                    shown = "".join(x + "\n\n" for x in sections)
                    part, _finish, _thought = self._ask(
                        job, prompt(what if one else "part %d of %d of %s" % (n + 1, len(chunks), what),
                                    "in about %d words, in paragraphs" % per if one else SUMMARY_SECTION_HOW % per, chunk),
                        False, shown, label, max_tokens=summary_tokens(per), summary=True)
                    part = tidy_shown(part).strip()
                    if part:
                        sections.append(part)
                answer = "\n\n".join(sections)
            # A text too long for one request is read in parts, and the summary is made of the notes.
            else:
                chunks = split_into_parts(lines, SUMMARY_INPUT_TOKENS)
            if not words and len(chunks) > 1:
                notes = []
                for n, chunk in enumerate(chunks):
                    self.store.update(job, summary_note="Reading part %d of %d" % (n + 1, len(chunks)))
                    part, _finish, _thought = self._ask(
                        job, prompt("part %d of %d of %s" % (n + 1, len(chunks), what), "in about 150 words", chunk),
                        False, "", "", show=False, max_tokens=550, summary=True)
                    notes.append(tidy_shown(part).strip())
                lines = [x for x in "\n\n".join(notes).split("\n")]
                what = "a set of notes, in order, on the parts of a longer text, which was " + what
            if not words:
                self.store.update(job, summary_note="Loading the language model")
                answer, _finish, _thought = self._ask(job, prompt(what, how, lines), False, "", "",
                                                      max_tokens=most, summary=True)
                answer = tidy_shown(answer).strip()
            if not answer:
                raise StepError("The language model returned an empty answer.")
            with open(self.store.path(job["id"], "summary.txt"), "w", encoding="utf-8") as f:
                f.write(answer + "\n")
            self.store.update(job, summary_state="done", summary_note="", summary_text="", summary={
                "text": answer, "language": req.get("language", "en"), "language_name": language,
                "length": req.get("length", "medium"), "from": kind, "parts": len(chunks),
                # of a long summary: the words asked for (fewer than chosen if the text is short), and how
                # many it has; "sections" says that it was written section by section
                "asked_words": asked, "words": count_words(answer), "sections": bool(words) and len(chunks) > 1,
                "model": s.get("llm_model") or profiles.GEMMA, "made": time.time(),
                "seconds": round(time.time() - t0, 1)})
        except StepError as exc:
            stopped = self._stopping(job)
            self.store.update(job, summary_state="stopped" if stopped else "error", summary_note="",
                              summary_text="", summary_error="" if stopped else str(exc))
        finally:
            self.stop_ids.discard(job["id"])
            self.store.update(job, stopping=False)

    def _translate_all(self, job, req, kind, lines, what, language, t0):
        """The whole text of a finished job in another language, in place of a summary.

        Paragraph for paragraph and nothing shortened. A long text goes to the model in parts.
        A part that comes back in another language than the one asked for is asked once more.
        Raises StepError like the summary; the caller keeps the job as it was.
        """
        s = job["settings"]
        target = req.get("language", "en")
        native = languages.NATIVE.get(target, language)
        paragraphs = [piece for line in lines for piece in split_long(line, FULL_PART_TOKENS)]
        chunks = split_into_parts(paragraphs, FULL_PART_TOKENS)
        done, again_parts, astray = [], [], []
        for n, chunk in enumerate(chunks):
            one = len(chunks) == 1
            label = "" if one else "Part %d of %d \u00b7 " % (n + 1, len(chunks))
            self.store.update(job, summary_note=label + ("Loading the language model" if n == 0 else "Translating"))
            body = "\n\n".join(chunk)
            # room for the answer: a translation can need well over twice the tokens of its text
            most = int(estimate_tokens(body) * 2.6) + 300

            def prompt(firm=""):
                return (FULL_PROMPT.replace("{context}", radio.told_context(job))
                        .replace("{what}", what if one else "part %d of %d of %s" % (n + 1, len(chunks), what))
                        .replace("{language}", language).replace("{again}", firm).replace("{text}", body))
            shown = "".join(x + "\n\n" for x in done)
            part, _finish, _thought = self._ask(job, prompt(), False, shown, label, max_tokens=most, summary=True)
            other = languages.strayed(part, target)
            if other:
                firm = FULL_AGAIN % {"other": other,
                                     "target": language if native == language else "%s (%s)" % (language, native)}
                again, _finish, _thought = self._ask(job, prompt(firm), False, shown, label, max_tokens=most, summary=True)
                if again and not languages.strayed(again, target):
                    part = again
                    again_parts.append(n + 1)
                else:
                    astray.append("part %d in %s" % (n + 1, other) if not one else "in %s" % other)
            part = "\n\n".join(tidy_shown(p).strip() for p in re.split(r"\n\s*\n", part) if p.strip())
            if part:
                done.append(part)
        answer = "\n\n".join(done)
        if not answer:
            raise StepError("The language model returned an empty answer.")
        with open(self.store.path(job["id"], "summary.txt"), "w", encoding="utf-8") as f:
            f.write(answer + "\n")
        note = ""
        if astray:
            note = "Not all of it is in %s: %s. Translating once more often cures it." % (language, ", ".join(astray))
        elif again_parts:
            note = "Asked a second time, as the first answer was in another language."
        source = "\n".join(lines)
        self.store.update(job, summary_state="done", summary_note="", summary_text="", summary={
            "text": answer, "language": target, "language_name": language, "length": "full",
            "from": kind, "parts": len(chunks), "asked_words": None, "sections": False,
            "words": count_words(answer), "source_words": count_words(source),
            "paragraphs": answer.count("\n\n") + 1, "source_paragraphs": len(lines), "note": note,
            "model": s.get("llm_model") or profiles.GEMMA, "made": time.time(),
            "seconds": round(time.time() - t0, 1)})

    # ── the lines of a transcript that is translated again ─
    def _do_lines(self, job):
        """Put a translation under every line of the transcript, as a live session does.

        A transcript that is translated again can have its lines translated too, a few at a
        time, by the small model of live translation and with the same request. The lines are
        rougher than the translation that follows, and they are an extra: whatever goes wrong
        here, the job goes on to its translation. Only a stop by the user ends it.
        """
        t0 = self._begin(job, "lines")
        cfg, s = self.cfg, job["settings"]
        segs, model = job["segments"], s["lines_model"]
        own_model = model != s.get("llm_model")
        self._step(job, "lines", total=len(segs), lines=0, failed=0)
        if own_model:
            self._free_gpu(job, "lines")        # the small model gets the card to itself
        done = failed = in_row = 0
        why = ""
        try:
            self._step(job, "lines", note="Loading the language model")
            if not self._wait_for_llama():
                raise live.LiveError("llama-server does not answer at %s." % cfg.llama_url)
            live.llama_chat(cfg, model, "Answer with the single word: ready", timeout=600, max_tokens=8)
            spoken = languages.spoken(job)[0]
            context = radio.told_context(job, "context_given")
            for start in range(0, len(segs), LINES_AT_ONCE):
                if self._stopping(job):
                    raise Stopped()
                numbers = list(range(start, min(start + LINES_AT_ONCE, len(segs))))
                lines = [segs[i]["text"] for i in numbers]
                earlier = [segs[i]["text"] for i in range(max(0, start - 4), start)]
                try:
                    answer = live.llama_chat(cfg, model, live.translation_prompt(
                        spoken, s.get("live_hint", ""), context, earlier, lines, s.get("target_name", "English"),
                        received=False))
                    in_row = 0
                except live.LiveError as exc:
                    failed += len(numbers)
                    in_row += 1
                    if in_row >= 3:
                        raise live.LiveError("Three requests in a row failed. %s" % str(exc).split("\n")[0])
                    continue
                with self.store.lock:
                    for i, text in zip(numbers, live.read_translation(answer, len(lines))):
                        if text:
                            segs[i]["en"] = text
                            done += 1
                self._step(job, "lines", note="", lines=done, asked=numbers[-1] + 1, failed=failed)
                if start % (LINES_AT_ONCE * 5) == 0:
                    self.store.save(job)
        except live.LiveError as exc:
            why = str(exc).split("\n")[0]
        finally:
            translated = [seg["en"] for seg in segs if seg.get("en")]
            if translated:
                with open(os.path.join(self.store.dir(job["id"]), "live_en.txt"), "w", encoding="utf-8") as f:
                    f.write("\n".join(translated) + "\n")
            if own_model:
                self._free_gpu(job, "lines")    # and the translation after it gets the whole card again
        if why:
            # the lines are an extra: the job goes on to its translation without them
            self._step(job, "lines", state="error", seconds=round(time.time() - t0, 1), lines=done, failed=failed,
                       note="%s %s" % ("Ended early." if done else "Not done.", why))
            self.store.save(job)
            return
        self._end(job, "lines", t0, note="", lines=done, asked=len(segs), failed=failed)

    def _do_llm(self, job):
        t0 = self._begin(job, "llm")
        cfg, s = self.cfg, job["settings"]
        self._step(job, "llm", note="Waiting for llama-server", chars=0, thinking=0)
        if not self._wait_for_llama():
            raise StepError("llama-server does not answer at %s. The transcript is complete; "
                            "only the translation is missing." % cfg.llama_url)

        # A long transcript is given to the model in parts, so that no request outgrows
        # the model's context (8192 tokens is a common size).
        lines = [x for x in job["transcript"].split("\n") if x.strip()]
        pauses = line_pauses(job.get("segments"), lines)
        # A method can ask for the transcript to be given in another script than Whisper wrote it
        # in: Uyghur in Arabic script, which the language model has read far more of than of the
        # Latin spelling. The page keeps the transcript as it is.
        script = None
        if s.get("llm_script") == "ug-arab":
            converted = uyghur.lines_for_model(lines)
            if converted:
                lines = converted
                script = {"name": "Uyghur (Arabic) script", "lines": len(lines)}
                try:
                    with open(os.path.join(self.store.dir(job["id"]), SCRIPT_FILE), "w", encoding="utf-8") as f:
                        f.write("\n".join(lines) + "\n")
                except OSError:
                    pass
        budget = s.get("llm_part_tokens", 1200)
        count = len(split_into_parts(lines, budget))
        thinking = bool(s.get("llm_thinking", False))
        self.store.update(job, llm_parts=count, llm_note="", llm_terms=[], llm_terms_note="", llm_terms_dropped=[],
                          llm_terms_answer="", llm_terms_file=False,
                          llm_cuts=[], llm_language="", llm_language_note="", llm_script=script)
        # Each part is translated on its own. So that the parts agree with each other, the model
        # first reads the whole transcript for names and terms, and every part is told that list,
        # the corrections of the parts before it and the lines the part before ended with.
        carry = bool(s.get("llm_carry")) and count > 1
        terms = self._first_reading(job, lines) if carry else []
        # Where the parts end: near the place the size gives, at a silence or at the end of a
        # sentence; with the parts kept in step, the model is asked where neither shows.
        cuts = choose_cuts(lines, budget, pauses, self._cut_asker(job) if carry else None)
        starts = [c["line"] for c in cuts]
        parts = [lines[a:b] for a, b in zip([0] + starts, starts + [len(lines)])]
        self.store.update(job, llm_parts=len(parts),
                          llm_cuts=[dict(c, line=c["line"] + 1) for c in cuts])   # lines counted from 1 on the page
        raw_answers, fell_back, cut_off, sections_so_far = [], False, [], []
        asked_again, astray = [], []          # parts first answered in another language, and those left so
        for i, part in enumerate(parts):
            label = "Part %d of %d · " % (i + 1, len(parts)) if len(parts) > 1 else ""
            self._step(job, "llm", note=label + "Loading the language model" if i == 0 and not carry else label + "Thinking")
            text_given = "\n".join(part)
            if carry:
                text_given = part_notes(i, len(parts), terms, earlier_corrections(sections_so_far),
                                        parts[i - 1][-2:] if i else []) + text_given
            def with_text(before=""):
                return (s["llm_prompt"].replace("{context}", radio.told_context(job))
                        .replace("{language}", languages.spoken(job)[1]).replace("{text}", before + text_given))
            prompt = with_text()
            shown = "\n\n".join(raw_answers) + ("\n\n" if raw_answers else "")
            text, finish, thought = self._ask(job, prompt, thinking, shown, label)
            if thinking and (not text or finish == "length"):
                # The model spent its context on reasoning: no answer at all, or one that
                # stops in the middle. Ask again without it, and stay without it for the
                # remaining parts.
                thinking, fell_back = False, True
                self._step(job, "llm", note=label + "Trying again without thinking")
                text, finish, thought = self._ask(job, prompt, False, shown, label)
            if not text:
                why = ("it ran out of context after %d characters of reasoning" % thought
                       if finish == "length" or thought else "it returned nothing")
                raise StepError(
                    "The language model gave no answer for part %d of %d: %s.\n"
                    "The transcript is complete. Things to try: another language model under "
                    "'Settings of the method', or a larger context for this model in the settings "
                    "of llama-server." % (i + 1, len(parts), why))
            # A model asked for Finnish now and then answers in Swedish. If the answer is clearly in
            # another language than the one asked for, it is asked once more, and told why.
            target = s.get("target", "en")
            other = languages.strayed(text, target)
            if other:
                self._step(job, "llm", note=label + "The answer was in %s: asking again" % other)
                asked_for = s.get("target_name", "English")
                native = languages.NATIVE.get(target, asked_for)
                firm = LANGUAGE_AGAIN % {"other": other,
                                         "target": asked_for if native == asked_for else "%s (%s)" % (asked_for, native)}
                again, finish2, thought2 = self._ask(job, with_text(firm), thinking, shown, label)
                if again and not languages.strayed(again, target):
                    text, finish, thought = again, finish2, thought2
                    asked_again.append(i + 1)
                else:
                    astray.append("part %d in %s" % (i + 1, other) if len(parts) > 1 else "in %s" % other)
            raw_answers.append(text)
            sections_so_far.append(split_sections(text, s["llm_headings"]))
            if finish == "length":
                cut_off.append(i + 1)             # even without thinking the answer did not fit
            limit = int(s.get("llm_think_tokens") or 0)
            if thinking and limit and thought > limit * 9:
                # far more reasoning than the limit allows, whatever the language: it was not applied
                self.store.update(job, llm_note="The limit on thinking (%d tokens) was not kept: this "
                                                "llama-server does not seem to know it. A newer llama.cpp does." % limit)
        if fell_back:
            self.store.update(job, llm_note="Thinking used up the model's context; the answer "
                                            "was made without thinking.")
        self.store.update(job, llm_thinking_used=thinking)
        if astray:
            self.store.update(job, llm_language=(
                "The language model did not keep to %s: its answer is written %s, also when asked a second "
                "time. Run the translation again, or choose another language model under 'Settings of the "
                "method'." % (s.get("target_name", "English"), ", ".join(astray))))
        elif asked_again:
            self.store.update(job, llm_language_note=(
                "The language model first answered in another language than %s%s and was asked again."
                % (s.get("target_name", "English"),
                   " for part %s" % ", ".join(str(n) for n in asked_again) if len(parts) > 1 else "")))
        if cut_off:
            self.store.update(job, llm_cut=(
                "The answer for part %s stops before its end: the model ran out of room for the text. "
                "Smaller parts would help (part_tokens of the method in core/profiles.py), or a larger "
                "context for this model in the settings of llama-server."
                % ", ".join(str(n) for n in cut_off)))

        # Put the parts together again, heading by heading
        merged, complete = {h: [] for h in s["llm_headings"]}, True
        for text in raw_answers:
            sec = split_sections(text, s["llm_headings"])
            if not sec:
                complete = False
                break
            for h in s["llm_headings"]:
                if sec.get(h):
                    merged[h].append(sec[h])
        full = "\n\n".join(raw_answers)
        sections = {}
        if complete:
            sections = {h: tidy_shown(("\n" if h == "Corrections" else "\n\n").join(v)) for h, v in merged.items() if v}
        with open(os.path.join(self.store.dir(job["id"]), "llm.txt"), "w", encoding="utf-8") as f:
            f.write(full + "\n")
        self.store.update(job, llm_text=full, llm_sections=sections)
        self._end(job, "llm", t0, note="")
