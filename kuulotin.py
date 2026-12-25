#!/usr/bin/env python3
"""Kuulotin: a small web page in front of whisper.cpp and llama.cpp.

Upload a recording, record one from a sound device of this machine, or let the
page transcribe that device live; pick a method, read the transcript and the
translation.

    python3 kuulotin.py

Settings: config.ini (see config.ini.example). Methods: core/profiles.py.

Copyright (C) 2026 Otso Laakso (OH2GAX). Free software under the GNU General
Public License, version 3; see the file LICENSE.
"""
import atexit
import os
import re
import shutil
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from flask import (Flask, abort, jsonify, make_response, redirect, render_template, request,
                   send_file, send_from_directory, url_for)

from core import changelog, gpuwatch, guides, languages, live, profiles, radio, schedules, search, sysinfo
from core.capture import CHANNEL_CHOICES, RATE as CAPTURE_RATE, Capture
from core.config import Config
from core.jobs import AUDIO_EXT, JobStore
from core.pipeline import (SUMMARY_LENGTHS, Pipeline, list_models, llama_get, llama_models, source_language,
                           summary_source)

APP_NAME = "Kuulotin"
STARTED = time.time()
SAFE_MODEL = re.compile(r"^[\w.\-/:]{1,200}$")

cfg = Config()
store = JobStore(cfg.jobs_dir)
capture = Capture(cfg.arecord, cfg.max_record_min, state_dir=cfg.data_dir, amixer=cfg.amixer, aplay=cfg.aplay)
pipeline = Pipeline(cfg, store, capture)
gpu = gpuwatch.GpuWatch(os.path.join(cfg.data_dir, "gpu"), cfg.gpu_interval_s, cfg.nvidia_smi)
# The station list says who it is that asks, as a program should.
sked = schedules.StationList(cfg.sked_dir, cfg.eibi_url, cfg.sked_days, cfg.sked_update,
                             agent="Kuulotin (+https://github.com/oh2gax/Kuulotin)")
atexit.register(capture.shutdown)
atexit.register(pipeline.stop_server)
atexit.register(gpu.stop)


def run_job(job):
    """One job, and afterwards what the graphics card did during it."""
    try:
        return pipeline.run(job)        # True: the job goes on at once (a live session that listens on)
    finally:
        t0, t1 = job.get("started") or job["created"], time.time()
        try:
            stats = gpu.stats(t0, t1)
            if stats:
                gpu.write_csv(store.path(job["id"], "gpu.csv"), t0, t1)
                store.update(job, gpu=stats)
        except (OSError, KeyError):
            pass

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = cfg.max_upload_mb * 1024 * 1024
app.json.ensure_ascii = False
try:
    ASSET_V = str(int(max(os.stat(os.path.join(app.static_folder, p)).st_mtime
                          for p in ("css/app.css", "js/app.js"))))
except OSError:
    ASSET_V = "0"


# ── small helpers ──────────────────────────────────────────
def fmt_time(ts):
    return time.strftime("%d %b %Y %H:%M", time.localtime(ts)) if ts else ""


def fmt_utc(ts):
    """The time of day in UTC, as a listening log writes it: "08:43 UTC"."""
    return time.strftime("%H:%M UTC", time.gmtime(ts)) if ts else ""


# The settings of a job that made its transcript. A result that is only translated again keeps
# them as they were, so that it still says how its transcript came about.
TRANSCRIPT_SETTINGS = ("language", "whisper_model", "audio_filter", "max_context", "vad_model", "vad_threshold",
                       "vad_max_speech_s", "vad_min_silence_ms", "vad_speech_pad_ms", "prompt", "drop_patterns")


def can_translate_again(job):
    """Can the transcript of this result be given to the language model once more?"""
    return bool(job and job.get("status") in ("done", "error") and (job.get("transcript") or "").strip()
                and (profiles.get(job.get("profile_id", "")) or {}).get("llm"))


def can_continue(job):
    """Can this result listen on? A live session of text only that has ended.

    Ended means that its listening is over: the result is finished, or its translation still
    waits or runs (that is then stopped first).
    """
    if not (job and job.get("no_audio") and (job.get("source") or {}).get("live")):
        return False
    if job.get("archived") or job.get("discard") or job.get("continue_s"):
        return False
    if job.get("summary_state") in ("queued", "running"):
        return False
    if job.get("status") in ("done", "error"):
        return True
    return job.get("status") in ("queued", "running") and (job["steps"].get("live") or {}).get("state") == "done"


def again_label(job):
    """What the button is called that gives a transcript to the language model once more.

    It says what the button will do. A result that has a translation or a tidied text gets
    another one; a result that has neither gets what its method makes first.
    """
    llm = (profiles.get(job.get("profile_id", "")) or {}).get("llm") or {}
    if ((job.get("steps") or {}).get("llm") or {}).get("state") == "done":
        return "Tidy again" if (job.get("settings") or {}).get("llm_title") else "Translate again"
    return "Tidy the text" if llm_title(llm, (llm.get("targets") or ["en"])[0]) else "Translate"


_stations = {"at": 0.0, "names": []}


def known_stations():
    """The stations noted with earlier results, for the start page to offer; read anew once a minute."""
    if time.time() - _stations["at"] > 60:
        _stations.update(at=time.time(), names=radio.stations(store.list()))
    return _stations["names"]


def fmt_dur(seconds):
    if not isinstance(seconds, (int, float)):         # a job that failed before its audio was read
        return ""
    seconds = int(round(seconds))
    return "%d:%02d" % (seconds // 60, seconds % 60)


def job_timing(job, now=None):
    """How long a job took, in seconds: the work on it, the waiting, and everything from its start.

    work    preparing, transcribing and translating: from the moment the job got its turn to its
            end, without the listening of a live session (that is not work on a recording)
    wait    the time it stood in the queue before that
    record  the recording or listening itself, for a job from a sound device
    whole   from the start of the job (upload, or start of the recording) to its end
    ratio   work / length of the audio
    Values that do not exist yet are None. A job still running is counted up to now.
    """
    now = now or time.time()
    created, started, finished = job.get("created"), job.get("started"), job.get("finished")
    steps = job.get("steps") or {}
    running = job.get("status") in ("running", "recording", "queued")
    end = finished or (now if running else None)
    live = steps.get("live") or {}
    record = (steps.get("record") or {}).get("seconds")
    if record is None and (job.get("recorded") or {}).get("seconds") is not None:
        record = job["recorded"]["seconds"]
    out = {"work": None, "wait": None, "record": record, "whole": None, "ratio": None, "running": bool(running and not finished)}
    # Kept for later: the time until the rest was asked for. For a recording it lies before the job
    # gets its turn, for a live session between the session and its translation.
    held = job.get("held_s") or 0
    if created and end:
        out["whole"] = round(max(0.0, end - created - held), 1)
    if started and end:
        listened = live.get("seconds") if live.get("state") == "done" else (end - started if live.get("state") == "running" else 0)
        out["work"] = round(max(0.0, end - started - (listened or 0) - (held if live else 0)), 1)
        before = record if (record is not None and not live) else 0      # a plain recording is made before the job gets its turn
        out["wait"] = round(max(0.0, started - created - (before or 0) - (0 if live else held)), 1)
    audio = job.get("audio_seconds")
    if out["work"] is not None and audio and not out["running"]:
        out["ratio"] = round(out["work"] / audio, 2)
    return out


def fmt_took(seconds):
    """A length of time in words: 38 s, 7 min 35 s, 1 h 4 min."""
    if not isinstance(seconds, (int, float)):
        return ""
    s = int(round(seconds))
    if s < 1:
        return "under 1 s"
    if s < 60:
        return "%d s" % s
    if s < 3600:
        return "%d min %02d s" % (s // 60, s % 60)
    return "%d h %02d min" % (s // 3600, s % 3600 // 60)


app.jinja_env.filters["ftook"] = fmt_took
app.jinja_env.filters["fsize"] = sysinfo.fmt_size
app.jinja_env.filters["ftime"] = fmt_time
app.jinja_env.filters["futc"] = fmt_utc
app.jinja_env.filters["ffreq"] = radio.fmt_frequency
app.jinja_env.filters["fdur"] = fmt_dur

_checks = {"at": 0.0, "data": {}}


def system_checks():
    """Are the programs there? Looked up at most every five seconds."""
    if time.time() - _checks["at"] > 5:
        _checks["data"] = {
            "whisper": os.path.exists(cfg.whisper_cli),
            "ffmpeg": shutil.which(cfg.ffmpeg) is not None,
            "llama": llama_get(cfg, "/health", timeout=1) is not None,
            "arecord": capture.available(),
        }
        _checks["at"] = time.time()
    return _checks["data"]


def read_whats_new(limit=10):
    """Version label and the newest notes, from doc/whats_new.md."""
    try:
        with open(os.path.join(cfg.doc_dir, "whats_new.md"), encoding="utf-8") as fh:
            return changelog.whats_new(fh.read(), limit=limit)
    except OSError:
        return {"version": "", "latest": "", "entries": []}


@app.context_processor
def common():
    return {"callsign": cfg.callsign, "asset_v": ASSET_V, "app_name": APP_NAME,
            "version": read_whats_new(limit=1)["version"]}


def preferred_whisper(p, whisper_models):
    """The Whisper model a method starts with: the first of its preferred ones that is installed, else its own.

    A method can name models that are better for it but are not part of whisper.cpp, such as a
    model trained for one language. They are used when their file is in the models folder.
    """
    for name in p.get("whisper_prefer", []):
        if name in whisper_models:
            return name
    return p["whisper_model"]


def llm_title(llm, target):
    """What the card of the language model's answer is called; "" = "<language> translation"."""
    title = llm.get("title", "") if llm else ""
    return title.get(target, "") if isinstance(title, dict) else title


def target_settings(llm, target):
    """The settings of a job that follow from the language its translation is asked in."""
    name = profiles.TARGETS[target]
    return {
        "llm_prompt": llm["prompt"].replace("{target}", name) if llm else "",
        "llm_headings": [h.replace("{target}", name) for h in llm["headings"]] if llm else [],
        # what the card of the answer is called, for a method whose answer is not a translation
        "llm_title": llm_title(llm, target),
        "target": target, "target_name": name,
    }


# Words by which a method is also found in the search of the start page, by its language:
# the country, and other names of the language.
FIND_WORDS = {
    "ar": "Arab Arabia", "cs": "Czechia Czech Republic", "de": "Germany Deutsch", "en": "England Britain America",
    "es": "Spain Castilian", "fa": "Iran Persian", "fi": "Finland suomi", "fr": "France", "hu": "Hungary magyar", "it": "Italy",
    "ja": "Japan", "ko": "Korea", "mn": "Mongolia", "ro": "Romania", "ru": "Russia", "so": "Somalia",
    "sv": "Sweden svenska", "ta": "India Sri Lanka", "tr": "Turkey Türkiye Turkiye", "ug": "Xinjiang", "uk": "Ukraine", "ur": "Pakistan",
    "yue": "Hong Kong Guangdong", "zh": "China Mandarin",
}


# The languages a translation can be made into, where a description names them as that ("a
# translation into English or Finnish", "in English or Finnish"). Nearly every description has
# these words, so they are left out of what the search looks through: "English" then finds the
# methods for English traffic and not every method that can translate into English.
_TARGET = "(?:%s)" % "|".join(re.escape(n) for n in profiles.TARGETS.values())
INTO_TARGET = re.compile(r"\b(?:in|into|to)\s+%s(?:\s+or\s+%s)*\b" % (_TARGET, _TARGET))


def find_text(p):
    """What the search of the start page looks through for a method, in lower case."""
    summary = INTO_TARGET.sub(" ", p["summary"])
    return " ".join(" ".join((p["name"], summary, FIND_WORDS.get(p["language"], ""))).lower().split())


def profile_for_page(p, whisper_models, vad_models, llm_list):
    """What the start page needs to know about a method."""
    llm = p.get("llm")
    offer = p.get("whisper_offer")
    return {
        "id": p["id"], "name": p["name"], "icon": p["icon"], "summary": p["summary"],
        # what the search of the methods looks through
        "find": find_text(p),
        # a model the method offers with a tick box, if its file is there
        "offer": ({"model": offer["model"], "label": offer["label"], "hint": offer["hint"]}
                  if offer and offer["model"] in whisper_models else None),
        "context_label": p["context_label"], "context_hint": p["context_hint"],
        "context_placeholder": p["context_placeholder"],
        "whisper_model": preferred_whisper(p, whisper_models), "vad_model": p["vad_model"],
        "vad_threshold": p["vad_threshold"], "prompt": p["prompt"],
        "llm": bool(llm), "llm_label": llm["label"] if llm else "",
        "llm_on": llm["default_on"] if llm else False,
        "llm_model": llm["model"] if llm else "",
        "llm_thinking": llm["thinking"] if llm else False,
        "llm_think_tokens": llm.get("think_tokens", 1500) if llm else 0,
        "llm_carry": llm.get("carry", True) if llm else False,
        "live_model": llm.get("live_model", "") if llm else "",
        "language": p["language"],
        "targets": [{"id": t, "name": profiles.TARGETS[t]} for t in (llm.get("targets", ["en"]) if llm else [])],
    }


# ── pages ──────────────────────────────────────────────────
@app.route("/")
def index():
    whisper_models, vad_models = list_models(cfg)
    llm_list = llama_models(cfg)
    reuse = store.get(request.args.get("from", "")) if request.args.get("from") else None
    # ?pick=<n>: an entry of the station list, chosen on the page "Stations", to start from
    picked = None
    if not reuse and request.args.get("pick", "").isdigit():
        entry = sked.get(int(request.args["pick"]))
        picked = sked.row(entry, datetime.now(timezone.utc), suggest=True) if entry else None
    # ?only=translation: the transcript of that result is translated again and nothing else is done
    only = "translation" if request.args.get("only") == "translation" and can_translate_again(reuse) else ""
    if reuse and not only and not reuse.get("input_file"):  # kept as text only, or archived: nothing to run again
        reuse = None
    for p in profiles.PROFILES:               # a method's own models are always offered
        if p["whisper_model"] not in whisper_models:
            whisper_models.append(p["whisper_model"])
        if p["vad_model"] not in vad_models:
            vad_models.append(p["vad_model"])
        if p.get("llm") and p["llm"]["model"] not in llm_list:
            llm_list.append(p["llm"]["model"])
    page_profiles = [profile_for_page(p, whisper_models, vad_models, llm_list) for p in profiles.PROFILES]
    # A transcript that is translated again can have its lines translated too, one by one, when
    # it has lines and its method has a small model for that.
    lines_offer = None
    if only:
        llm = (profiles.get(reuse["profile_id"]) or {}).get("llm") or {}
        segs = reuse.get("segments") or []
        if segs and llm.get("live_model"):
            lines_offer = {"count": len(segs), "ticked": any(g.get("en") for g in segs),
                           "model": (reuse["settings"].get("lines_model") or reuse["settings"].get("live_llm_model")
                                     or llm["live_model"]),
                           "spoken": languages.spoken(reuse)[0]}
    return render_template(
        "index.html", page="new", reuse=reuse, only=only, again_label=again_label(reuse) if only else "",
        lines_offer=lines_offer,
        last_card=capture.last_card(),
        stations=known_stations(), picked=picked, sked_ready=sked.ready(),
        frequency=picked["frequency"] if picked else radio.fmt_frequency((reuse or {}).get("frequency_khz")).replace(" kHz", ""),
        profiles=page_profiles, method_groups=profiles.grouped(page_profiles),
        default_profile=picked["method"] if picked and picked["method"] else profiles.DEFAULT, whisper_models=whisper_models, vad_models=vad_models, llm_models=llm_list,
        max_upload_mb=cfg.max_upload_mb,
        capture_ok=capture.available(), devices=capture.devices(), why_none=capture.why_none(),
        live_ok=os.path.exists(cfg.whisper_server),
        max_record_min=cfg.max_record_min, piece_max_s=int(cfg.live_piece_max_s),
        languages=languages.choices())


@app.route("/start", methods=["POST"])
def start():
    f = request.form
    again = None                              # the result whose transcript is translated again
    if f.get("only") == "translation":
        again = store.get(f.get("reuse", ""))
        if not can_translate_again(again):
            abort(400, "That result has no transcript to translate again, or its method has no translation.")
    p = profiles.get(again["profile_id"] if again else f.get("profile", ""))
    if not p:
        abort(400, "Unknown method.")
    whisper_models, vad_models = list_models(cfg)

    def pick(name, allowed, default):
        v = f.get(name, "").strip()
        return v if v and (v in allowed or (not allowed and SAFE_MODEL.match(v))) else default

    try:
        vt = min(0.95, max(0.05, float(f.get("vad_threshold", p["vad_threshold"]))))
    except ValueError:
        vt = p["vad_threshold"]
    llm = p.get("llm")
    targets = llm.get("targets", ["en"]) if llm else ["en"]
    target = f.get("target") if f.get("target") in targets else targets[0]
    target_name = profiles.TARGETS[target]
    llm_on = bool(llm) and (f.get("llm_on") == "1" or bool(again))
    llm_model = f.get("llm_model", "").strip()
    if not (llm and SAFE_MODEL.match(llm_model)):
        llm_model = llm["model"] if llm else ""

    try:
        think_tokens = int(f.get("llm_think_tokens", llm.get("think_tokens", 1500) if llm else 0))
    except ValueError:
        think_tokens = llm.get("think_tokens", 1500) if llm else 0
    think_tokens = 0 if think_tokens <= 0 else min(max(think_tokens, 200), 6000)

    # A method that lets Whisper detect the language also lets it be chosen by hand.
    language = p["language"]
    if language == languages.AUTO and f.get("language") in languages.WHISPER_LANGUAGES:
        language = f["language"]

    settings = {
        "language": language,
        "whisper_model": pick("whisper_model", whisper_models, preferred_whisper(p, whisper_models)),
        "audio_filter": p["audio_filter"],
        "max_context": p["max_context"],
        "vad_model": pick("vad_model", vad_models, p["vad_model"]),
        "vad_threshold": round(vt, 2),
        "vad_max_speech_s": p["vad_max_speech_s"],
        "vad_min_silence_ms": p["vad_min_silence_ms"],
        "vad_speech_pad_ms": p["vad_speech_pad_ms"],
        "prompt": f.get("prompt", p["prompt"]).strip()[:600],
        "drop_patterns": p["drop_patterns"],
        "llm_on": llm_on,
        "llm_model": llm_model,
        **target_settings(llm, target),
        "llm_thinking": bool(llm) and f.get("llm_thinking") == "1",
        "llm_think_tokens": think_tokens,
        "llm_part_tokens": llm["part_tokens"] if llm else 0,
        "llm_carry": bool(llm) and f.get("llm_carry") == "1",
        # the script the method wants its transcript turned into before the language model reads it
        "llm_script": llm.get("script", "") if llm else "",
    }
    if again:
        for key in TRANSCRIPT_SETTINGS:
            if key in again["settings"]:
                settings[key] = again["settings"][key]
        # The lines of the transcript, translated one by one as in a live session: asked for with a
        # tick, for a method that translates, into another language than the one spoken.
        lines_model = f.get("lines_model", "").strip()
        if not SAFE_MODEL.match(lines_model):
            lines_model = llm.get("live_model", "") if llm else ""
        if (f.get("lines_translate") == "1" and lines_model and again.get("segments")
                and not settings["llm_title"] and target != languages.spoken(again)[0]):
            settings.update(lines_translate=True, lines_model=lines_model, live_hint=llm.get("live_hint", ""))
    context = f.get("context", "").strip()[:600]
    # Two optional notes for the listening log. A frequency that cannot be read is left out.
    frequency_khz = radio.parse_frequency(f.get("frequency", ""))
    station = radio.clean_station(f.get("station", ""))

    job_id = store.new_id()
    os.makedirs(store.dir(job_id))

    def give_up(code, text):
        shutil.rmtree(store.dir(job_id), ignore_errors=True)
        abort(code, text)

    reuse = store.get(f.get("reuse", "")) if f.get("reuse") and not again else None
    if reuse and not reuse.get("input_file"):
        give_up(400, "That result has no recording to run again: it was kept as text only, or it has been archived.")
    up = request.files.get("recording")
    source = None                             # set when the recording comes from a sound device
    if again:
        # Only the texts come along: the audio stays with the result they were made from.
        title, input_file = again["title"], ""
        with open(store.path(job_id, "transcript.txt"), "w", encoding="utf-8") as out:
            out.write(again["transcript"].rstrip("\n") + "\n")
        timed = [g for g in again.get("segments") or [] if "t0" in g and "t1" in g]
        if timed:
            live.write_srt(store.path(job_id, "whisper.srt"), timed)
    elif reuse:
        title, input_file = reuse["title"], reuse["input_file"]
        try:
            shutil.copyfile(store.path(reuse["id"], input_file), store.path(job_id, input_file))
        except OSError:
            give_up(400, "The recording of the earlier result is not there any more.")
    elif f.get("source") in ("device", "live"):
        is_live = f.get("source") == "live"
        if is_live and not os.path.exists(cfg.whisper_server):
            give_up(400, "Live transcription needs whisper-server, which was not found: %s" % cfg.whisper_server)
        dev = capture.device(f.get("device", ""))
        if not dev:
            give_up(400, "Choose a sound device. If the list is empty, this machine offers no input.")
        try:
            minutes = float(f.get("rec_minutes") or 0)
        except ValueError:
            minutes = 0
        if not 0 < minutes <= cfg.max_record_min:
            minutes = cfg.max_record_min
        channel = f.get("rec_channel") if f.get("rec_channel") in CHANNEL_CHOICES else "both"
        name = re.sub(r"[^\w .,()+\-]", "_", f.get("rec_name", "").strip())[:80].strip(" .")
        frequency_khz = frequency_khz or radio.frequency_from_name(name)      # "3699 kHz evening net"
        # A live session can be asked to keep its text only: then no audio is stored at all.
        text_only = is_live and f.get("live_text_only") == "1"
        title = "%s %s%s" % (name or dev["card_name"], time.strftime("%Y-%m-%d %H.%M"), " (text only)" if text_only else ".wav")
        input_file = "" if text_only else "recording.wav"
        if cfg.restore_input:
            capture.restore_mixer(dev["id"])       # a re-plugged device forgets its input: set it as it was
        capture.remember_mixer(dev["id"])          # the input in force is the one to come back to
        input_now = capture.mixer_state(dev["id"]) or {}
        source = {"kind": "device", "device": dev["id"], "label": dev["label"], "alsa": dev["alsa"],
                  "channel": channel, "limit_s": int(round(minutes * 60)), "asked_s": int(round(minutes * 60)),
                  "rate": CAPTURE_RATE,
                  "live": is_live, "piece_max_s": cfg.live_piece_max_s if is_live else None,
                  "keep_audio": not text_only,
                  "input": (input_now.get("source") or {}).get("current"),
                  "gain": (input_now.get("gain") or {}).get("value")}
    elif up and up.filename:
        title = os.path.basename(up.filename.replace("\\", "/"))[:200]
        ext = os.path.splitext(title)[1].lower()
        if ext not in AUDIO_EXT:
            give_up(400, "Not an audio file this page knows: %s" % (ext or "no extension"))
        input_file = "input" + ext
        up.save(store.path(job_id, input_file))
        frequency_khz = frequency_khz or radio.frequency_from_name(title)     # receivers write it into the name
    else:
        give_up(400, "No recording was sent.")

    job = {
        "id": job_id, "created": time.time(), "title": title, "input_file": input_file,
        "profile_id": p["id"], "profile_name": p["name"], "profile_icon": p["icon"],
        "transcript_title": (p["transcript_title"] if language == p["language"]
                             else "%s transcript" % languages.name(language)),
        "context": context or p.get("context_default", "") or "Radio recording.",
        "context_given": context,
        "settings": settings, "status": "recording" if source and not source["live"] else "queued",
        "step": "record" if source and not source["live"] else None,
        "steps": {"audio": {"state": "wait"},
                  "whisper": {"state": "wait", "progress": 0.0, "note": ""},
                  "llm": {"state": "wait" if llm_on else "skip", "note": ""}},
        "segments": [], "removed": [], "transcript": "", "llm_text": "", "llm_sections": {},
        "llm_parts": 0, "llm_note": "", "llm_cuts": [],
        "frequency_khz": frequency_khz, "station": station,
    }
    if again:
        job.update(
            transcript=again["transcript"], transcript_title=again.get("transcript_title") or job["transcript_title"],
            # without the translated lines of that result: this one gets a translation of its own,
            # and lines of its own if they are asked for
            segments=[{k: v for k, v in g.items() if k != "en"} for g in again.get("segments") or []],
            removed=again.get("removed") or [], audio_seconds=again.get("audio_seconds"),
            translate_of={"id": again["id"], "created": again.get("created"), "title": again.get("title")})
        if again.get("detected"):
            job["detected"] = again["detected"]
        job["steps"]["audio"] = {"state": "done", "reused": True}
        job["steps"]["whisper"] = {"state": "done", "progress": 1.0, "note": "", "reused": True}
        if settings.get("lines_translate"):
            job["steps"]["lines"] = {"state": "wait", "note": ""}
    if source and source["live"]:
        # A live session needs the graphics card for its whole length: it takes its turn in the queue.
        job["source"] = source
        live_model = f.get("live_llm_model", "").strip()
        if not SAFE_MODEL.match(live_model):
            live_model = llm.get("live_model", "") if llm else ""
        # Nothing to translate live when the text is wanted in the language that is spoken.
        settings["live_translate"] = (bool(llm) and bool(live_model) and f.get("live_translate") == "1"
                                      and target != language)
        settings["live_llm_model"] = live_model if settings["live_translate"] else ""
        # The lines translated during the session keep this language, also when another one is
        # chosen for the translation that follows while the session runs.
        if settings["live_translate"]:
            settings.update(live_target=target, live_target_name=target_name)
        settings["live_hint"] = llm.get("live_hint", "") if llm else ""
        job["steps"]["live"] = {"state": "wait", "note": ""}
        job["steps"]["whisper"] = {"state": "skip", "progress": 0.0, "note": ""}
        if not source["keep_audio"]:
            job["steps"]["audio"] = {"state": "skip"}        # there is no recording to prepare
            job["no_audio"] = True
        store.create(job)
        store.enqueue(job_id)
        # Whisper has to be loaded before the session listens. Until then the input stays open,
        # so that the level meter's reading (and monitoring) goes over to the session without a gap.
        capture.hold(source["device"])
    elif source:
        job["source"] = source
        job["steps"]["record"] = {"state": "running"}
        store.create(job)
        problem_text = capture.record(source["device"], job_id, store.path(job_id, input_file),
                                      source["channel"], source["limit_s"], recording_done)
        if problem_text:
            store.finish(job)
            store.delete(job_id)
            abort(409, problem_text)
    else:
        store.create(job)
        store.enqueue(job_id)
    return redirect(url_for("job_page", job_id=job_id))


def recording_done(job_id, seconds, error, discarded, info):
    """Called by the capture when a recording has ended: hand the job to the queue.

    A recording marked "later" is not handed on. It is kept as a result of its own, with the
    status "recorded", until its transcription is asked for (job_transcribe).
    """
    with store.lock:
        job = store.live.get(job_id)
    if job is None:
        return
    if discarded:
        store.finish(job)
        store.delete(job_id)
        return
    if not error and seconds < 1:
        error = "The recording holds no audio."
    with store.lock:
        job["recorded"] = dict(info, seconds=round(seconds, 1))
        if error:
            job["steps"]["record"] = {"state": "error"}
            job.update(status="error", step=None, error=error, finished=time.time())
        else:
            job["steps"]["record"] = {"state": "done", "seconds": round(seconds, 1)}
            if job.get("later"):
                job.update(status="recorded", step=None, finished=time.time(), audio_seconds=round(seconds, 1))
            else:
                job.update(status="queued", step=None)
        kept = job["status"] == "recorded"
    if error or kept:
        store.finish(job)
    else:
        store.save(job)
        store.enqueue(job_id)


@app.route("/job/<job_id>/stop-recording", methods=["POST"])
def job_stop_recording(job_id):
    """End a running recording: keep it and transcribe, or throw it away."""
    discard = request.form.get("discard") == "1"
    if discard and (store.live.get(job_id) or {}).get("live_parts"):
        abort(409, "A session that was continued is not thrown away: its earlier lines are part of it. "
                   "'Stop listening' ends it.")
    if not capture.stop_recording(job_id, discard=discard):
        abort(409, "This recording is not running (any more).")
    return redirect(url_for("index") if discard else url_for("job_page", job_id=job_id))


@app.route("/job/<job_id>/later", methods=["POST"])
def job_later(job_id):
    """A running recording or live session: keep what comes after it for later (on=1), or do it at once.

    For a recording that is the transcription, for a live session the translation of the whole text.
    """
    on = request.form.get("on") == "1"
    with store.lock:
        job = store.live.get(job_id)
        listening = bool(job) and job.get("status") == "running" and job.get("step") == "live"
        if not (job and (job.get("status") == "recording" or listening)):
            abort(409, "This recording is not running (any more).")
        job["later"] = on
    store.save(job)
    return jsonify(later=on)


@app.route("/job/<job_id>/continue", methods=["POST"])
def job_continue(job_id):
    """A live session of text only that has ended listens on: in the same result, with its lines.

    For the length the session was started with; the buttons of a running session change that.
    A translation of the session that waits or runs is stopped first, and one that was made is
    dropped: the whole text is translated when the listening has ended.
    """
    with store.lock:
        running = store.live.get(job_id)
        job = running or store.get(job_id)
        if not can_continue(job):
            abort(409, "This result cannot listen on: only a live session of text only that has ended can.")
        source = job["source"]
        if not capture.device(source.get("device", "")):
            abort(409, "The sound device of this session (%s) is not there now." % source.get("label", "?"))
        if not os.path.exists(cfg.whisper_server):
            abort(409, "Live transcription needs whisper-server, which was not found: %s" % cfg.whisper_server)
        limit = min(int(source.get("asked_s") or source.get("limit_s") or 600), cfg.max_record_min * 60)
        if running:
            running["continue_s"] = limit       # the pipeline takes it up when the job has stopped
        else:
            pipeline.continue_live(job, limit)
            store.create(job)                   # back among the jobs that wait or run
    if running:
        pipeline.stop(job_id)
    else:
        store.enqueue(job_id)
    return redirect(url_for("job_page", job_id=job_id))


@app.route("/job/<job_id>/target", methods=["POST"])
def job_target(job_id):
    """A running recording or live session: another language for the translation that follows it.

    One of the languages of the method. The lines a live session translates as it goes stay in
    the language the session was started with.
    """
    target = request.form.get("target", "")
    with store.lock:
        job = store.live.get(job_id)
        listening = bool(job) and job.get("status") == "running" and job.get("step") == "live"
        if not (job and (job.get("status") == "recording" or listening)):
            abort(409, "This recording is not running (any more).")
        llm = (profiles.get(job["profile_id"]) or {}).get("llm")
        if not (llm and job["settings"].get("llm_on") and target in llm.get("targets", ["en"])):
            abort(400, "The method of this job does not translate into that language.")
        # (Whether a detected language is the one asked for, so that nothing is left to translate,
        # is looked at when the listening has ended: with the language chosen by then.)
        job["settings"].update(target_settings(llm, target))
    store.save(job)
    return jsonify(target=target, target_name=job["settings"]["target_name"])


@app.route("/job/<job_id>/transcribe", methods=["POST"])
def job_transcribe(job_id):
    """What was kept for later, done now with the method and settings the job was started with:
    the transcription of a recording, or the translation of a live session."""
    with store.lock:
        job = None if job_id in store.live else store.get(job_id)
        recorded = bool(job) and job.get("status") == "recorded"
        untranslated = bool(job) and job.get("status") == "done" and job.get("llm_later") and not job.get("archived")
        if not (recorded or untranslated):
            abort(409, "Nothing of this result waits to be done.")
        if recorded and (not job.get("input_file") or not os.path.exists(store.path(job_id, job["input_file"]))):
            abort(409, "The recording is not there any more.")
        if untranslated and not job.get("segments"):
            abort(409, "The session left no text to translate.")
        now = time.time()
        job.update(status="queued", step=None, later=False, llm_later=False, asked_at=now,
                   held_s=round((job.get("held_s") or 0) + now - (job.get("finished") or now), 1))
        job.pop("finished", None)
        store.create(job)             # back among the jobs that wait or run
    store.enqueue(job_id)
    return redirect(url_for("job_page", job_id=job_id))


@app.route("/job/<job_id>/recording-time", methods=["POST"])
def job_recording_time(job_id):
    """Move the end of a running recording or live session by `minutes`: later, or earlier if negative."""
    try:
        minutes = int(request.form.get("minutes", ""))
    except ValueError:
        minutes = 0
    if not (minutes and -120 <= minutes <= 120):
        abort(400, "Give the minutes to add or to take away as a whole number, from -120 to 120.")
    done = capture.change_recording_time(job_id, minutes * 60)
    if done is None:
        abort(409, "This recording is not running (any more).")
    if done == "short":
        abort(409, "There is less time left than that. 'Stop' ends the recording now.")
    limit, longest = done
    job = store.live.get(job_id)
    if job and job.get("source"):
        store.update(job, source=dict(job["source"], limit_s=limit))
    return jsonify(limit_s=limit, longest_s=longest)


@app.route("/job/<job_id>/summary", methods=["POST"])
def job_summary(job_id):
    """Make a summary of a finished job: of its translation if it has one, else of its transcript.

    Only ever on request. The job goes through the queue once more, for this alone.
    """
    job = store.get(job_id)
    if not job:
        abort(404)
    with store.lock:
        busy = job_id in store.live
    if busy or job.get("status") != "done":
        abort(409, "A summary can be made when the job has finished and has a transcript.")
    length = request.form.get("summary_length", "medium")
    language = request.form.get("summary_language", "en")
    if length not in SUMMARY_LENGTHS or language not in profiles.TARGETS:
        abort(400, "This length or language is not known.")
    if not (job.get("transcript") or "").strip():
        abort(409, "There is no text to summarise.")
    if length == "full":
        # the whole text in another language: pointless into the language it is in already
        kind, _text, _what = summary_source(job)
        if source_language(job, kind) == language:
            abort(400, "The text is in %s already: there is nothing to translate. Choose another language."
                  % profiles.TARGETS[language])
    job.update(task="summary", summary_request={"length": length, "language": language},
               summary_state="queued", summary_note="", summary_text="", summary_error="")
    store.create(job)                 # back among the jobs that wait or run
    store.enqueue(job_id)
    return redirect(url_for("job_page", job_id=job_id) + "#summaryCard")


@app.route("/job/<job_id>/detect-again", methods=["POST"])
def job_detect_again(job_id):
    """A live session in which Whisper detects the language: let it detect the language anew."""
    if not store.get(job_id):
        abort(404)
    if not pipeline.detect_again(job_id):
        abort(409, "This is not a running live session that detects its language.")
    return redirect(url_for("job_page", job_id=job_id))


@app.route("/job/<job_id>/stop", methods=["POST"])
def job_stop(job_id):
    """Stop a job that waits or runs. A translation that is stopped leaves its transcript."""
    job = store.get(job_id)
    if not job:
        abort(404)
    listening = job.get("status") == "recording" or (job.get("status") == "running" and job.get("step") == "live")
    summarising = job.get("summary_state") in ("queued", "running")
    if summarising:
        pipeline.stop(job_id)
        return redirect(url_for("job_page", job_id=job_id))
    if job.get("status") not in ("queued", "running") or listening:
        abort(409, "This job is not waiting or running (any more)." if not listening
              else "A recording or a live session is ended with its own button.")
    pipeline.stop(job_id)
    return redirect(url_for("job_page", job_id=job_id))


PER_PAGE = (10, 20, 50, 100)        # results on one page of the list; the choice is kept in a cookie
PER_PAGE_DEFAULT = 20


def page_numbers(page_no, pages):
    """The page numbers to offer: the first, the last and those around the present one; None marks a gap."""
    keep = sorted({1, pages} | {n for n in range(page_no - 2, page_no + 3) if 1 <= n <= pages})
    out, last = [], 0
    for n in keep:
        if n - last > 1:
            out.append(None)
        out.append(n)
        last = n
    return out


def list_page(archive):
    """The list of results or of archived results, a page at a time.

    ?order=old lists the oldest first; ?q=... keeps only the results whose texts hold the words
    asked for; ?per=10|20|50|100 sets how many a page holds and ?page=N chooses the page.
    """
    endpoint = "archive_page" if archive else "jobs_page"
    jobs = [dict(j, timing=job_timing(j)) for j in store.list() if bool(j.get("archived")) == archive]
    query = " ".join(request.args.get("q", "").split())[:search.MAX_QUERY]
    where = request.args.get("in", "all")
    if where not in [k for k, _ in search.KINDS]:
        where = "all"
    order = request.args.get("order") if request.args.get("order") in ("old", "freq") else "new"
    if order == "old":
        jobs.reverse()                # the store lists the newest first
    elif order == "freq":             # by frequency, the lowest first; results without one come last
        jobs.sort(key=lambda j: (not j.get("frequency_khz"), j.get("frequency_khz") or 0))
    terms = search.parse(query)
    total = len(jobs)
    if terms:
        found = []
        for j in jobs:
            hits = search.find(j, terms, where)
            if hits:
                found.append(dict(j, hits=hits))
        jobs = found

    chosen = request.args.get("per", type=int)
    per = chosen or request.cookies.get("results_per", type=int) or PER_PAGE_DEFAULT
    if per not in PER_PAGE:
        per = PER_PAGE_DEFAULT
    count = len(jobs)
    pages = max(1, -(-count // per))
    page_no = min(max(request.args.get("page", 1, type=int) or 1, 1), pages)
    first = (page_no - 1) * per

    def link(**change):
        """The address of this list with something changed; what is as usual is left out."""
        args = {"q": query or None, "in": where if where != "all" else None,
                "order": order if order != "new" else None,
                "per": per if per != PER_PAGE_DEFAULT else None, "page": None}
        args.update(change)
        if args.get("page") == 1:
            args["page"] = None
        return url_for(endpoint, **args)

    shown = jobs[first:first + per]
    if not archive:
        for j in shown:               # what archiving this result would free
            j["audio_bytes"] = store.audio_bytes(j["id"])
            # only a finished result that no summary is being made of can be archived
            j["can_archive"] = (j.get("status") in ("done", "error")
                                and j.get("summary_state") not in ("queued", "running"))
            j["can_pick"] = j["can_archive"]
    else:
        for j in shown:               # an archived result can be ticked for deleting unless it is being summarised
            j["can_pick"] = j.get("summary_state") not in ("queued", "running")
    resp = make_response(render_template(
        "jobs.html", page="archive" if archive else "jobs", archive=archive, endpoint=endpoint,
        jobs=shown, total=total, count=count, first=first,
        freed=sum((j["archived"].get("freed") or 0) for j in jobs) if archive else 0,
        query=query, where=where, order=order, terms=[t for t, _ in terms], kinds=search.KINDS,
        per=per, per_choices=PER_PAGE, per_default=PER_PAGE_DEFAULT, page_no=page_no, pages=pages,
        page_numbers=page_numbers(page_no, pages), link=link,
        notice=deleted_notice() if archive else archived_notice()))
    if chosen in PER_PAGE:
        resp.set_cookie("results_per", str(chosen), max_age=365 * 86400, samesite="Lax")
    return resp


def archived_notice():
    """What archiving several results at once came to, from the address the list was opened with."""
    done = max(request.args.get("archived", 0, type=int) or 0, 0)
    left = max(request.args.get("left", 0, type=int) or 0, 0)
    freed = max(request.args.get("freed", 0, type=int) or 0, 0)
    if not done and not left:
        return ""
    busy = "still being worked on"
    if not done:
        return ("Nothing was archived: the ticked result is %s." % busy if left == 1
                else "Nothing was archived: the %d ticked results are %s." % (left, busy))
    text = "1 result was archived" if done == 1 else "%d results were archived" % done
    text += " and %s of audio deleted." % sysinfo.fmt_size(freed) if freed else "."
    if left:
        text += (" 1 was left as it is: it is %s." % busy if left == 1
                 else " %d were left as they are: they are %s." % (left, busy))
    return text


def deleted_notice():
    """What deleting several archived results at once came to, from the address of the list."""
    done = max(request.args.get("deleted", 0, type=int) or 0, 0)
    left = max(request.args.get("left", 0, type=int) or 0, 0)
    if not done and not left:
        return ""
    busy = "a summary of it is being made"
    many = "summaries of them are being made"
    if not done:
        return ("Nothing was deleted: %s." % ("the ticked result is left as it is, because %s" % busy if left == 1
                                             else "the %d ticked results are left as they are, because %s" % (left, many)))
    text = "1 archived result was deleted." if done == 1 else "%d archived results were deleted." % done
    if left:
        text += (" 1 was left as it is: %s." % busy if left == 1
                 else " %d were left as they are: %s." % (left, many))
    return text


@app.route("/jobs")
def jobs_page():
    return list_page(archive=False)


@app.route("/jobs/archive", methods=["POST"])
def jobs_archive():
    """Archive the results ticked in the list of results, all at once.

    Each is archived as by its own button: the audio is deleted and the texts are kept. A result
    that is recording, waiting or running, or of which a summary is being made, is left as it is.
    The list is shown again with a line that says what was done.
    """
    ids = list(dict.fromkeys(i for i in request.form.getlist("id") if i))[:PER_PAGE[-1]]
    done = left = freed = 0
    for job_id in ids:
        job = store.get(job_id)
        if not job or job.get("archived"):          # gone, or archived already: nothing to do
            continue
        if job.get("summary_state") in ("queued", "running"):
            left += 1
            continue
        job = store.archive(job_id)
        if not job:
            left += 1
            continue
        done += 1
        freed += job["archived"].get("freed") or 0
    if done:
        sysinfo.forget()              # the figures of the Status page have changed
    back = back_to_list(url_for("jobs_page"))
    result = urlencode({"archived": done, "left": left, "freed": freed})
    return redirect(back + ("&" if "?" in back else "?") + result)


@app.route("/archive")
def archive_page():
    """Results whose audio was deleted to save disk space; their texts are kept."""
    return list_page(archive=True)


def back_to_list(default):
    """The page of a list a form was sent from, if it names one of this site; else `default`."""
    back = request.form.get("back", "")
    for home in (url_for("jobs_page"), url_for("archive_page")):
        if back == home or back.startswith(home + "?"):
            return back
    return default


@app.route("/job/<job_id>")
def job_page(job_id):
    job = store.get(job_id)
    if not job:
        abort(404)
    # ?q=...: the words of a search on the Results page, to be marked in the texts of this result
    find = " ".join(request.args.get("q", "").split())[:search.MAX_QUERY]
    # the languages the method translates into, for the choice on a running recording or session
    llm = (profiles.get(job.get("profile_id")) or {}).get("llm") or {}
    # (a method that tidies in one of its languages and translates into the others says which)
    tidies = llm.get("title") if isinstance(llm.get("title"), dict) else {}
    job_targets = [{"id": code, "name": profiles.TARGETS[code] + (" (tidied text)" if tidies.get(code) else "")}
                   for code in llm.get("targets", [])]
    return render_template("job.html", page="archive" if job.get("archived") else "jobs", job=job,
                           job_targets=job_targets if len(job_targets) > 1 else [],
                           targets=profiles.TARGETS, find=find, stations=known_stations(),
                           summary_lengths=[(k, v[2]) for k, v in SUMMARY_LENGTHS.items()],
                           max_record_min=cfg.max_record_min)


@app.route("/gpu")
def gpu_page():
    return render_template("gpu.html", page="gpu", interval=cfg.gpu_interval_s)


@app.route("/methods")
def methods_page():
    return render_template("methods.html", page="methods", groups=profiles.grouped(), cfg=cfg,
                           whisper_models=list_models(cfg)[0])


# ── the station list ───────────────────────────────────────
SKED_WIDTHS = (0, 1, 2, 5, 10)                # kHz either side of a frequency that is searched
SKED_ORDERS = {"khz": "the lowest frequency first", "khz-": "the highest frequency first",
               "utc": "the earliest start first", "utc-": "the latest start first",
               "name": "the stations from A to Z", "name-": "the stations from Z to A"}


def sked_width(default):
    try:
        return min(100.0, max(0.0, float(request.args.get("width", default))))
    except ValueError:
        return float(default)


@app.route("/stations")
def stations_page():
    """Who is scheduled where, in which language and when: a search in the station list."""
    a = request.args
    q, lang, width = a.get("q", "").strip()[:120], a.get("lang", "")[:8], sked_width(5)
    # "On air now" is ticked unless the address says otherwise. The form sends 0 before the
    # tick box's 1, so the last value is the box's when it is ticked and 0 when it is not.
    on = a.getlist("on")[-1] == "1" if "on" in a else True
    order = a.get("order") if a.get("order") in SKED_ORDERS else ""
    now = datetime.now(timezone.utc)
    asked = bool(q or lang or "on" in a)          # a first visit shows what can be searched for
    rows, found, khz = sked.search(q, on, lang, width, now, order=order) if asked else ([], 0, None)
    # The headings of three columns sort: a click puts a column in rising order, the next in
    # falling order, the third brings back the order the search began with. That is the nearest
    # first after a frequency was asked for, and the lowest frequency first otherwise.
    begins = "" if khz is not None else "khz"
    shown = order or begins
    names = dict(SKED_ORDERS, **{"": "the nearest to %s kHz first" % schedules.fmt_khz(khz or 0)})
    heads = {}
    for col in ("khz", "utc", "name"):
        turn = col + "-" if shown == col else begins if shown == col + "-" else col
        mine = shown in (col, col + "-")
        heads[col] = {
            "mark": "▲" if shown == col else "▼" if mine else "",
            "aria": "ascending" if shown == col else "descending" if mine else "none",
            "next": turn if turn != begins else None,
            "title": ("%s%s now. Click for %s." % (names[shown][0].upper(), names[shown][1:], names[turn])) if mine
                     else "Click for %s." % names[turn]}
    said_at, said = sked.said
    return render_template(
        "stations.html", page="stations", query=q, on=on, lang=lang, width=width, widths=SKED_WIDTHS,
        order=order, heads=heads,
        asked=asked, rows=rows, found=found, khz=khz, utc=now.strftime("%H:%M"), weekday=now.strftime("%A"),
        languages=sked.language_choices(), info=sked.summary(), ready=sked.ready(),
        said=said if time.time() - said_at < 30 else "", limit=schedules.ROWS)


@app.route("/stations/update", methods=["POST"])
def stations_update():
    """Ask the server for a newer list now, whatever the age of the copy."""
    sked.said = (time.time(), sked.refresh(force=True))
    return redirect(url_for("stations_page"))


@app.route("/api/stations")
def api_stations():
    """What the list has on a frequency, for the start page: ?f=<frequency as typed>&width=<kHz>."""
    khz = radio.parse_frequency(request.args.get("f", ""))
    now = datetime.now(timezone.utc)
    if not sked.ready() or khz is None:
        return jsonify({"ready": sked.ready(), "khz": khz, "rows": [], "found": 0})
    rows, found, _ = sked.search("", width=sked_width(2), now=now, limit=40, suggest=True, khz=khz)
    return jsonify({"ready": True, "khz": khz, "frequency": schedules.fmt_khz(khz), "rows": rows, "found": found,
                    "utc": now.strftime("%H:%M"), "source": schedules.SOURCE})


@app.route("/api/stations/now")
def api_stations_now():
    """The programme on a frequency at this minute and what follows, for a recording that runs: ?f=&station=."""
    khz = radio.parse_frequency(request.args.get("f", ""))
    now = datetime.now(timezone.utc)
    if not sked.ready() or khz is None:
        return jsonify({"ready": sked.ready(), "khz": khz, "now": [], "next": []})
    on, soon = sked.programme(khz, now, radio.clean_station(request.args.get("station", "")))
    return jsonify({"ready": True, "khz": khz, "frequency": schedules.fmt_khz(khz), "now": on, "next": soon,
                    "utc": now.strftime("%H:%M"), "source": schedules.SOURCE})


# ── data for the pages ─────────────────────────────────────
@app.route("/api/job/<job_id>")
def api_job(job_id):
    job = store.get(job_id)
    if not job:
        abort(404)
    job["can_translate"] = can_translate_again(job)      # asked before the transcript is taken out of the answer
    job["can_continue"] = can_continue(job)
    job["again_label"] = again_label(job)
    job.pop("transcript", None)
    job["settings"].pop("llm_prompt", None)
    job["settings"].pop("live_hint", None)
    job["created_text"] = fmt_time(job["created"])
    job["frequency_text"] = radio.fmt_frequency(job.get("frequency_khz"))
    if job.get("translate_of"):
        job["translate_of"]["created_text"] = fmt_time(job["translate_of"].get("created"))
        job["translate_of"]["there"] = bool(store.get(job["translate_of"].get("id", "")))
    job["timing"] = job_timing(job)
    if job.get("archived"):
        job["archived"]["at_text"] = fmt_time(job["archived"].get("at"))
    elif job["status"] in ("done", "error"):
        job["audio_bytes"] = store.audio_bytes(job_id)          # what archiving would free
    if job["status"] in ("recording", "running"):
        level = capture.state()
        if level.get("job_id") == job_id:
            job["capture"] = level
    return jsonify(job)


@app.route("/job/<job_id>/log", methods=["POST"])
def job_log(job_id):
    """Note the frequency and the station of a result, or change or clear them. Both are optional."""
    if not store.get(job_id):
        abort(404)
    data = request.get_json(silent=True) or request.form
    typed = " ".join(str(data.get("frequency", "")).split())
    frequency_khz = radio.parse_frequency(typed) if typed else None
    if typed and frequency_khz is None:
        return jsonify({"ok": False, "error": "That is not a frequency: write it in kHz, as 12045 or 3699,5, "
                                              "or with its unit, as 7.1 MHz."}), 400
    job = store.amend(job_id, frequency_khz=frequency_khz, station=radio.clean_station(str(data.get("station", ""))))
    if not job:
        abort(404)
    _stations["at"] = 0.0             # the start page offers the new name at once
    return jsonify({"ok": True, "frequency_khz": job["frequency_khz"], "station": job["station"],
                    "frequency_text": radio.fmt_frequency(job["frequency_khz"])})


@app.route("/api/capture/devices")
def api_capture_devices():
    """The inputs of this machine a recording can be made from."""
    return jsonify({"available": capture.available(), "devices": capture.devices(), "why_none": capture.why_none()})


@app.route("/api/capture/mixer", methods=["GET", "POST"])
def api_capture_mixer():
    """The input socket and gain of a sound card: read them, or set them from the page."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        device = str(data.get("device", ""))
        gain = data.get("gain")
        problem_text = capture.set_mixer(device, source=data.get("source") if isinstance(data.get("source"), str) else None,
                                         gain=int(gain) if isinstance(gain, (int, float)) else None)
        if problem_text:
            abort(400, problem_text)
    else:
        device = request.args.get("device", "")
        if cfg.restore_input:
            capture.restore_mixer(device)
    return jsonify({"mixer": capture.mixer_state(device)})


@app.route("/api/capture/monitor", methods=["GET", "POST"])
def api_capture_monitor():
    """Hearing the input on an output of this machine: read how it is set, or set it from the page."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        device = str(data.get("device", ""))
        volume = data.get("volume")
        problem_text = capture.set_monitor(
            device, on=data.get("on") if isinstance(data.get("on"), bool) else None,
            output=data.get("output") if isinstance(data.get("output"), str) else None,
            volume=int(volume) if isinstance(volume, (int, float)) else None)
        if problem_text:
            abort(400, problem_text)
    else:
        device = request.args.get("device", "")
    return jsonify({"monitor": capture.monitor_state(device)})


@app.route("/api/capture/level", methods=["POST"])
def api_capture_level():
    """The level of one device, measured as long as a page keeps asking."""
    data = request.get_json(silent=True) or {}
    device = str(data.get("device", ""))
    problem_text = capture.listen(device, asked_by=str(data.get("page", ""))[:40])
    level = capture.state()
    if problem_text and not level.get("recording"):
        # The level on show would be that of another device: leave it out.
        level = {"available": level["available"], "active": False, "recording": False, "error": problem_text}
    return jsonify(level)


@app.route("/api/status")
def api_status():
    s = store.status()
    s["checks"] = system_checks()
    jobs = store.list()
    kept = [j for j in jobs if not j.get("archived")]
    s["jobs"] = len(kept)
    s["archived"] = len(jobs) - len(kept)
    s["audio_min"] = round(sum(j.get("audio_seconds") or 0 for j in kept if not j.get("no_audio")) / 60.0, 1)
    s["disk"] = sysinfo.disk_brief(cfg)
    card = gpu.current()
    s["gpu"] = {k: card.get(k) for k in ("state", "temp", "power")}
    s["input"] = capture.input_check()
    # Every open page asks this: with monitoring on, that keeps the input being read and heard.
    s["monitor"] = capture.heard()
    level = capture.state()
    s["recording"] = None
    if level.get("recording"):
        rec_job = store.get(level["job_id"])
        s["recording"] = {"job_id": level["job_id"], "seconds": level["seconds"],
                          "title": rec_job["title"] if rec_job else "",
                          "stored": not (rec_job or {}).get("no_audio")}       # False: listening only
    return jsonify(s)


@app.route("/api/gpu")
def api_gpu():
    """The graphics card over the last hours: thinned samples, what it reads now, and the jobs of that time."""
    try:
        hours = min(24.0, max(0.1, float(request.args.get("hours", 1))))
    except ValueError:
        hours = 1.0
    t1 = time.time()
    t0 = t1 - hours * 3600
    step, points = gpu.series(t0, t1)
    jobs = []
    for j in store.list():
        a = j.get("started") or j.get("created")
        b = j.get("finished") or (t1 if j.get("status") in ("running", "recording") else None)
        if a and b and b >= t0 and a <= t1:
            g = j.get("gpu") or {}
            jobs.append({"id": j["id"], "title": j["title"], "method": j.get("profile_name", ""), "t0": a, "t1": b,
                         "live": bool((j.get("source") or {}).get("live")), "running": j.get("status") in ("running", "recording"),
                         "temp_max": g.get("temp_max"), "power_max": g.get("power_max"), "lost": g.get("lost", False)})
    return jsonify({"t0": t0, "t1": t1, "step": step, "points": points, "now": gpu.current(),
                    "jobs": sorted(jobs, key=lambda x: x["t0"])})


@app.route("/api/gpu.csv")
def api_gpu_csv():
    """The samples themselves, as they were recorded, for the last hours."""
    try:
        hours = min(24.0, max(0.1, float(request.args.get("hours", 1))))
    except ValueError:
        hours = 1.0
    rows = gpu.between(time.time() - hours * 3600, time.time())
    lines = [gpuwatch.CSV_HEAD] + [
        "%s,%s,%s" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["t"])),
                      ",".join("" if r.get(k) is None else ("%g" % r[k]) for k in gpuwatch.KEYS), r["state"])
        for r in rows]
    return app.response_class("\n".join(lines) + "\n", mimetype="text/csv",
                              headers={"Content-Disposition": "attachment; filename=graphics_card_%s.csv"
                                       % time.strftime("%Y-%m-%d_%H%M")})


@app.route("/api/job/<job_id>/gpu")
def api_job_gpu(job_id):
    """The graphics card during one job, from the job's own record."""
    if not store.get(job_id):
        abort(404)
    return jsonify({"points": gpuwatch.read_csv(store.path(job_id, "gpu.csv"))})


@app.route("/api/whatsnew")
def api_whatsnew():
    return jsonify(read_whats_new())


@app.route("/api/guides")
def api_guides():
    """The PDF documents in doc/ (titles and descriptions from doc/guides.json)."""
    return jsonify({"guides": guides.list_guides(cfg.doc_dir)})


@app.route("/doc/<name>")
def serve_doc(name):
    """One PDF from doc/ (plain *.pdf file names only)."""
    if not guides.is_safe_name(name):
        abort(404)
    return send_from_directory(cfg.doc_dir, name, mimetype="application/pdf")


@app.route("/job/<job_id>/audio")
def job_audio(job_id):
    path = store.path(job_id, "audio_16k.wav")
    if not os.path.exists(path):
        # A recording kept for later has not been prepared yet: it is played as it was recorded.
        job = store.get(job_id) or {}
        path = store.path(job_id, job["input_file"]) if job.get("recorded") and job.get("input_file") else ""
        if not (path and path.lower().endswith(".wav") and os.path.exists(path)):
            abort(404)
    return send_file(path, mimetype="audio/wav", conditional=True)


@app.route("/job/<job_id>/download/<kind>")
def job_download(job_id, kind):
    job = store.get(job_id)
    if not job:
        abort(404)
    stem = os.path.splitext(job["title"])[0]
    lang = languages.spoken(job)[0] or "transcript"
    files = {
        "transcript": ("transcript.txt", "%s_%s.txt" % (stem, lang)),
        "srt": ("whisper.srt", "%s_%s.srt" % (stem, lang)),
        "llm": ("llm.txt", "%s_%s.txt" % (stem, job["settings"].get("target", "en"))),
        "summary": ("summary.txt", ("%s_%s_in_full.txt" if (job.get("summary") or {}).get("length") == "full"
                                    else "%s_summary_%s.txt") % (stem, (job.get("summary") or {}).get("language", "en"))),
        "script": ("transcript_for_model.txt", "%s_%s_for_the_language_model.txt" % (stem, lang)),
        "terms": ("first_reading.txt", "%s_first_reading.txt" % stem),
        "live_en": ("live_en.txt", "%s_%s_%s.txt" % (stem, "live" if "live" in job["steps"] else "lines",
                                                        job["settings"].get("live_target")
                                                        or job["settings"].get("target", "en"))),
        "audio": ("audio_16k.wav", "%s_16k.wav" % stem),
        "original": (job["input_file"] or "(none)", job["title"]),
        "wlog": ("whisper.log", "%s_whisper.log" % stem),
        "gpu": ("gpu.csv", "%s_gpu.csv" % stem),
    }
    if kind not in files:
        abort(404)
    path = store.path(job_id, files[kind][0])
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=files[kind][1])


@app.route("/job/<job_id>/delete", methods=["POST"])
def job_delete(job_id):
    job = store.get(job_id)
    if not job:
        abort(404)
    if not store.delete(job_id):
        abort(409, "This job is recording, waiting or running; it can be deleted when it has finished.")
    sysinfo.forget()                  # the figures of the Status page have changed
    # Back to the page of the list the job was deleted from.
    return redirect(back_to_list(url_for("archive_page" if job.get("archived") else "jobs_page")))


@app.route("/job/<job_id>/archive", methods=["POST"])
def job_archive(job_id):
    """Archive a finished result: its audio is deleted, its texts are kept. It cannot be undone."""
    if not store.get(job_id):
        abort(404)
    job = store.archive(job_id)
    if not job:
        abort(409, "This job is recording, waiting or running; it can be archived when it has finished.")
    sysinfo.forget()                  # the figures of the Status page have changed
    if job["archived"].get("left"):
        abort(409, "%d audio file(s) of this result could not be deleted. The result is in the Archive; "
                   "look at its folder: %s" % (job["archived"]["left"], store.dir(job_id)))
    return redirect(back_to_list(url_for("job_page", job_id=job_id)))


@app.route("/archive/delete", methods=["POST"])
def archive_delete():
    """Delete the archived results ticked in the list of the Archive, all at once.

    Each is deleted with its texts, as by its own button. Only archived results are touched: an
    id of a result that is not in the Archive is passed over, so that this address can never
    delete a recording. A result of which a summary is being made is left as it is.
    """
    ids = list(dict.fromkeys(i for i in request.form.getlist("id") if i))[:PER_PAGE[-1]]
    done = left = 0
    for job_id in ids:
        job = store.get(job_id)
        if not job or not job.get("archived"):      # gone, or not an archived result: nothing to do
            continue
        if job.get("summary_state") in ("queued", "running") or not store.delete(job_id):
            left += 1
            continue
        done += 1
    if done:
        sysinfo.forget()              # the figures of the Status page have changed
    back = back_to_list(url_for("archive_page"))
    return redirect(back + ("&" if "?" in back else "?") + urlencode({"deleted": done, "left": left}))


@app.route("/status")
def status_page():
    """What this installation consists of and how it is doing: disks, models, versions."""
    info = sysinfo.collect(cfg, store, capture, gpu, started=STARTED, version=read_whats_new(limit=1)["version"],
                           fresh=request.args.get("fresh") == "1")
    return render_template("status.html", page="status", info=info, cfg=cfg)


@app.route("/status.txt")
def status_text():
    """The same as plain text, to keep or to paste when a fault is being looked for."""
    info = sysinfo.collect(cfg, store, capture, gpu, started=STARTED, version=read_whats_new(limit=1)["version"])
    return app.response_class(sysinfo.as_text(info), mimetype="text/plain; charset=utf-8")


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
def problem(err):
    text = {404: "This page or result does not exist.",
            413: "The recording is larger than the limit of %d MB (config.ini, max_upload_mb)."
                 % cfg.max_upload_mb}.get(err.code, getattr(err, "description", str(err)))
    return render_template("problem.html", page="", code=err.code, text=text), err.code


def main():
    gpu.start()
    sked.watch()
    store.start_worker(run_job)
    if cfg.restore_input:
        for note in capture.restore_mixer():
            print("  sound input   : %s" % note)
    whisper_models, vad_models = list_models(cfg)
    print("%s %s" % (APP_NAME, read_whats_new(limit=1)["version"]))
    if cfg.migrated_from:
        print("  earlier results: %s was renamed to %s" % (cfg.migrated_from, cfg.data_dir))
    print("  settings      : %s" % (cfg.path if cfg.loaded else "built-in defaults (no config.ini)"))
    print("  whisper.cpp   : %s %s" % (cfg.whisper_dir, "" if os.path.exists(cfg.whisper_cli) else "(whisper-cli NOT FOUND)"))
    print("  whisper models: %s" % (", ".join(whisper_models) or "none found"))
    print("  detection     : %s" % (", ".join(vad_models) or "none found"))
    print("  llama-server  : %s" % cfg.llama_url)
    print("  sound devices : %s" % (", ".join("%s (%s)" % (d["label"], d["id"]) for d in capture.devices())
                                    or (("NONE. " + capture.why_none()) if capture.available()
                                        else "arecord NOT FOUND (sudo apt install alsa-utils)")))
    print("  live          : %s" % ("whisper-server on port %d" % cfg.live_port if os.path.exists(cfg.whisper_server)
                                    else "whisper-server NOT FOUND (live transcription is off)"))
    print("  graphics card : %s" % ("watched every %d s with nvidia-smi" % cfg.gpu_interval_s if cfg.gpu_interval_s
                                    else "not watched (interval_s = 0)"))
    info = sked.summary()
    print("  station list  : %s" % (("EiBi %s%d entries%s" % (info["season"] + ", " if info["season"] else "", info["entries"], "" if cfg.sked_update
                                     else ", not looked for by itself (update = no)")) if sked.ready()
                                    else "none yet; " + ("it is fetched from %s" % cfg.eibi_url if cfg.sked_update
                                                         else "use 'Check for a new list' on the page Stations")))
    print("  results in    : %s" % cfg.data_dir)
    print("  open          : http://%s:%d" % ("<address of this machine>" if cfg.host == "0.0.0.0" else cfg.host, cfg.port))
    app.run(host=cfg.host, port=cfg.port, threaded=True, debug=False)


if __name__ == "__main__":
    main()
